// SinchaiSlot Edge firmware: same protocol and rules as services/edge/sinchai_edge (docs/edge-protocol.md).
// Holds the plan in flash, runs paid slots on the Altivar drive over Modbus RTU, verifies unlock codes
// offline, meters water from drive telemetry, enforces the budget and the dry-run cut-off, and keeps
// receipts in flash until the uplink takes them.
//
// Uplink: MQTT over Wi-Fi on a real board. The `emulated` build (platformio.ini) carries the same messages as
// text lines on UART0, because the emulator has no radio; every rule below is the same code in both builds.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <ModbusMaster.h>
#include <Preferences.h>
#include <mbedtls/md.h>
#include <memory>
#include <time.h>
#ifndef SINCHAI_SERIAL_UPLINK
#include <PubSubClient.h>
#include <WiFi.h>
#endif

#include "config.h"
#include "pump_curve.h"

static ModbusMaster drive;
static Preferences nvs;
static JsonDocument plan;       // current plan (docs/edge-protocol.md)
static JsonDocument delivered;  // booking id -> {m3, kwh, start}; survives a power cut
static String secret;
static long lastCounter = -1;
static float budgetUsed = 0;
static String activeBooking = "";
static float underloadS = 0;
static String tripped = "";  // "", "dry_run" or "drive_fault"
static uint32_t lastCheckpoint = 0;

// ---------------------------------------------------------------- outbox
// Receipts and alarms (events) are written to flash until they are sent. Telemetry is a small ring in RAM: when
// the link is down for long, old telemetry is dropped, never an event.
static const int EVENT_MAX = 64, TEL_MAX = 60;
static int evHead = 0, evCount = 0;
static String telemetry[TEL_MAX];
static int telHead = 0, telCount = 0;

static String evKey(int i) { return String("ev") + String(i % EVENT_MAX); }
static void saveEventIndex() { nvs.putInt("evHead", evHead); nvs.putInt("evCount", evCount); }

static bool clockNow(struct tm &out);

static void enqueue(const char *kind, JsonDocument &doc) {
  doc["pump_id"] = SINCHAI_PUMP_ID;
  struct tm tmv;
  if (doc["ts"].isNull() && clockNow(tmv)) {  // stamped here, because an event may leave the board hours later
    char ts[20];
    strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", &tmv);
    doc["ts"] = ts;
  }
  String s;
  serializeJson(doc, s);
  if (strcmp(kind, "event") == 0) {
    nvs.putString(evKey(evHead + evCount).c_str(), s);
    if (evCount < EVENT_MAX) evCount++; else evHead = (evHead + 1) % EVENT_MAX;
    saveEventIndex();
  } else {
    telemetry[(telHead + telCount) % TEL_MAX] = s;
    if (telCount < TEL_MAX) telCount++; else telHead = (telHead + 1) % TEL_MAX;
  }
}

static void onMessage(char *topic, byte *payload, unsigned int len);

#ifdef SINCHAI_SERIAL_UPLINK
static bool linkUp = true;  // the test bench can cut the link: {"type":"link","up":false}
static String rx;
static bool uplinkReady() { return linkUp; }
static bool uplinkPublish(const String &topic, const String &msg) {
  Serial.print("@"); Serial.print(topic); Serial.print(" "); Serial.println(msg);
  return true;
}
static void uplinkBegin() {}
static void uplinkLoop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c != '\n') { rx += c; continue; }
    int sp = rx.indexOf(' ');
    if (sp > 0) {
      String t = rx.substring(0, sp), p = rx.substring(sp + 1);
      onMessage((char *)t.c_str(), (byte *)p.c_str(), p.length());
    }
    rx = "";
  }
}
#else
static WiFiClient net;
static PubSubClient mqtt(net);
static bool uplinkReady() { return mqtt.connected(); }
static bool uplinkPublish(const String &topic, const String &msg) { return mqtt.publish(topic.c_str(), msg.c_str()); }
static void uplinkBegin() {
  WiFi.begin(nvs.getString("ssid", "").c_str(), nvs.getString("wpa", "").c_str());
  static String broker = nvs.getString("broker", "");
  mqtt.setServer(broker.c_str(), 1883);
  mqtt.setBufferSize(MQTT_BUFFER);  // the library's default of 256 bytes would drop a day plan
  mqtt.setCallback(onMessage);
  configTime(19800, 0, "pool.ntp.org");  // IST
}
static void uplinkLoop() {
  if (WiFi.status() == WL_CONNECTED && !mqtt.connected()) {
    String id = String("edge-") + SINCHAI_PUMP_ID;
    if (mqtt.connect(id.c_str())) {
      mqtt.subscribe((String("sinchai/") + SINCHAI_PUMP_ID + "/plan").c_str(), 1);
      mqtt.subscribe((String("sinchai/") + SINCHAI_PUMP_ID + "/cmd").c_str(), 1);
    }
  }
  mqtt.loop();
}
#endif

