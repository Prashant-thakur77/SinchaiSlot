// SinchaiSlot Edge firmware: same protocol and rules as services/edge/sinchai_edge (docs/edge-protocol.md).
// Holds the plan in flash, runs each slot on the Altivar drive over Modbus RTU, switches the drive between the pump,
// the flour mill and the chaff cutter, verifies unlock codes offline, meters water and energy from drive telemetry,
// enforces the budget and the dry-run cut-off, and keeps receipts in flash until the uplink takes them.
//
// Uplink: MQTT over Wi-Fi on a real board. The `emulated` build (platformio.ini) carries the same messages as
// text lines on UART0, because the emulator has no radio; every rule below is the same code in both builds.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <esp_task_wdt.h>
#include <mbedtls/md.h>
#include <memory>
#include <nvs_flash.h>
#include <time.h>
#ifndef SINCHAI_SERIAL_UPLINK
#include <PubSubClient.h>
#include <WiFi.h>
#include <atomic>
#endif

#include "changeover.h"
#include "config.h"
#include "contactors.h"
#include "drive.h"
#include "pump_curve.h"

static const char *const KIND[3] = {"water", "mill", "chaff"};  // the slot kind that each motor of MOTOR serves

// A job is a booking id, or a machine and day such as "mill:2024-03-02". Its totals go on through plan changes,
// slots and power cuts.
struct Job {
  int motor = -1;  // -1 = no job
  String id, booking, end;
};

static Preferences nvs;
static JsonDocument plan;    // current plan (docs/edge-protocol.md)
static JsonDocument totals;  // job id -> {m3, kwh, start}; survives a power cut
static String secret;
static bool contactorsFitted = true;  // false = the pump is wired straight to the drive and there is no other motor
static long lastCounter = -1;
static float budgetUsed = 0;
static Changeover output;
static Job active;           // what the drive is running now
static bool held = false;    // somebody sent "stop": nothing runs until reset_fault, not even after a power cut
static String startedJob;    // the job the last run command was for, until it runs
static float underloadS = 0, lowS = 0;
static String millOffUntil;  // the end of the slot in which the sun was too weak for the mill
static String tripped = "";  // "", "dry_run", "drive_fault" or "changeover": nothing runs until reset_fault
static bool chargerOn = false;
static uint32_t lastCheckpoint = 0;

// ---------------------------------------------------------------- outbox
// Receipts and alarms (events) are written to flash until they are sent. Telemetry is a small ring in RAM: when
// the link is down for long, old telemetry is dropped, never an event.
static const int EVENT_MAX = 64, TEL_MAX = 60;
static int evHead = 0, evCount = 0;
static String telemetry[TEL_MAX];
static int telHead = 0, telCount = 0;

static String evKey(int i) { return String("ev") + String(i % EVENT_MAX); }
static void saveEventIndex() { nvs.putUInt("evQueue", evHead << 8 | evCount); }  // one write: a power cut cannot split it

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
    while (!nvs.putString(evKey(evHead + evCount).c_str(), s)) {  // flash full: the oldest event makes room
      if (!evCount) return;
      nvs.remove(evKey(evHead).c_str());
      evHead = (evHead + 1) % EVENT_MAX;
      evCount--;
    }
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
static WiFiClient net;
static PubSubClient mqtt(net);
static String broker;
static uint32_t lastDial = 0;
static bool uplinkReady() { return dial != DIALLING && mqtt.connected(); }
static bool uplinkPublish(const String &topic, const String &msg) { return mqtt.publish(topic.c_str(), msg.c_str()); }
static void dialTask(void *) {
  net.connect(broker.c_str(), 1883);
  dial = DIAL_DONE;
  vTaskDelete(nullptr);
}
static void uplinkBegin() {
  WiFi.begin(nvs.getString("ssid", "").c_str(), nvs.getString("wpa", "").c_str());
  broker = nvs.getString("broker", "");
  mqtt.setServer(broker.c_str(), 1883);
  mqtt.setBufferSize(MQTT_BUFFER);  // the library's default of 256 bytes would drop a day plan
  mqtt.setSocketTimeout(2);
  mqtt.setCallback(onMessage);
  configTime(19800, 0, "pool.ntp.org");  // IST
}
static void uplinkLoop() {
  if (dial == DIALLING) return;
  if (dial == DIAL_DONE) {
    dial = DIAL_IDLE;
    String id = String("edge-") + SINCHAI_PUMP_ID;
    if (net.connected() && mqtt.connect(id.c_str())) {
      mqtt.subscribe((String("sinchai/") + SINCHAI_PUMP_ID + "/plan").c_str(), 1);
      mqtt.subscribe((String("sinchai/") + SINCHAI_PUMP_ID + "/cmd").c_str(), 1);
    }
  } else if (WiFi.status() == WL_CONNECTED && !mqtt.connected() && (!lastDial || millis() - lastDial > 10000)) {
    lastDial = millis();
    dial = DIALLING;
    if (xTaskCreatePinnedToCore(dialTask, "dial", 6144, nullptr, 1, nullptr, 0) != pdPASS) dial = DIAL_IDLE;
    return;
  }
  mqtt.loop();
}
#endif

