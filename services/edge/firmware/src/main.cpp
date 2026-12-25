// SinchaiSlot Edge firmware: same protocol and rules as services/edge/sinchai_edge (docs/edge-protocol.md).
// Holds the plan in flash, runs each slot on the Altivar drive over Modbus RTU, switches the drive between the pump,
// the flour mill and the chaff cutter, verifies unlock codes offline, meters water with the water meter or from drive
// telemetry, enforces the budget and the dry-run cut-off, and keeps receipts and readings in flash until the uplink takes them.
//
// Uplink: MQTT over Wi-Fi or the board's 4G modem on a real board, with TLS when the broker's CA certificate is in the
// settings. The `emulated` build (platformio.ini) carries the same messages as text lines on UART0, because the emulator
// has no radio; every rule below is the same code in both builds.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <esp_task_wdt.h>
#include <algorithm>
#include <climits>
#include <memory>
#include <nvs_flash.h>
#include <time.h>
#ifndef SINCHAI_SERIAL_UPLINK
#include <NetworkClientSecure.h>
#include <PubSubClient.h>
#include <WiFi.h>
#ifdef SINCHAI_4G
#include <PPP.h>
#endif
#include <Wire.h>
#include <atomic>
#include <esp_sntp.h>
#endif

#include "changeover.h"
#include "charger.h"
#include "clock_chip.h"
#include "commissioning.h"
#include "config.h"
#include "contactors.h"
#include "drive.h"
#include "flow_meter.h"
#include "keypad.h"
#include "old_controller.h"
#include "pump_curve.h"
#include "readings.h"
#include "ready.h"
#include "signing.h"

static const char *const KIND[3] = {"water", "mill", "chaff"};  // the slot kind that each motor of MOTOR serves

// A job is a booking id, or a machine and day such as "mill:2024-02-24". Its totals go on through plan changes,
// slots and power cuts.
struct Job {
  int motor = -1;  // -1 = no job
  String id, booking, end;
};

static Preferences nvs;
static JsonDocument plan;    // current plan (docs/edge-protocol.md)
static JsonDocument totals;  // job id -> {m3, told (m3 of its last receipt), kwh, start, last, drive_m3, estimated}; survives a power cut
static String secret;
static bool contactorsFitted = true;  // false = the pump is wired straight to the drive and there is no other motor
static float budgetUsed = 0;
static Changeover output;
static Job active;           // what the drive is running now
static bool held = false;    // stopped by a person, by the wire or by the machine: nothing runs until reset_fault, not even after a power cut
static bool stopSeen = false; // the drive has reported an emergency stop since this board was set up, so its STO input is not bridged
static int askedStop = -1;    // the machine that was refused because of that, so that it is said once
static uint32_t stopN = 0;    // counts the stops and faults: a signed reset names the one it ends, so an old one ends nothing
static String startedJob;    // the job the last run command was for, until it runs
static float underloadS = 0, lowS = 0, idleS = 0;
static float noWaterS = 0;   // another maker's controller has taken power this long since the last pulse of the water meter,
static float runsOnS = 0;    // it has been told to stop and still takes power
static int dryRests = 0;     // and this often on dryDay that ended in a rest
static String dryDay;
static int underloadLooks = 0;
static float goodS = 0;      // how long the pump has turned at PUMP_LOW_HZ or more in this run
static bool turned = false;  // the machine that is on now has been seen turning
static String weakSunUntil[3];  // by motor: the end of the slot in which the sun was too weak for it; for the pump, of its rest
static String tripped = "";  // "", "dry_run", "drive_fault", "drive_setup" or "changeover": nothing runs until reset_fault, not even after a power cut
static bool ready = false;   // somebody at the machine pressed the button at readyMs, and no run has used it yet
static uint32_t readyMs = 0;
static int cleared = -1;     // the motor that may start now: button pressed, horn sounded
static int waitingFor = -1;  // the mill or cutter that has its time now and waits for the button
static Water water;
static SpareSun spareSun;
static bool chargerOn = false;
static bool commissioned = false;  // the drive has our settings; asked for again after a silence, because it may have lost its power
static bool silent = false;        // we keep off the drive's cable since silentSince
static uint32_t heardAt = 0, silentSince = 0, askedAt = 0;
static uint32_t lastCheckpoint = 0;

// ---------------------------------------------------------------- outbox
// Receipts and alarms (events) are written to flash until they are sent. Telemetry is sent at once; when nobody hears it,
// one reading a minute goes to flash (readings.h).
static const int EVENT_MAX = 64;
static int evHead = 0, evCount = 0;

static String evKey(int i) { return String("ev") + String(i % EVENT_MAX); }
static void saveEventIndex() { nvs.putUInt("evQueue", evHead << 8 | evCount); }  // one write: a power cut cannot split it

static bool clockNow(struct tm &out);

static void enqueue(JsonDocument &doc) {
  doc["pump_id"] = SINCHAI_PUMP_ID;
  struct tm tmv;
  if (doc["ts"].isNull() && clockNow(tmv)) {  // stamped here, because an event may leave the board hours later
    char ts[20];
    strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", &tmv);
    doc["ts"] = ts;
  }
  String s;
  serializeJson(doc, s);
  while (!nvs.putString(evKey(evHead + evCount).c_str(), s)) {  // flash full: the oldest event makes room
    if (!evCount) return;
    nvs.remove(evKey(evHead).c_str());
    evHead = (evHead + 1) % EVENT_MAX;
    evCount--;
  }
  if (evCount < EVENT_MAX) evCount++; else evHead = (evHead + 1) % EVENT_MAX;
  saveEventIndex();
}

static void onMessage(char *topic, byte *payload, unsigned int len);