static void flush() {
  const String base = String("sinchai/") + SINCHAI_PUMP_ID + "/";
  while (evCount > 0 && uplinkReady()) {
    if (!uplinkPublish(base + "event", nvs.getString(evKey(evHead).c_str(), "{}"))) return;
    nvs.remove(evKey(evHead).c_str());
    evHead = (evHead + 1) % EVENT_MAX;
    evCount--;
    saveEventIndex();
  }
  while (telCount > 0 && uplinkReady()) {
    if (!uplinkPublish(base + "telemetry", telemetry[telHead])) return;
    telHead = (telHead + 1) % TEL_MAX;
    telCount--;
  }
}

static void event(const char *type, const String &booking = "") {
  JsonDocument ev;
  ev["type"] = type;
  if (booking.length()) ev["booking_id"] = booking;
  enqueue("event", ev);
}

// ---------------------------------------------------------------- clock
// The board has no battery clock. Time comes from NTP or from the operator's phone ({"type":"time"}); with
// neither, the pump does not start. SINCHAI_TIME_SCALE is 1 on a real board; the emulated bench runs faster.
static time_t clockBase = 0;
static uint32_t clockBaseMs = 0;
static bool clockNow(struct tm &out) {
  time_t now;
  if (clockBase) {
    now = clockBase + (time_t)((uint64_t)(millis() - clockBaseMs) * SINCHAI_TIME_SCALE / 1000ULL);
  } else {
    now = time(nullptr) + 19800;
    if (now < 1700000000) return false;
  }
  gmtime_r(&now, &out);  // clockBase and `now` are already local (IST) seconds
  return true;
}

// ---------------------------------------------------------------- drive
static void preTx() { digitalWrite(RS485_DE_PIN, HIGH); }
static void postTx() { digitalWrite(RS485_DE_PIN, LOW); }
static bool writeReg(uint16_t reg, uint16_t v) { return drive.writeSingleRegister(reg, v) == drive.ku8MBSuccess; }
static bool readReg(uint16_t reg, uint16_t &v) {
  if (drive.readHoldingRegisters(reg, 1) != drive.ku8MBSuccess) return false;
  v = drive.getResponseBuffer(0);
  return true;
}
static bool waitState(uint16_t want, uint32_t timeoutMs) {
  uint32_t t0 = millis();
  uint16_t eta;
  while (millis() - t0 < timeoutMs) {
    if (readReg(REG_ETA, eta) && (eta & 0x6F) == want) return true;
    delay(20);
  }
  return false;
}
// NVE41308 p.51-52: shutdown, wait "ready to switch on", reference, enable operation, wait "operation enabled".
static bool driveStart() {
  writeReg(REG_CMD, CMD_SHUTDOWN);
  if (!waitState(0x21, 3000)) return false;
  writeReg(REG_LFR, 500);  // 50.0 Hz reference; MPPT limits the actual speed
  writeReg(REG_CMD, CMD_ENABLE_OP);
  return waitState(0x27, 3000);
}
static void driveStop() { writeReg(REG_CMD, CMD_SWITCH_ON); }
// Both settings are writable only with the motor stopped. Returns false until the drive has taken them.
static bool commissionDrive() {
  uint16_t eta, sll;
  if (!readReg(REG_ETA, eta)) return false;
  if ((eta & 0x6F) == 0x27) driveStop();
  return writeReg(REG_TTO, COMM_TIMEOUT_DS) && writeReg(REG_SLL, SLL_PER_STT) && readReg(REG_SLL, sll) && sll == SLL_PER_STT;
}