// One message for each pass of the loop: a long queue after a dead link must not keep the drive waiting, because it
// stops the motor after 5 s without a request.
static void flush() {
  const String base = String("sinchai/") + SINCHAI_PUMP_ID + "/";
  if (!uplinkReady()) return;
  if (evCount > 0) {
    const String ev = nvs.getString(evKey(evHead).c_str(), "");  // empty: sent just before a power cut
    if (ev.length() && !uplinkPublish(base + "event", ev)) return;
    nvs.remove(evKey(evHead).c_str());
    evHead = (evHead + 1) % EVENT_MAX;
    evCount--;
    saveEventIndex();
  } else if (telCount > 0) {
    if (!uplinkPublish(base + "telemetry", telemetry[telHead])) return;
    telHead = (telHead + 1) % TEL_MAX;
    telCount--;
  }
}

static void setBooking(JsonDocument &ev, const String &booking) {
  if (booking.length()) ev["booking_id"] = booking; else ev["booking_id"] = nullptr;
}
static void event(const char *type) {
  JsonDocument ev;
  ev["type"] = type;
  enqueue("event", ev);
}
static void event(const char *type, const String &booking) {
  JsonDocument ev;
  ev["type"] = type;
  setBooking(ev, booking);
  enqueue("event", ev);
}

// ---------------------------------------------------------------- clock
// The board has no battery clock. Time comes from NTP or from the operator's phone ({"type":"time"}); with
// neither, nothing starts. SINCHAI_TIME_SCALE is 1 on a real board; the emulated bench runs faster.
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
static void savePlan() { putDoc("plan", plan); nvs.putLong("counter", lastCounter); }
static void saveMeter() { putDoc("delivered", totals); nvs.putFloat("budgetUsed", budgetUsed); lastCheckpoint = millis(); }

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
static bool isText(JsonVariantConst v, size_t most) {
  const char *s = v.as<const char *>();
  return s && *s && strlen(s) <= most;
}
static bool isNumberOrMissing(JsonVariantConst v) { return v.isNull() || v.is<float>(); }
static bool isMinute(JsonVariantConst v) {  // 2024-12-10T10:00
  const char *s = v.as<const char *>(), *shape = "0000-00-00T00:00";
  if (!s || strlen(s) < 16 || strlen(s) > 32) return false;
  for (int i = 0; i < 16; i++)
    if (shape[i] == '0' ? !isdigit((unsigned char)s[i]) : s[i] != shape[i]) return false;
  return true;
}
static const char *planProblem(JsonVariantConst p) {
  if (!p.is<JsonObjectConst>()) return "not an object";
  if (strcmp(p["pump_id"] | "", SINCHAI_PUMP_ID) != 0) return "pump_id";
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
  enqueue("event", ev);
}

static void onPlan(JsonDocument &doc) {
  if (const char *why = planProblem(doc)) return badMessage(why);
  if (!plan.isNull() && doc["version"].as<int>() <= plan["version"].as<int>()) return;
  for (JsonObject s : doc["slots"].as<JsonArray>()) {  // keep payments already granted on this device
    if (s["booking_id"].isNull()) continue;
    for (JsonObject o : plan["slots"].as<JsonArray>())
      if (o["booking_id"] == s["booking_id"] && (o["paid"] | false)) s["paid"] = true;
  }
  plan = doc;
  budgetUsed = 0;
  forgetOldJobs();
  savePlan();
  saveMeter();
  JsonDocument ev;
  ev["type"] = "plan_accepted"; ev["version"] = plan["version"];
  enqueue("event", ev);
}