#ifdef SINCHAI_SERIAL_UPLINK
static bool simHelper = false;  // the test bench can put somebody at the machine who presses the button when it waits
static bool linkUp = true;  // the test bench can cut the link: {"type":"link","up":false}
static String rx;
static unsigned rxBytes = 0;  // of this line, also of what did not fit
static bool uplinkReady() { return linkUp; }
static bool uplinkPublish(const String &topic, const String &msg) {
  Serial.print("@"); Serial.print(topic); Serial.print(" "); Serial.println(msg);
  return true;
}
static void uplinkBegin() { rx.reserve(MQTT_BUFFER + 1); }
static void uplinkLoop() {  // one message for each pass of the loop, like the MQTT library
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c != '\n') {
      rxBytes++;
      if (rx.length() < MQTT_BUFFER) rx += c;  // the MQTT library drops such a message too
      continue;
    }
    int sp = rx.indexOf(' ');
    unsigned bytes = rxBytes;
    if (bytes > MQTT_BUFFER) {
      Serial.printf("message of %u bytes is too long\n", bytes);
    } else if (sp > 0) {
      String t = rx.substring(0, sp), p = rx.substring(sp + 1);
      onMessage((char *)t.c_str(), (byte *)p.c_str(), p.length());
      Serial.printf("message of %u bytes handled\n", bytes);  // with the link down too, so the bench can wait for it
    }
    rx = "";
    rxBytes = 0;
    return;
  }
}
#else
// Looking up and calling a broker that is not there takes many seconds, and the drive stops the motor after 5 s without
// a request. So a helper task makes the call. Only one side touches `net` and `mqtt` at a time: the helper while
// `dial` is DIALLING, the main loop otherwise.
enum { DIAL_IDLE, DIALLING, DIAL_DONE };
static std::atomic<int> dial{DIAL_IDLE};
static std::atomic<bool> ntpAnswered{false};
static WiFiClient plain;
static NetworkClientSecure tls;
static WiFiClient *net = &plain;
static PubSubClient mqtt;
static String broker, brokerCa;  // brokerCa: the broker's CA certificate (PEM). With it the board speaks TLS on port 8883
static uint16_t brokerPort = 1883;
static uint32_t lastDial = 0;
static bool uplinkReady() { return dial != DIALLING && mqtt.connected(); }
static bool uplinkPublish(const String &topic, const String &msg) { return mqtt.publish(topic.c_str(), msg.c_str()); }
static void dialTask(void *) {
  net->connect(broker.c_str(), brokerPort);  // with TLS this also checks the broker's certificate
  dial = DIAL_DONE;
  vTaskDelete(nullptr);
}
#ifdef SINCHAI_4G
// The modem of the gateway board, through the framework's own PPP support: to the rest of this file it is one more network.
// Compiled only. It has never run, because we have no board with a modem. The SIM card must not ask for a PIN.
static String apn;
static void modemTask(void *) {  // finding the network can take a minute, so not in the loop that looks after the drive
  PPP.setApn(apn.c_str());
  PPP.setPins(MODEM_TX_PIN, MODEM_RX_PIN);
  for (;; delay(10000)) {
    if (PPP.hasIP()) continue;
    PPP.end();  // begins again from the start, also after a lost connection
    if (!PPP.begin(PPP_MODEM_GENERIC)) continue;
    for (int s = 0; s < 60 && !PPP.attached(); s++) delay(1000);
    if (PPP.attached() && PPP.mode(ESP_MODEM_MODE_DATA)) PPP.waitStatusBits(ESP_NETIF_HAS_IP_BIT, 30000);
  }
}
#endif
static bool online() {
#ifdef SINCHAI_4G
  if (PPP.hasIP()) return true;
#endif
  return WiFi.status() == WL_CONNECTED;
}
static void uplinkBegin() {
  Network.begin();  // the clock below needs the network code also when neither Wi-Fi nor the modem is up yet
#ifdef SINCHAI_4G
  apn = nvs.getString("apn", "");
  if (apn.length()) xTaskCreatePinnedToCore(modemTask, "modem", 6144, nullptr, 1, nullptr, 0);
#endif
  const String ssid = nvs.getString("ssid", "");
  if (ssid.length()) WiFi.begin(ssid.c_str(), nvs.getString("wpa", "").c_str());
  broker = nvs.getString("broker", "");
  brokerCa = nvs.getString("ca", "");
  if (brokerCa.length()) {
    tls.setCACert(brokerCa.c_str());
    net = &tls;
    brokerPort = 8883;
  }
  mqtt.setClient(*net);
  mqtt.setServer(broker.c_str(), brokerPort);
  mqtt.setBufferSize(MQTT_BUFFER);  // the library's default of 256 bytes would drop a day plan
  mqtt.setSocketTimeout(2);
  mqtt.setCallback(onMessage);
  sntp_set_time_sync_notification_cb([](struct timeval *) { ntpAnswered = true; });
  configTime(19800, 0, "pool.ntp.org");  // IST
}
static void uplinkLoop() {
  if (dial == DIALLING) return;
  if (dial == DIAL_DONE) {
    dial = DIAL_IDLE;
    String id = String("edge-") + SINCHAI_PUMP_ID;
    if (net->connected() && mqtt.connect(id.c_str(), nvs.getString("mquser", "").c_str(), nvs.getString("mqpass", "").c_str())) {
      mqtt.subscribe((String("sinchai/") + SINCHAI_PUMP_ID + "/plan").c_str(), 1);
      mqtt.subscribe((String("sinchai/") + SINCHAI_PUMP_ID + "/cmd").c_str(), 1);
    }
  } else if (online() && !mqtt.connected() && (!lastDial || millis() - lastDial > 10000)) {
    lastDial = millis();
    dial = DIALLING;
    if (xTaskCreatePinnedToCore(dialTask, "dial", 12288, nullptr, 1, nullptr, 0) != pdPASS) dial = DIAL_IDLE;
    return;
  }
  mqtt.loop();
}
#endif

// One message for each pass of the loop: a long queue after a dead link must not keep the drive waiting, because it
// stops the motor after 5 s without a request.
static const String TOPIC = String("sinchai/") + SINCHAI_PUMP_ID + "/";
static void readingJson(const Reading &r, JsonDocument &tel);

static void flush() {
  if (!uplinkReady()) return;
  if (evCount > 0) {
    const String ev = nvs.getString(evKey(evHead).c_str(), "");  // empty: sent just before a power cut
    if (ev.length() && !uplinkPublish(TOPIC + "event", ev)) return;
    nvs.remove(evKey(evHead).c_str());
    evHead = (evHead + 1) % EVENT_MAX;
    evCount--;
    saveEventIndex();
    return;
  }
  static uint32_t lastMs = 0;
  Reading r;
  if (millis() - lastMs < 20 || !readingsNext(r)) return;  // days of readings: not faster than a slow line takes them
  lastMs = millis();
  JsonDocument tel;
  readingJson(r, tel);
  tel["stored"] = true;
  String s;
  serializeJson(tel, s);
  if (uplinkPublish(TOPIC + "telemetry", s)) readingsSent();
}

static void setBooking(JsonDocument &ev, const String &booking) {
  if (booking.length()) ev["booking_id"] = booking; else ev["booking_id"] = nullptr;
}
static void event(const char *type) {
  JsonDocument ev;
  ev["type"] = type;
  enqueue(ev);
}
static void event(const char *type, const String &booking) {
  JsonDocument ev;
  ev["type"] = type;
  setBooking(ev, booking);
  enqueue(ev);
}

// ---------------------------------------------------------------- clock
// Time comes from the clock chip at the start and once an hour, and is set by NTP or by the operator's phone
// ({"type":"time"}); with none of them, nothing starts. SINCHAI_TIME_SCALE is 1 on a real board; the emulated bench runs faster.
static time_t clockBase = 0;  // 0 = the system's own clock, which NTP sets
static uint32_t clockBaseMs = 0;
static time_t localNow() {  // local (IST) seconds; 0 = not known
  if (clockBase) return clockBase + (time_t)((uint64_t)(millis() - clockBaseMs) * SINCHAI_TIME_SCALE / 1000ULL);
  const time_t now = time(nullptr) + 19800;
  return now < 1700000000 ? 0 : now;
}
static bool clockFromChip() {
  const time_t t = chipRead();
  if (t) { clockBase = t; clockBaseMs = millis(); }
  return t;
}
static void keepClock() {
#ifndef SINCHAI_SERIAL_UPLINK
  if (ntpAnswered.exchange(false)) {
    clockBase = 0;
    chipWrite(localNow());
  }
#endif
  if (!clockBase || millis() - clockBaseMs < 3600000UL / SINCHAI_TIME_SCALE) return;
  clockBase += 3600;  // also keeps millis() - clockBaseMs from ever running over
  clockBaseMs += 3600000UL / SINCHAI_TIME_SCALE;
  clockFromChip();
}
static bool clockNow(struct tm &out) {
  const time_t now = localNow();
  gmtime_r(&now, &out);
  return now;
}