// ---------------------------------------------------------------- codes, flash
// 9-digit unlock code, identical to sinchai_edge.controller.unlock_code
static String unlockCode(const String &booking, float m3, long counter) {
  String msg = String(SINCHAI_PUMP_ID) + "|" + booking + "|" + String((long)lroundf(m3 * 10)) + "|" + String(counter);
  uint8_t out[32];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), (const unsigned char *)secret.c_str(), secret.length(),
                  (const unsigned char *)msg.c_str(), msg.length(), out);
  uint64_t v = 0;
  for (int i = 0; i < 8; i++) v = (v << 8) | out[i];
  char buf[10];
  snprintf(buf, sizeof(buf), "%09llu", (unsigned long long)(v % 1000000000ULL));
  return String(buf);
}

static void putDoc(const char *key, JsonDocument &d) {  // blobs: an NVS string stops at 4000 bytes, a day plan may not
  String s;
  serializeJson(d, s);
  nvs.putBytes(key, s.c_str(), s.length() + 1);
}
static void getDoc(const char *key, JsonDocument &d) {
  size_t n = nvs.getBytesLength(key);
  if (!n) return;
  std::unique_ptr<char[]> b(new char[n]);
  nvs.getBytes(key, b.get(), n);
  deserializeJson(d, (const char *)b.get());
}
static void savePlan() { putDoc("plan", plan); nvs.putLong("counter", lastCounter); }
static void saveMeter() { putDoc("delivered", delivered); nvs.putFloat("budgetUsed", budgetUsed); lastCheckpoint = millis(); }

static void onMessage(char *topic, byte *payload, unsigned int len) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) { event("bad_message"); return; }
  String t(topic);
  if (t.endsWith("/plan")) {
    if (!plan.isNull() && doc["version"].as<int>() <= plan["version"].as<int>()) return;
    for (JsonObject s : doc["slots"].as<JsonArray>()) {  // keep payments already granted on this device
      if (s["booking_id"].isNull()) continue;
      for (JsonObject o : plan["slots"].as<JsonArray>())
        if (o["booking_id"] == s["booking_id"] && (o["paid"] | false)) s["paid"] = true;
    }
    plan = doc;
    budgetUsed = 0;
    savePlan();
    saveMeter();
    JsonDocument ev; ev["type"] = "plan_accepted"; ev["version"] = plan["version"]; enqueue("event", ev);
  } else if (t.endsWith("/cmd")) {
    String type = doc["type"].as<String>();
    if (type == "unlock") {
      String b = doc["booking_id"].as<String>(), code = doc["code"].as<String>();
      for (JsonObject s : plan["slots"].as<JsonArray>()) {
        if (s["booking_id"].as<String>() != b) continue;
        for (long c = lastCounter + 1; c < lastCounter + 50; c++) {
          if (unlockCode(b, s["m3"].as<float>(), c) != code) continue;
          for (JsonObject o : plan["slots"].as<JsonArray>())
            if (o["booking_id"].as<String>() == b) o["paid"] = true;
          lastCounter = c;
          savePlan();
          event("unlocked", b);
          return;
        }
      }
      event("unlock_rejected", b);
    } else if (type == "stop") {
      driveStop();
    } else if (type == "reset_fault") {
      writeReg(REG_CMD, 0); writeReg(REG_CMD, CMD_FAULT_RESET); tripped = ""; underloadS = 0;
    } else if (type == "time") {
      clockBase = (time_t)doc["local_epoch"].as<long>(); clockBaseMs = millis();
      event("clock_set");
#ifdef SINCHAI_SERIAL_UPLINK
    } else if (type == "link") {
      linkUp = doc["up"] | true;
    } else if (type == "provision") {  // on a real board this is written once at install time
      secret = doc["secret"].as<String>(); nvs.putString("secret", secret); event("provisioned");
#endif
    }
  }
}

static void closeSlot() {
  driveStop();
  JsonDocument ev;
  // m3 and kwh are the booking's totals so far, so a lost or repeated message never loses or doubles water.
  ev["type"] = "slot_completed"; ev["booking_id"] = activeBooking; ev["start"] = delivered[activeBooking]["start"];
  ev["m3"] = delivered[activeBooking]["m3"] | 0.0f; ev["kwh"] = delivered[activeBooking]["kwh"] | 0.0f;
  ev["method"] = "drive-estimate";
  delivered[activeBooking].remove("start");
  saveMeter();
  enqueue("event", ev);
  activeBooking = "";
}