static void onUnlock(const String &booking, const String &code) {
  for (JsonObject s : plan["slots"].as<JsonArray>()) {
    if (booking != (s["booking_id"] | "")) continue;
    for (long c = lastCounter + 1; c < lastCounter + 50; c++) {
      if (unlockCode(booking, s["m3"] | 0.0f, c) != code) continue;
      for (JsonObject o : plan["slots"].as<JsonArray>())
        if (booking == (o["booking_id"] | "")) o["paid"] = true;
      lastCounter = c;
      savePlan();
      return event("unlocked", booking);
    }
  }
  event("unlock_rejected", booking);
}

// Whoever sent "stop" may have a hand in the machine, so the hold is kept in flash and only a person ends it.
static void hold(bool on) {
  if (held == on) return;
  held = on;
  nvs.putBool("held", held);
  if (held) event("stopped");
}

// Someone has looked at the machine and fixed the cause: clear the fault or the stop and let the plan go on.
static void acknowledge() {
  if (tripped.length() || held || active.motor < 0) { writeCmd(0); writeCmd(CMD_FAULT_RESET); }  // never under a running motor
  if (tripped.length()) {
    JsonDocument ev;
    ev["type"] = "acknowledged"; ev["fault"] = tripped;
    enqueue("event", ev);
  } else if (held) {
    JsonDocument ev;
    ev["type"] = "acknowledged"; ev["fault"] = "stopped";
    enqueue("event", ev);
  }
  tripped = "";
  hold(false);
  underloadS = lowS = 0;
}

static void onCommand(JsonDocument &doc) {
  const String type = doc["type"] | "";
  if (type == "unlock") {
    if (!isText(doc["booking_id"], 40) || !isText(doc["code"], 16)) return badMessage("unlock");
    onUnlock(doc["booking_id"].as<String>(), doc["code"].as<String>());
  } else if (type == "stop") {
    driveStop();
    hold(true);
  } else if (type == "reset_fault") {
    acknowledge();
  } else if (type == "time") {
    const long long t = doc["local_epoch"] | 0LL;
    if (t < 1700000000LL || t > 2100000000LL) return badMessage("time");
    clockBase = (time_t)t;
    clockBaseMs = millis();
    event("clock_set");
#ifdef SINCHAI_SERIAL_UPLINK
  } else if (type == "link") {
    linkUp = doc["up"] | true;
  } else if (type == "provision") {  // on a real board this is written once at install time
    secret = doc["secret"] | "";
    nvs.putString("secret", secret);
    contactorsFitted = doc["contactors"] | true;
    nvs.putBool("contactors", contactorsFitted);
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
    } else if ((totals[want.id]["m3"] | 0.0f) < (slot["m3"] | 0.0f)) {
      want.motor = 0;
    }
    return want;
  }
  if (!contactorsFitted) return want;
  const int motor = kind == "water" || kind == "mill" ? 1 : kind == "chaff" ? 2 : -1;  // unpaid water: do not waste the sun
  if (motor < 0) return want;
  want.id = String(MOTOR[motor]) + ":" + String(slot["start"] | "").substring(0, 10);
  if ((plan["load_kwh"][MOTOR[motor]] | 0.0f) - (totals[want.id]["kwh"] | 0.0f) <= LOAD_LEFT_KWH) return want;
  if (motor == 1 && strcmp(now, millOffUntil.c_str()) < 0) return want;
  want.motor = motor;
  return want;
}

// ---------------------------------------------------------------- control loop
static double rounded(float x, int digits) { const double f = pow(10, digits); return round(x * f) / f; }

static void openJob(const Job &want, const char *now) {
  active = want;
  startedJob = "";
  underloadS = lowS = 0;
  if (totals[active.id]["start"].isNull()) totals[active.id]["start"] = now;  // kept through a power cut until the receipt
  saveMeter();
  JsonDocument ev;
  ev["type"] = "slot_started"; ev["load"] = KIND[active.motor];
  setBooking(ev, active.booking);
  enqueue("event", ev);
}

// m3 and kwh are the job's totals so far, so a lost or repeated message never loses or doubles anything.
static void closeJob() {
  driveStop();
  JsonDocument ev;
  if (active.motor == 0) {
    ev["type"] = "slot_completed"; ev["booking_id"] = active.id;
    ev["m3"] = rounded(totals[active.id]["m3"] | 0.0f, 3);
    ev["method"] = "drive-estimate";
  } else {
    ev["type"] = "load_completed"; ev["load"] = MOTOR[active.motor]; ev["day"] = active.id.substring(active.id.indexOf(':') + 1);
  }
  ev["start"] = totals[active.id]["start"];
  ev["kwh"] = rounded(totals[active.id]["kwh"] | 0.0f, 4);
  totals[active.id].remove("start");
  saveMeter();
  enqueue("event", ev);
  active = Job();
}