// ---------------------------------------------------------------- codes, flash
// 9-digit unlock code, identical to sinchai_edge.controller.unlock_code
static String unlockCode(const String &booking, JsonVariantConst m3) {
  uint8_t out[32];
  hmacSha256(secret, String(SINCHAI_PUMP_ID) + "|" + booking + "|" + (milli(m3) + 50) / 100, out);
  uint64_t v = 0;
  for (int i = 0; i < 8; i++) v = (v << 8) | out[i];
  char buf[10];
  snprintf(buf, sizeof(buf), "%09llu", (unsigned long long)(v % 1000000000ULL));
  return String(buf);
}

static void putDoc(const char *key, JsonDocument &d) {  // blobs: an NVS string stops at 4000 bytes, a day plan may not
  String s;
  serializeJson(d, s);
  if (nvs.putBytes(key, s.c_str(), s.length() + 1)) return;
  nvs.remove(key);  // no room for the old and the new copy side by side
  if (!nvs.putBytes(key, s.c_str(), s.length() + 1)) Serial.printf("flash full: %s not saved\n", key);
}
static void getDoc(const char *key, JsonDocument &d) {
  size_t n = nvs.getBytesLength(key);
  if (!n) return;
  std::unique_ptr<char[]> b(new char[n]);
  nvs.getBytes(key, b.get(), n);
  if (deserializeJson(d, (const char *)b.get())) d.clear();
}
static void savePlan() { putDoc("plan", plan); }
static void saveMeter() {
  struct tm tmv;
  char now[17];
  if (active.motor >= 0 && !totals[active.id]["start"].isNull() && clockNow(tmv)) {  // the end of its receipt, if the power goes now
    strftime(now, sizeof(now), "%Y-%m-%dT%H:%M", &tmv);
    totals[active.id]["last"] = now;
  }
  putDoc("delivered", totals);
  nvs.putFloat("budgetUsed", budgetUsed);
  lastCheckpoint = millis();
}

// Totals of old jobs would fill the flash after some weeks. The oldest go first, but never one the plan still knows.
static void forgetOldJobs() {
  static const size_t KEEP = 40;
  while (totals.size() > KEEP) {
    String old;
    for (JsonPair t : totals.as<JsonObject>()) {
      bool needed = active.id == t.key().c_str();
      for (JsonObject s : plan["slots"].as<JsonArray>()) {
        String day = String(s["start"] | "").substring(0, 10);
        needed |= strcmp(s["booking_id"] | "", t.key().c_str()) == 0 || String(t.key().c_str()).endsWith(":" + day);
      }
      if (!needed) { old = t.key().c_str(); break; }
    }
    if (!old.length()) return;
    totals.remove(old);
  }
}

// ---------------------------------------------------------------- messages
// A message comes from outside, so everything the control loop relies on is checked here, once. A message that does
// not fit is reported and changes nothing.
static bool isText(JsonVariantConst v, size_t most) {  // | and line breaks divide the signed text, so no part may contain them
  const char *s = v.as<const char *>();
  if (!s || !*s || strlen(s) > most) return false;
  for (; *s; s++)
    if (*s == '|' || (unsigned char)*s < 32) return false;
  return true;
}
static bool isNumberOrMissing(JsonVariantConst v) { return v.isNull() || v.is<float>(); }
static bool isMinute(JsonVariantConst v) {  // 2024-12-10T10:00
  const char *s = v.as<const char *>(), *shape = "0000-00-00T00:00";
  if (!isText(v, 32) || strlen(s) < 16) return false;
  for (int i = 0; i < 16; i++)
    if (shape[i] == '0' ? !isdigit((unsigned char)s[i]) : s[i] != shape[i]) return false;
  return true;
}
static const char *planProblem(JsonVariantConst p) {
  if (!p.is<JsonObjectConst>()) return "not an object";
  if (!isText(p["pump_id"], 32)) return "pump_id";
  if (!p["version"].is<int>()) return "version";
  if (!p["budget_remaining_m3"].is<float>()) return "budget_remaining_m3";
  JsonVariantConst cap = p["load_kwh"];
  if (!cap.isNull() && !cap.is<JsonObjectConst>()) return "load_kwh";
  if (!isNumberOrMissing(cap["mill"]) || !isNumberOrMissing(cap["chaff"]) || !isNumberOrMissing(cap["battery"])) return "load_kwh";
  if (!p["slots"].is<JsonArrayConst>()) return "slots";
  for (JsonVariantConst s : p["slots"].as<JsonArrayConst>()) {
    if (!s.is<JsonObjectConst>()) return "slot";
    if (!isMinute(s["start"]) || !isMinute(s["end"])) return "slot time";
    if (!isText(s["kind"], 16)) return "slot kind";  // a kind this firmware does not know is allowed: nothing runs then
    if (!s["booking_id"].isNull() && !isText(s["booking_id"], 40)) return "booking_id";
    if (!isNumberOrMissing(s["m3"])) return "m3";
    if (!s["paid"].isNull() && !s["paid"].is<bool>()) return "paid";
  }
  return nullptr;
}
static void badMessage(const char *why) {
  JsonDocument ev;
  ev["type"] = "bad_message"; ev["why"] = why;
  enqueue(ev);
}

static void onPlan(JsonDocument &doc) {
  if (const char *why = planProblem(doc)) return badMessage(why);
  const int version = doc["version"], held = plan["version"] | INT_MIN;
  const char *why = !goodSignature(secret, planText(doc), doc["mac"]) ? "signature"
                    : strcmp(doc["pump_id"] | "", SINCHAI_PUMP_ID) != 0    ? "pump_id"
                    : version < held                                  ? "version" : nullptr;
  if (why) {
    JsonDocument ev;
    ev["type"] = "plan_refused"; ev["why"] = why; ev["version"] = version;
    return enqueue(ev);
  }
  if (version == held) return;  // the broker keeps the last plan and sends it again on every connection
  for (JsonObject s : doc["slots"].as<JsonArray>()) {  // keep payments already granted on this device
    if (s["booking_id"].isNull()) continue;
    for (JsonObject o : plan["slots"].as<JsonArray>())
      if (o["booking_id"] == s["booking_id"] && (o["paid"] | false)) s["paid"] = true;
  }
  plan = doc;
  budgetUsed = 0;  // the platform takes the receipts off the limit; what this pump gave since the last one it cannot know yet
  for (JsonPairConst t : totals.as<JsonObjectConst>())
    if (!t.value()["start"].isNull()) budgetUsed += (t.value()["m3"] | 0.0f) - (t.value()["told"] | 0.0f);
  forgetOldJobs();
  savePlan();
  saveMeter();
  JsonDocument ev;
  ev["type"] = "plan_accepted"; ev["version"] = plan["version"];
  enqueue(ev);
}