void setup() {
  Serial.setRxBufferSize(8192);
  Serial.begin(115200);
  pinMode(RS485_DE_PIN, OUTPUT);
  postTx();
  Serial2.begin(MODBUS_BAUD, MODBUS_CONFIG);
  drive.begin(DRIVE_ADDR, Serial2);
  drive.preTransmission(preTx);
  drive.postTransmission(postTx);
  nvs.begin("sinchai", false);
  secret = nvs.getString("secret", "");
  lastCounter = nvs.getLong("counter", -1);
  budgetUsed = nvs.getFloat("budgetUsed", 0);
  evHead = nvs.getInt("evHead", 0);
  evCount = nvs.getInt("evCount", 0);
  getDoc("plan", plan);
  getDoc("delivered", delivered);
  uplinkBegin();
  JsonDocument ev; ev["type"] = "boot"; ev["plan_version"] = plan["version"]; enqueue("event", ev);
}

void loop() {
  static uint32_t last = 0;
  uplinkLoop();
  flush();
  if (millis() - last < CONTROL_PERIOD_MS) return;
  float dtH = last ? (millis() - last) * (float)SINCHAI_TIME_SCALE / 3600000.0f : 0.0f;
  last = millis();

  static bool commissioned = false;
  if (!commissioned) commissioned = commissionDrive();
  uint16_t eta = 0, rfr = 0, opr = 0, lft = 0;
  bool ok = commissioned && readReg(REG_ETA, eta) && readReg(REG_RFR, rfr) && readReg(REG_OPR, opr) && readReg(REG_LFT, lft);
  float hz = rfr / 10.0f, kw = (int16_t)opr / 100.0f * PUMP_RATED_KW;
  bool running = ok && ((eta & 0x6F) == 0x27);

  struct tm tmv;
  if (!clockNow(tmv)) return;  // no clock yet: the pump stays off
  char now[17];
  strftime(now, sizeof(now), "%Y-%m-%dT%H:%M", &tmv);

  if (running && activeBooking.length()) {
    float q = flowAtSpeed(hz / 50.0f), expected = powerAtSpeed(hz / 50.0f);
    delivered[activeBooking]["m3"] = (delivered[activeBooking]["m3"] | 0.0f) + q * dtH;
    delivered[activeBooking]["kwh"] = (delivered[activeBooking]["kwh"] | 0.0f) + kw * dtH;
    budgetUsed += q * dtH;
    if (expected > 0.3f && kw < 0.6f * expected) underloadS += dtH * 3600; else underloadS = 0;
    if (underloadS >= DRY_RUN_PERSIST_S && !tripped.length()) {
      tripped = "dry_run"; driveStop(); event("dry_run_cutoff", activeBooking);
    }
    if (millis() - lastCheckpoint > CHECKPOINT_MS) saveMeter();  // a power cut loses at most this much metering
  }
  if (ok && lft != 0 && !tripped.length()) {
    tripped = "drive_fault";
    JsonDocument ev; ev["type"] = "drive_fault"; ev["lft"] = lft; enqueue("event", ev);
  }

  JsonObject slot;
  for (JsonObject s : plan["slots"].as<JsonArray>())
    if (strcmp(s["start"] | "", now) <= 0 && strcmp(now, s["end"] | "") < 0) { slot = s; break; }
  String b = slot.isNull() || slot["booking_id"].isNull() ? "" : slot["booking_id"].as<String>();
  bool want = false;
  if (ok && b.length() && String(slot["kind"] | "") == "water" && (slot["paid"] | false) && !tripped.length() && lft == 0) {
    bool done = (delivered[b]["m3"] | 0.0f) >= slot["m3"].as<float>();
    if (budgetUsed >= plan["budget_remaining_m3"].as<float>()) {
      if (activeBooking == b) event("budget_cutoff", b);
    } else {
      want = !done;
    }
  }

  if (activeBooking.length() && ok && (!want || b != activeBooking)) closeSlot();
  if (want && !activeBooking.length() && driveStart()) {
    activeBooking = b;
    if (delivered[b]["start"].isNull()) delivered[b]["start"] = now;  // kept through a power cut until the receipt
    saveMeter();
    event("slot_started", b);
  } else if (!want && running && !activeBooking.length()) {
    driveStop();
  }
  JsonDocument tel;
  tel["ts"] = now; tel["eta"] = eta; tel["freq_hz"] = hz; tel["power_kw"] = kw; tel["lft"] = lft; tel["drive_ok"] = ok;
  tel["active_booking"] = activeBooking;
  tel["budget_left_m3"] = plan["budget_remaining_m3"].as<float>() - budgetUsed;
  enqueue("telemetry", tel);
}