// Add what just happened to the running job's totals, and watch for a dry well or a starved mill.
static void measure(const Drive &d, float dtH) {
  if (active.motor < 0 || !d.running) return;
  totals[active.id]["kwh"] = (totals[active.id]["kwh"] | 0.0f) + d.kw * dtH;
  if (active.motor == 1) {
    lowS = d.kw < MILL_MIN_KW && !output.switching() ? lowS + dtH * 3600 : 0;
    if (lowS >= MILL_LOW_S) {
      lowS = 0;
      millOffUntil = active.end;
      JsonDocument ev;
      ev["type"] = "mill_low_sun"; ev["power_kw"] = rounded(d.kw, 3);
      enqueue("event", ev);
    }
  } else if (active.motor == 0) {
    const float m3 = flowAtSpeed(d.hz / 50.0f) * dtH, expected = powerAtSpeed(d.hz / 50.0f);
    totals[active.id]["m3"] = (totals[active.id]["m3"] | 0.0f) + m3;
    budgetUsed += m3;
    underloadS = expected > 0.3f && d.kw < 0.6f * expected ? underloadS + dtH * 3600 : 0;
    if (underloadS >= DRY_RUN_PERSIST_S && !tripped.length()) {
      tripped = "dry_run";
      event("dry_run_cutoff", active.id);
    }
  }
  if (millis() - lastCheckpoint > CHECKPOINT_MS) saveMeter();  // a power cut loses at most this much metering
}

static void changeoverFailed() {
  tripped = "changeover";
  JsonDocument ev;
  ev["type"] = "changeover_failed"; ev["why"] = output.failed;
  enqueue("event", ev);
}

static void continueChangeover(const Job &want, Drive &d, const char *now) {
  // The contactor is closed and the motor turns: from here on the energy is this job's.
  if (output.state == Step::start && d.running && active.motor < 0 && want.motor == output.target) openJob(want, now);
  const int from = output.current;
  output.step(d, want.motor);
  if (output.failed.length()) return changeoverFailed();
  if (output.state == Step::start) startedJob = want.id;
  if (output.switching()) return;
  JsonDocument ev;
  ev["type"] = "changeover"; ev["to"] = MOTOR[output.current]; ev["seconds"] = rounded(output.seconds, 2);
  if (from < 0) ev["from"] = nullptr; else ev["from"] = MOTOR[from];
  enqueue("event", ev);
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
  startedJob = want.id;
  driveStart();
}

// The drive should be running this job; if it is not, start it again.
static void keepRunning(const Drive &d) {
  if (d.running || startPhase != Start::none || secondsSince(startMs) < RETRY_START_S) return;
  JsonDocument ev;
  ev["type"] = "restart"; ev["state"] = stateName(d.eta);
  setBooking(ev, active.booking);
  enqueue("event", ev);
  driveStart();
}

// The charger and the drive both search for the panels' best working point, so the charger may only run when the drive
// does not search: at full speed, or stopped with nothing to run. The charger has no meter, so its energy is not known
// here: `load_kwh.battery` above zero allows it, and it stops by itself when the packs are full.
static void setCharger(bool on) {
  chargerOn = on;
  digitalWrite(PIN_CHARGER_EN, on ? HIGH : LOW);
}
static void charge(const Drive &d, const Job &want) {
  const bool fullSpeed = d.running && d.hz >= 49.5f;
  const bool nothingToRun = want.motor < 0 && !output.switching() && startPhase == Start::none && !d.running && d.hz == 0.0f;
  setCharger((fullSpeed || nothingToRun) && (plan["load_kwh"]["battery"] | 0.0f) > 0.005f);
}