static void refuseCode(const String &booking, const char *why) {
  JsonDocument ev;
  ev["type"] = "unlock_rejected";
  setBooking(ev, booking);
  ev["why"] = why;
  enqueue(ev);
}

// Without a booking (from the keypad) the code may be for any one in the plan. Farmers may type theirs in any order. A
// booking that a code has opened is paid, so the same code again gives nothing.
static void onUnlock(const String &of, const String &code) {
  static int wrong = 0;
  static uint32_t waitFrom = 0;
  static bool waiting = false;
  if (waiting && millis() - waitFrom >= CODE_WAIT_S * 1000UL / SINCHAI_TIME_SCALE) waiting = false;
  if (waiting) return refuseCode(of, "wait");
  for (JsonObject s : plan["slots"].as<JsonArray>()) {
    const String booking = s["booking_id"] | "";
    if (of.length() ? booking != of : !booking.length()) continue;
    if (!secret.length() || unlockCode(booking, s["m3"]) != code) continue;
    wrong = 0;
    if (s["paid"] | false) return refuseCode(booking, "used");
    for (JsonObject o : plan["slots"].as<JsonArray>())
      if (booking == (o["booking_id"] | "")) o["paid"] = true;
    savePlan();
    return event("unlocked", booking);
  }
  if (++wrong >= WRONG_CODES) {
    wrong = 0;
    waiting = true;
    waitFrom = millis();
  }
  refuseCode(of, "wrong");
}

// Somebody may have a hand in the machine, so the hold is kept in flash and only a person ends it. `by`: "person"; "wire",
// the red button, which cuts the drive's torque without this board; "machine", a mill or cutter that stopped turning.
static void countStop() { nvs.putUInt("stopN", ++stopN); }

static void hold(const char *by) {
  if (held) return;
  held = true;
  nvs.putBool("held", held);
  countStop();
  JsonDocument ev;
  ev["type"] = "stopped"; ev["by"] = by;
  enqueue(ev);
}

// The red button, seen at any moment, also while nothing runs: letting it go must not start anything.
static void seeStop() {
  if (!stopSeen) {
    stopSeen = true;
    nvs.putBool("stopSeen", true);
    event("stop_seen");
  }
  hold("wire");
}

// Something is wrong and a person has to look at it. The drive forgets most of its faults without power, and a contactor that
// sticks now and then looks healthy in the morning, so the reason is kept in flash like a hold.
static void trip(const char *why) {
  tripped = why;
  nvs.putString("tripped", tripped);
  countStop();
}

static void tripOnFault(const Drive &d) {
  trip("drive_fault");
  JsonDocument ev;
  ev["type"] = "drive_fault"; ev["lft"] = d.lft;
  enqueue(ev);
}

static void closeJob();

// Somebody stands at the mill or the cutter, sees that all hands are clear, and lets it start once. A press while one of them
// runs does nothing: that run may end by itself, and the next one needs somebody who looks again.
static void pressReady() {
  static const char *const NOTHING = nullptr;
  if (held || tripped.length() || active.motor > 0) return;
  ready = true;
  readyMs = millis();
  JsonDocument ev;
  ev["type"] = "ready_pressed"; ev["load"] = waitingFor > 0 ? KIND[waitingFor] : NOTHING; ev["by"] = "button";
  enqueue(ev);
}

static void forgetReady() {
  sound(false);
  ready = false;
  cleared = waitingFor = -1;
}

// Someone has looked at the machine and fixed the cause: clear the fault or the stop and let the plan go on.
static void acknowledge() {
  const Drive d = silent ? Drive() : readDrive();
  if ((d.ok && d.sto) || stopPressed()) {  // our own input is known also while the energy meter does not answer
    JsonDocument ev;
    ev["type"] = "reset_refused"; ev["why"] = "the emergency stop is still pressed";
    enqueue(ev);
    return;
  }
  if (d.ok && d.fault && !d.noSun && !tripped.length()) {  // the drive tripped after the last look at it
    tripOnFault(d);
    if (active.motor >= 0) closeJob();
  }
  // Never under a running motor. A silent drive gets none: its fault shows when it is back.
  if (!silent && (tripped.length() || held || active.motor < 0)) { writeCmd(0); writeCmd(CMD_FAULT_RESET); }
  if (tripped.length()) {
    JsonDocument ev;
    ev["type"] = "acknowledged"; ev["fault"] = tripped;
    enqueue(ev);
  } else if (held) {
    JsonDocument ev;
    ev["type"] = "acknowledged"; ev["fault"] = "stopped";
    enqueue(ev);
  }
  tripped = "";
  nvs.putString("tripped", tripped);
  held = false;
  nvs.putBool("held", false);
  underloadS = lowS = noWaterS = 0;
  dryRests = 0;
}

static void refuse(const char *command, const char *why) {
  JsonDocument ev;
  ev["type"] = "command_refused"; ev["command"] = command; ev["why"] = why;
  enqueue(ev);
}

// The keypad on the cabinet: a farmer types the nine digits and #. 0 and # is the reset of somebody who stands at the machine
// and has no network: the red button has to be out, and mill and cutter still wait for their ready button. * begins again.
static void onKey(char k) {
  static String typed;
  static uint32_t lastMs = 0;
  if (millis() - lastMs > KEY_WAIT_MS) typed = "";
  lastMs = millis();
  if (k == '*') typed = "";
  else if (isdigit((unsigned char)k)) { if (typed.length() < 10) typed += k; }
  else if (k == '#') {
    if (typed == "0") acknowledge(); else if (typed.length()) onUnlock("", typed);
    typed = "";
  }
}

// Stopping is always allowed. What lets a machine run again has to be signed: a code signs itself, and a reset names the stop
// that it ends.
static void onCommand(JsonDocument &doc) {
  const String type = doc["type"] | "";
  if (type == "unlock") {
    if ((!doc["booking_id"].isNull() && !isText(doc["booking_id"], 40)) || !isText(doc["code"], 16)) return badMessage("unlock");
    onUnlock(doc["booking_id"] | "", doc["code"] | "");
  } else if (type == "stop") {
    driveStop();
    hold("person");
  } else if (type == "reset_fault") {
    const long long n = doc["stop_n"] | -1LL;
    if (!goodSignature(secret, commandText("reset_fault", SINCHAI_PUMP_ID, n), doc["mac"])) return refuse("reset_fault", "signature");
    if (n != stopN || !(held || tripped.length())) return refuse("reset_fault", "old");
    acknowledge();
  } else if (type == "time") {
    const long long t = doc["local_epoch"] | 0LL;
    if (!plausible(t)) return badMessage("time");
    if (!goodSignature(secret, commandText("time", SINCHAI_PUMP_ID, t), doc["mac"])) return refuse("time", "signature");
    if (t < localNow() - 3600) return refuse("time", "old");
    clockBase = (time_t)t;
    clockBaseMs = millis();
    chipWrite(clockBase);
    event("clock_set");
#ifdef SINCHAI_SERIAL_UPLINK
  } else if (type == "ready") {  // the button is at the machine, so on a real board no message can press it
    pressReady();
  } else if (type == "red_button") {  // nor this one
    simStop = doc["pressed"] | false;
  } else if (type == "keys") {  // and none can type on the keypad
    for (const char *k = doc["keys"] | ""; *k; k++) onKey(*k);
  } else if (type == "link") {
    linkUp = doc["up"] | true;
  } else if (type == "provision") {  // on a real board this is written once at install time
    secret = doc["secret"] | "";
    nvs.putString("secret", secret);
    contactorsFitted = doc["contactors"] | true;
    nvs.putBool("contactors", contactorsFitted);
    stopSeen = doc["stop_seen"] | stopSeen;  // the bench only: a real board has to see it
    nvs.putBool("stopSeen", stopSeen);
    simHelper = doc["helper"] | false;
    nvs.putBool("helper", simHelper);
    old.fitted = doc["old_controller"] | false;  // takes effect at the next start of the board
    nvs.putBool("old", old.fitted);
    litresPerPulse = doc["litres"] | 100.0f;
    nvs.putFloat("litres", litresPerPulse);
    for (const char *key : {"pumpKw", "pumpM3h", "pumpM", "millKw", "chaffKw", "oldIdle"})  // also at the next start
      if (doc[key].is<float>()) nvs.putFloat(key, doc[key]);
    event("provisioned");
#endif
#ifdef SINCHAI_SIM_CONTACTORS
  } else if (type == "contactor") {
    auto which = [&](const char *key) { const char *k = doc[key] | ""; return strlen(k) == 2 && k[0] == 'K' ? k[1] - '1' : -1; };
    simStuck = which("stuck_closed");
    simFails = which("fails_to_close");
    simMove();  // a freed contactor drops out at once if its coil is off
    event("contactor_set");
#endif
  } else {
    badMessage("type");
  }
}

static void onMessage(char *topic, byte *payload, unsigned int len) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, len) || doc.overflowed()) return badMessage("not JSON");
  String t(topic);
  if (t.endsWith("/plan")) onPlan(doc);
  else if (t.endsWith("/cmd")) onCommand(doc);
}

// ---------------------------------------------------------------- what should run now
static Job wantedNow(const char *now) {
  Job want;
  JsonObject slot;
  for (JsonObject s : plan["slots"].as<JsonArray>())
    if (strcmp(s["start"] | "", now) <= 0 && strcmp(now, s["end"] | "") < 0) { slot = s; break; }
  if (slot.isNull()) return want;
  const String kind = slot["kind"] | "", booking = slot["booking_id"] | "";
  want.end = slot["end"] | "";
  if (kind == "water" && (slot["paid"] | false)) {
    want.id = booking.length() ? booking : String("-");
    want.booking = booking;
    if (budgetUsed >= plan["budget_remaining_m3"].as<float>()) {
      if (active.motor == 0 && active.id == want.id) event("budget_cutoff", booking);
    } else if ((totals[want.id]["m3"] | 0.0f) < (slot["m3"] | 0.0f) && strcmp(now, weakSunUntil[0].c_str()) >= 0) {
      want.motor = 0;
    }
    return want;
  }
  if (!contactorsFitted) return want;
  const int motor = kind == "water" || kind == "mill" ? 1 : kind == "chaff" ? 2 : -1;  // unpaid water: do not waste the sun
  if (motor < 0) return want;
  want.id = String(MOTOR[motor]) + ":" + String(slot["start"] | "").substring(0, 10);
  if ((plan["load_kwh"][MOTOR[motor]] | 0.0f) - (totals[want.id]["kwh"] | 0.0f) <= LOAD_LEFT_KWH) return want;
  if (strcmp(now, weakSunUntil[motor].c_str()) < 0) return want;
  want.motor = motor;
  return want;
}

// A mill or cutter passes here only after the ready button and then the horn; the pump always.
static Job onceReady(Job want) {
  waitingFor = -1;
  if (want.motor != cleared) cleared = -1;
  if (want.motor <= 0) { sound(false); return want; }
  const int motor = want.motor;
  if (!stopSeen) {  // maybe the drive's factory bridge is still in, and then every red button is dead (PKR47019 p.62)
    sound(false);
    want.motor = -1;
    if (askedStop == motor) return want;
    askedStop = motor;
    JsonDocument ev;
    ev["type"] = "stop_not_seen"; ev["load"] = KIND[motor];
    enqueue(ev);
    return want;
  }
  if (cleared == motor) return want;
  want.motor = -1;
  if (!ready || secondsSince(readyMs) > READY_S) {
    sound(false);
    waitingFor = motor;
    return want;
  }
  if (!hornOn) {
    sound(true);
    JsonDocument ev;
    ev["type"] = "horn"; ev["load"] = KIND[motor]; ev["seconds"] = HORN_S;
    enqueue(ev);
  }
  if (secondsSince(hornMs) < HORN_S) return want;
  sound(false);
  ready = false;  // good for one run
  want.motor = cleared = motor;
  return want;
}

// ---------------------------------------------------------------- control loop
static double rounded(float x, int digits) { const double f = pow(10, digits); return round(x * f) / f; }

static void openJob(const Job &want, const char *now) {
  active = want;
  startedJob = "";
  underloadS = lowS = goodS = idleS = 0;
  turned = false;
  water.newRun();
  if (totals[active.id]["start"].isNull()) totals[active.id]["start"] = now;  // kept through a power cut until the receipt
  saveMeter();
  JsonDocument ev;
  ev["type"] = "slot_started"; ev["load"] = KIND[active.motor];
  setBooking(ev, active.booking);
  enqueue(ev);
}

// m3 and kwh are the job's totals so far, so a lost or repeated message never loses or doubles anything. `cut`: the run ended
// with the power, when it was last saved.
static void receipt(const String &id, bool cut) {
  JsonDocument ev;
  JsonObject t = totals[id];
  if (id.startsWith("mill:") || id.startsWith("chaff:")) {
    ev["type"] = "load_completed"; ev["load"] = id.substring(0, id.indexOf(':')); ev["day"] = id.substring(id.indexOf(':') + 1);
  } else {
    ev["type"] = "slot_completed"; ev["booking_id"] = id;
    ev["m3"] = rounded(t["m3"] | 0.0f, 3);
    ev["method"] = t["estimated"] | true ? "drive-estimate" : "meter";
    if (litresPerPulse > 0) ev["drive_m3"] = rounded(t["drive_m3"] | 0.0f, 3);
  }
  ev["start"] = t["start"];
  ev["kwh"] = rounded(t["kwh"] | 0.0f, 4);
  if (cut) ev["ts"] = t["last"].isNull() ? t["start"] : t["last"];
  enqueue(ev);  // first: a power cut in between sends it twice, which adds nothing
  t["told"] = t["m3"];
  t.remove("start");
  t.remove("last");
  saveMeter();
}