static void control(const Drive &reading, bool startFailed, float dtH, const char *now) {
  Drive d = reading;
  measure(d, dtH);
  if (d.lft != 0 && !tripped.length()) {
    tripped = "drive_fault";
    JsonDocument ev;
    ev["type"] = "drive_fault"; ev["lft"] = d.lft;
    enqueue("event", ev);
  }

  Job want;
  if (!tripped.length() && !held && d.lft == 0) want = wantedNow(now);
  if (startFailed && want.motor >= 0 && active.motor < 0) {
    JsonDocument ev;
    ev["type"] = "start_failed"; ev["why"] = String("drive stays in ") + stateName(d.eta);
    setBooking(ev, want.booking);
    enqueue("event", ev);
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
  charge(d, want);
}

static void report(const Drive &d, const char *now) {
  JsonDocument tel;
  tel["ts"] = now; tel["drive_ok"] = d.ok; tel["eta"] = d.eta; tel["freq_hz"] = d.hz; tel["power_kw"] = rounded(d.kw, 3);
  tel["lft"] = d.lft; tel["charger_on"] = chargerOn; tel["held"] = held;
  if (d.ok) tel["state"] = stateName(d.eta); else tel["state"] = nullptr;
  if (active.booking.length()) tel["active_booking"] = active.booking; else tel["active_booking"] = nullptr;
  if (active.motor >= 0) tel["load"] = KIND[active.motor]; else tel["load"] = nullptr;
  if (contactorsFitted) {
    tel["contactors"]["K1"] = contactClosed(0); tel["contactors"]["K2"] = contactClosed(1); tel["contactors"]["K3"] = contactClosed(2);
  }
  tel["budget_left_m3"] = rounded((plan["budget_remaining_m3"] | 0.0f) - budgetUsed, 2);
  enqueue("telemetry", tel);
}

void setup() {
  contactorsBegin();  // first of all: every coil off
  pinMode(PIN_CHARGER_EN, OUTPUT);
  setCharger(false);
  Serial.setRxBufferSize(8192);
  Serial.begin(115200);
  Serial.println("SinchaiSlot Edge starts");  // the bench tells by this line whether a restart was ours
  driveBegin();
  if (!nvs.begin("sinchai", false, "edge")) {  // unreadable after a flash fault: start empty, like the framework does
    nvs_flash_erase_partition("edge");
    nvs.begin("sinchai", false, "edge");
  }
  secret = nvs.getString("secret", "");
  contactorsFitted = nvs.getBool("contactors", true);
  held = nvs.getBool("held", false);
  lastCounter = nvs.getLong("counter", -1);
  budgetUsed = nvs.getFloat("budgetUsed", 0);
  evHead = (nvs.getUInt("evQueue", 0) >> 8) % EVENT_MAX;
  evCount = min<int>(nvs.getUInt("evQueue", 0) & 0xFF, EVENT_MAX);
  getDoc("plan", plan);
  getDoc("delivered", totals);
  uplinkBegin();
  const esp_task_wdt_config_t dog = {.timeout_ms = WATCHDOG_S * 1000, .idle_core_mask = 1, .trigger_panic = true};
  if (esp_task_wdt_reconfigure(&dog) != ESP_OK) esp_task_wdt_init(&dog);  // the framework may have started it already
  enableLoopWDT();  // fed by the framework before every loop()
  JsonDocument ev; ev["type"] = "boot"; ev["plan_version"] = plan["version"]; enqueue("event", ev);
}

void loop() {
  static uint32_t last = 0, lastRead = 0, lastAnswer = 0, lastReport = 0;
  static bool commissioned = false;
  uplinkLoop();
  flush();
  const bool busy = output.switching() || startPhase != Start::none;
  if (last && millis() - last < (busy ? BUSY_PERIOD_MS : CONTROL_PERIOD_MS)) { delay(1); return; }
  last = millis();

  if (!commissioned) commissioned = commissionDrive();
  const bool startFailed = commissioned && startPhase != Start::none && driveStartPoll() < 0;
  Drive d;
  const uint32_t readAt = millis();
  if (commissioned) d = readDrive();

  struct tm tmv;
  char now[20], minute[17];
  if (!clockNow(tmv)) { setCharger(false); return; }  // no clock yet: nothing runs
  strftime(now, sizeof(now), "%Y-%m-%dT%H:%M:%S", &tmv);
  strftime(minute, sizeof(minute), "%Y-%m-%dT%H:%M", &tmv);

  if (d.ok) {
    // A reading that was lost on the cable is made up by the next: the drive stops by itself after 5 s of silence.
    const float dtH = lastRead ? (readAt - lastRead) * (float)SINCHAI_TIME_SCALE / 3600000.0f : 0.0f;
    lastRead = readAt;
    lastAnswer = millis();
    control(d, startFailed, dtH, minute);
  } else {
    setCharger(false);
    if (output.switching() && millis() - lastAnswer > DRIVE_SILENT_MS) {
      output.fail("the drive does not answer");
      changeoverFailed();
    }
  }
  if (last - lastReport >= CONTROL_PERIOD_MS) {
    lastReport = last;
    report(d, now);
  }
}