// After a power cut a run goes on under its first start time if it is still its turn. If not, it gets its receipt now, so its
// water stands beside the hours in which it came and not on the next run of the same booking.
static void closeCutRuns(const Job &planned) {
  String cut;
  for (JsonPair t : totals.as<JsonObject>()) {
    const char *id = t.key().c_str();
    if (!t.value()["start"].isNull() && active.id != id && !(planned.motor >= 0 && planned.id == id)) cut = id;
  }
  if (cut.length()) receipt(cut, true);  // one at each look is enough
}

static void closeJob() {
  driveStop();
  if (active.motor == 0) {
    water.tail = true;
    if (water.differs()) {
      JsonDocument odd;
      odd["type"] = "meter_mismatch"; odd["booking_id"] = active.id;
      odd["meter_m3"] = rounded(water.runMeter, 2); odd["drive_m3"] = rounded(water.runDrive, 2);
      enqueue(odd);
    }
  }
  receipt(active.id, false);
  active = Job();
  cleared = -1;
}

static void dryWell() {
  trip("dry_run");
  event("dry_run_cutoff", active.id);
}

static void measureWater(const Drive &d, float dtH) {
  const float counted = water.counted();
  if (counted > 0) noWaterS = dryRests = 0;
  else if (old.fitted && litresPerPulse > 0 && active.motor == 0 && d.running && d.kw > old.idleKw) noWaterS += dtH * 3600;
  if (active.motor != 0) {  // the last water of the farmer before: nobody pays for it, but it came out of the ground
    if (water.tail) budgetUsed += counted;
    water.tail = water.tail && (d.running || d.hz > 0);
    return;
  }
  const float drive = d.running ? flowEstimate(d.hz, d.kw) * dtH : 0;
  bool estimated = totals[active.id]["estimated"] | false, fellSilent;
  const float m3 = water.bill(drive, counted, d.running ? dtH * 3600 : 0, estimated, fellSilent);
  totals[active.id]["m3"] = (totals[active.id]["m3"] | 0.0f) + m3;
  totals[active.id]["drive_m3"] = (totals[active.id]["drive_m3"] | 0.0f) + drive;
  totals[active.id]["estimated"] = estimated;
  budgetUsed += m3;
  if (!fellSilent) return;
  if (old.fitted) return dryWell();
  JsonDocument ev;
  ev["type"] = "meter_silent"; ev["booking_id"] = active.id; ev["since_s"] = (int)water.noPulseS;
  enqueue(ev);
}

// Too little sun for the pump's motor. It stands for a while and is then tried again, in this slot or in the next one of whoever
// has paid: only a start shows whether there is enough sun. Beside another maker's controller nobody knows the speed, so a dry well
// looks the same; there only water shows that it was the sun.
static void restPump(const Drive &d) {
  const time_t end = localNow() + PUMP_REST_S;
  struct tm tmv;
  char until[17];
  gmtime_r(&end, &tmv);
  strftime(until, sizeof(until), "%Y-%m-%dT%H:%M", &tmv);
  lowS = noWaterS = 0;
  if (old.fitted && litresPerPulse > 0) {
    const String day = String(until).substring(0, 10);
    dryRests = day == dryDay ? dryRests + 1 : 1;
    dryDay = day;
    if (dryRests >= OLD_DRY_RESTS) return dryWell();
  }
  weakSunUntil[0] = until;
  JsonDocument ev;
  ev["type"] = "pump_low_sun"; ev["freq_hz"] = rounded(d.hz, 1); ev["until"] = until;
  setBooking(ev, active.booking);
  enqueue(ev);
}

// Add what just happened to the running job's totals, and watch for a dry well or a starved machine.
static void measure(const Drive &d, float dtH) {
  measureWater(d, dtH);
  if (active.motor < 0 || !d.running) return;
  totals[active.id]["kwh"] = (totals[active.id]["kwh"] | 0.0f) + d.kw * dtH;
  if (active.motor > 0) {
    lowS = d.kw < (active.motor == 1 ? MILL_LOW_KW : CHAFF_LOW_KW) && !output.switching() ? lowS + dtH * 3600 : 0;
    if (lowS >= LOW_S) {
      lowS = 0;
      weakSunUntil[active.motor] = active.end;
      JsonDocument ev;
      ev["type"] = String(MOTOR[active.motor]) + "_low_sun"; ev["power_kw"] = rounded(d.kw, 3);
      enqueue(ev);
    }
  } else {
    if (old.fitted) {  // it reports no faults: all we see is that it does not run
      const float before = idleS;
      idleS = d.kw <= old.idleKw ? idleS + dtH * 3600 : 0;
      if (before < OLD_IDLE_S && idleS >= OLD_IDLE_S) event("controller_idle", active.booking);
    }
    lowS = d.hz > 0 && d.hz < PUMP_LOW_HZ ? lowS + dtH * 3600 : 0;
    if (d.hz >= PUMP_LOW_HZ) goodS += dtH * 3600;
    if (!tripped.length() && (lowS >= LOW_S || noWaterS >= OLD_DRY_S)) restPump(d);
    const float expected = powerAtSpeed(d.hz / 50.0f);
    const bool dry = expected > 0.3f && d.kw < 0.6f * expected;
    underloadS = dry ? underloadS + dtH * 3600 : 0;
    underloadLooks = dry ? underloadLooks + 1 : 0;  // one reading may have been cut in two by a fault: speed from before, power from after
    if (underloadS >= DRY_RUN_PERSIST_S && underloadLooks > 1 && !tripped.length()) dryWell();
  }
  if (millis() - lastCheckpoint > CHECKPOINT_MS) saveMeter();  // a power cut loses at most this much metering
}

// The drive would not do what it is told, or not protect this motor. Looked at again after the reset.
static void notSetUp(const Wrong &w) {
  trip("drive_setup");
  JsonDocument ev;
  ev["type"] = "drive_not_set_up"; ev["load"] = KIND[w.motor]; ev["setting"] = w.setting->name; ev["reads"] = w.reads;
  ev["needs"] = w.setting->needs;
  enqueue(ev);
}

static void changeoverFailed() {
  if (output.wrong.setting) return notSetUp(output.wrong);
  trip("changeover");
  JsonDocument ev;
  ev["type"] = "changeover_failed"; ev["why"] = output.failed;
  enqueue(ev);
}

static void continueChangeover(const Job &want, Drive &d, const char *now) {
  // The contactor is closed and the motor turns: from here on the energy is this job's.
  if (output.state == Step::start && d.running && active.motor < 0 && want.motor == output.target) openJob(want, now);
  const int from = output.current;
  output.step(d, want.motor);
  if (output.failed.length()) return changeoverFailed();
  if (output.state == Step::start) startedJob = want.id;
  if (output.switching()) return;
  if (active.motor < 0) cleared = -1;  // the contactor is in, the motor is off: a mill or cutter needs the button again
  JsonDocument ev;
  ev["type"] = "changeover"; ev["to"] = MOTOR[output.current]; ev["seconds"] = rounded(output.seconds, 2);
  if (from < 0) ev["from"] = nullptr; else ev["from"] = MOTOR[from];
  enqueue(ev);
}

static void begin(const Job &want, Drive &d, const char *now) {
  if (contactorsFitted && !output.ready(want.motor)) {
    output.request(want.motor, d);
    d.running = false;
    return;
  }
  if (startPhase != Start::none) return;  // the drive is being started
  if (d.running) return openJob(want, now);
  if (startedJob == want.id && secondsSince(startMs) < RETRY_START_S) return;
  Wrong wrong;
  if (!readSettings(want.motor, contactorsFitted, ONCE | EACH, wrong)) return;  // no answer: asked again at the next look
  if (wrong.setting) return notSetUp(wrong);
  startedJob = want.id;
  driveStart();
}

// A mill or cutter that should turn and does not. A drive in too little sun waits at 0 Hz and goes on by itself when the
// cloud has passed, so that counts too.
static bool standsStill(const Drive &d) {
  if (active.motor <= 0 || (d.fault && !d.noSun)) return false;
  turned |= d.hz > 0;
  return !d.running || (turned && d.hz == 0);
}

// The drive should be running the pump; if it is not, start it again. A submersible pump has no hand near it. A mill or
// cutter in this state has been held already.
static void keepRunning(const Drive &d) {
  if (d.running || startPhase != Start::none || secondsSince(startMs) < RETRY_START_S) return;
  JsonDocument ev;
  ev["type"] = "restart"; ev["state"] = stateName(d.eta);
  setBooking(ev, active.booking);
  enqueue(ev);
  driveStart();
}

// The charger and the drive both search for the panels' best working point, so the charger may only run when the drive
// does not search: at full speed, or stopped with nothing to run; charger.h keeps it from being switched with every cloud. The
// charger has no meter, so its energy is not known here: `load_kwh.battery` above zero allows it, and it stops by itself when
// the packs are full.
static void setCharger(bool on) {
  chargerOn = on;
  digitalWrite(PIN_CHARGER_EN, on ? HIGH : LOW);
}
static void charge(const Drive &d, const Job &want, float dtH) {
  const bool fullSpeed = d.running && d.hz >= 49.5f;
  const bool nothingToRun = want.motor < 0 && !output.switching() && startPhase == Start::none && !d.running && d.hz == 0.0f;
  setCharger(spareSun.step(dtH * 3600, fullSpeed || nothingToRun, d.running && d.hz < CHARGER_LOW_HZ,
                           (plan["load_kwh"]["battery"] | 0.0f) > 0.005f));
}

static void control(const Drive &reading, bool startFailed, float dtH, const char *now) {
  Drive d = reading;
  measure(d, dtH);
  if (old.fitted) {
    const float before = runsOnS;
    runsOnS = !d.running && d.kw > old.idleKw ? runsOnS + dtH * 3600 : 0;
    if (before < OLD_RUNS_ON_S && runsOnS >= OLD_RUNS_ON_S) {
      JsonDocument ev;
      ev["type"] = "controller_runs_on"; ev["power_kw"] = rounded(d.kw, 3);
      enqueue(ev);
    }
  }
  if (d.fault && !d.noSun && !tripped.length()) tripOnFault(d);
  const bool lost = contactorsFitted && active.motor >= 0 && !output.switching() && contactLost(active.motor);
  if (lost && !d.sto) {  // K2 and K3 also drop through the stop relay: was it a red button, pressed just after that reading?
    const Drive again = readDrive();
    d.sto = again.ok && again.sto;
  }
  if (d.sto) {  // seen at any moment, also while nothing runs: letting the button go must not start anything
    seeStop();
    if (contactorsFitted) {  // the motor has no current any more. The next start looks at all three contactors again
      output.giveUp();
      openAll();
    }
  } else if (standsStill(d)) hold("machine");
  else if (d.noSun && active.motor == 0 && goodS < LOW_S) restPump(d);  // the supply fell away under the load of the start, as at sunrise
  if (lost && !d.sto) {
    output.lost();
    changeoverFailed();
  }

  const Job planned = wantedNow(now);
  closeCutRuns(planned);
  Job want;
  if (tripped.length() || held || d.fault) forgetReady(); else want = onceReady(planned);
  if (startFailed && want.motor >= 0 && active.motor < 0) {
    JsonDocument ev;
    ev["type"] = "start_failed"; ev["why"] = String("drive stays in ") + stateName(d.eta);
    setBooking(ev, want.booking);
    enqueue(ev);
    if (want.motor > 0) want.motor = cleared = -1;  // a mill or cutter needs the button again
  }

  if (active.motor >= 0) {
    if (want.motor == active.motor && want.id == active.id) {
      active = want;  // the same farmer's next slot, or a new plan: the machine keeps running
    } else {
      closeJob();
      d.running = false;
    }
  }
  if (output.switching()) {
    continueChangeover(want, d, now);
  } else if (want.motor >= 0 && active.motor < 0) {
    begin(want, d, now);
  } else if (want.motor >= 0) {
    keepRunning(d);
  } else if (d.running || startPhase != Start::none) {
    driveStop();
    d.running = false;
  }
  charge(d, want, dtH);
}

// ---------------------------------------------------------------- the cable to the drive
static void goSilent() {
  static const char *const NOTHING = nullptr;
  const char *load = active.motor >= 0 ? KIND[active.motor] : NOTHING;
  if (active.motor >= 0) closeJob(); else driveStop();  // one last stop: the drive may still hear us
  silent = true;
  commissioned = false;
  silentSince = askedAt = millis();
  output.giveUp();
  startedJob = "";
  forgetReady();
  setCharger(spareSun.step(0, false, false, false));  // nobody knows whether the drive is searching for the best working point
  if (!heardAt) return;  // at sunrise the board is awake before the drive
  JsonDocument ev;
  ev["type"] = "drive_silent"; ev["load"] = load;
  enqueue(ev);
}

// One reading; not ok when the drive does not answer or we keep silent.
static Drive listenToDrive() {
  static uint32_t firstAsked = 0;
  Drive d;
  if (silent) {
    if (contactorsFitted && millis() - silentSince >= RAMP_DOWN_MS) openAll();
    if (millis() - askedAt < LISTEN_EVERY_MS) return d;
    askedAt = millis();
  }
  if (!firstAsked) firstAsked = millis();
  if (!commissioned) commissioned = commissionDrive();
  if (commissioned) d = readDrive();
  if (d.ok && silent) {  // it is back; we go on only from a stopped drive
    if (d.running || d.hz > 0) {
      driveStop();
      commissioned = d.ok = false;
      return d;
    }
    silent = false;
    if (heardAt) {
      JsonDocument ev;
      ev["type"] = "drive_answers"; ev["after_s"] = (millis() - silentSince) / 1000;
      enqueue(ev);
    }
  }
  if (d.ok) heardAt = millis();
  else if (!silent && millis() - (heardAt ? heardAt : firstAsked) >= DEAF_MS) goSilent();
  return d;
}

static void readingJson(const Reading &r, JsonDocument &tel) {
  static const char *const NOTHING = nullptr;
  const time_t t = r.t;
  struct tm tmv;
  char ts[20];
  gmtime_r(&t, &tmv);
  strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", &tmv);
  const bool ok = r.flags & READ_DRIVE_OK;
  tel["pump_id"] = SINCHAI_PUMP_ID;
  tel["ts"] = ts; tel["drive_ok"] = ok; tel["eta"] = r.eta; tel["freq_hz"] = r.hz10 / 10.0; tel["power_kw"] = r.watts / 1000.0;
  tel["lft"] = r.lft; tel["charger_on"] = (r.flags & READ_CHARGER) != 0; tel["held"] = (r.flags & READ_HELD) != 0; tel["stop_n"] = r.stopN;
  tel["stop_seen"] = (r.flags & READ_STOP_SEEN) != 0;
  tel["waiting_ready"] = r.waiting > 0 ? KIND[r.waiting] : NOTHING;
  tel["state"] = ok ? stateName(r.eta) : NOTHING;
  tel["load"] = r.load >= 0 ? KIND[r.load] : NOTHING;
  if (contactorsFitted)
    for (int k = 0; k < 3; k++) tel["contactors"][String("K") + (k + 1)] = (r.flags & READ_K1 << k) != 0;
  tel["budget_left_m3"] = r.budget100 / 100.0;
}

static void report(const Drive &d) {
  static uint32_t minute = 0;
  Reading r = {};
  r.t = localNow();
  r.hz10 = lroundf(d.hz * 10); r.watts = lroundf(d.kw * 1000); r.eta = d.eta; r.lft = d.lft;
  r.budget100 = lroundf(((plan["budget_remaining_m3"] | 0.0f) - budgetUsed) * 100);
  r.stopN = stopN;
  r.flags = (d.ok ? READ_DRIVE_OK : 0) | (chargerOn ? READ_CHARGER : 0) | (held ? READ_HELD : 0) | (stopSeen ? READ_STOP_SEEN : 0);
  for (int k = 0; contactorsFitted && k < 3; k++) r.flags |= contactClosed(k) ? READ_K1 << k : 0;
  r.load = active.motor; r.waiting = waitingFor;
  if (uplinkReady()) {
    JsonDocument tel;
    readingJson(r, tel);
    if (active.booking.length()) tel["active_booking"] = active.booking; else tel["active_booking"] = nullptr;
    if (tripped.length()) tel["tripped"] = tripped; else tel["tripped"] = nullptr;
    String s;
    serializeJson(tel, s);
    if (uplinkPublish(TOPIC + "telemetry", s)) return;
  }
  if (r.t / 60 == minute) return;
  minute = r.t / 60;
  readingsAdd(r);
}

void setup() {
  contactorsBegin();  // first of all: every coil off
  pinMode(PIN_CHARGER_EN, OUTPUT);
  setCharger(false);
  readyBegin();
  Serial.setRxBufferSize(8192);
  Serial.begin(115200);
  Serial.println("SinchaiSlot Edge starts");  // the bench tells by this line whether a restart was ours
#ifndef SINCHAI_SERIAL_UPLINK
  Wire.begin(PIN_SDA, PIN_SCL);
#endif
  if (!nvs.begin("sinchai", false, "edge")) {  // unreadable after a flash fault: start empty, like the framework does
    nvs_flash_erase_partition("edge");
    nvs.begin("sinchai", false, "edge");
  }
  secret = nvs.getString("secret", "");
  old.fitted = nvs.getBool("old", false);
  old.meter = nvs.getUChar("oldMeter", old.meter);
  old.power = nvs.getUShort("oldPower", old.power);
  old.unit = nvs.getFloat("oldUnit", old.unit);
  old.baud = nvs.getUInt("oldBaud", old.baud);
  old.idleKw = nvs.getFloat("oldIdle", old.idleKw);
  const Plates usual = plates;
  plates = {nvs.getFloat("pumpKw", usual.kw), nvs.getFloat("pumpM3h", usual.q), nvs.getFloat("pumpM", usual.h),
            nvs.getFloat("millKw", usual.millKw), nvs.getFloat("chaffKw", usual.chaffKw)};
  if (!plates.good()) plates = usual;  // a slip of the finger must not divide by zero
  contactorsFitted = !old.fitted && nvs.getBool("contactors", true);
  driveBegin();
  held = nvs.getBool("held", false);
  tripped = nvs.getString("tripped", "");
  stopN = nvs.getUInt("stopN", 0);
  stopSeen = nvs.getBool("stopSeen", false);
  litresPerPulse = nvs.getFloat("litres", 100);
  flowMeterBegin();
  readingsBegin();
#ifdef SINCHAI_SERIAL_UPLINK
  simHelper = nvs.getBool("helper", false);
#endif
  budgetUsed = nvs.getFloat("budgetUsed", 0);
  evHead = (nvs.getUInt("evQueue", 0) >> 8) % EVENT_MAX;
  evCount = min<int>(nvs.getUInt("evQueue", 0) & 0xFF, EVENT_MAX);
  getDoc("plan", plan);
  getDoc("delivered", totals);
  uplinkBegin();
  const esp_task_wdt_config_t dog = {.timeout_ms = WATCHDOG_S * 1000, .idle_core_mask = 1, .trigger_panic = true};
  if (esp_task_wdt_reconfigure(&dog) != ESP_OK) esp_task_wdt_init(&dog);  // the framework may have started it already
  enableLoopWDT();  // fed by the framework before every loop()
  JsonDocument ev;
  ev["type"] = "boot"; ev["plan_version"] = plan["version"];
  if (clockFromChip()) ev["clock"] = "chip"; else ev["clock"] = nullptr;
  enqueue(ev);
}

void loop() {
  static uint32_t last = 0, lastRead = 0, lastReport = 0;
  uplinkLoop();
  flush();
  keepClock();
  if (readyPressed()) pressReady();
  if (stopPressed()) { seeStop(); driveStop(); }  // at once, also while the energy meter does not answer
  if (const char k = keyTyped()) onKey(k);
  const bool busy = output.switching() || startPhase != Start::none || hornOn;
  if (last && millis() - last < (busy ? BUSY_PERIOD_MS : CONTROL_PERIOD_MS)) { delay(1); return; }
  last = millis();

  const bool startFailed = startPhase != Start::none && driveStartPoll() < 0;
  const uint32_t readAt = millis();
  const Drive d = listenToDrive();

  struct tm tmv;
  char minute[17];
  if (!clockNow(tmv)) { setCharger(false); return; }  // no clock yet: nothing runs
  strftime(minute, sizeof(minute), "%Y-%m-%dT%H:%M", &tmv);

  if (d.ok) {
    // A reading that was lost on the cable is made up by the next: the drive stops by itself after 5 s of silence.
    const float dtH = lastRead ? (readAt - lastRead) * (float)SINCHAI_TIME_SCALE / 3600000.0f : 0.0f;
    lastRead = readAt;
    control(d, startFailed, dtH, minute);
#ifdef SINCHAI_SERIAL_UPLINK
    if (simHelper && waitingFor > 0) pressReady();
#endif
  }
  if (last - lastReport >= CONTROL_PERIOD_MS) {
    lastReport = last;
    report(d);
  }
}
