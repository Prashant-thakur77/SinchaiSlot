// Board A of the bench. The controller itself is ../firmware/src/main.cpp, unchanged: the plan, the signatures, the codes, the drive
// and the receipts are the code that runs in the emulator tests of the real build. This file gives it the pins of the bench, a
// display, a set-up over the USB port, and a message with the bench's own readings for the app (topic sinchai/<pump>/bench).
//
// What is different from a real site, and why:
//   * no contactors: there is only the pump, and the relay on board B stays where it is
//   * the water meter counts millilitres, on board B
//   * the pump curve of a 3.7 kW pump says nothing about a toy pump, so it neither estimates water nor judges a dry well here.
//     Board B does that with the float switch and reports the drive's own fault for it (ULF, LFT 100)
#include <Arduino.h>
#include <ArduinoJson.h>
#include <ModbusMaster.h>
#include <Preferences.h>
#include <Wire.h>
#include <algorithm>
#include <memory>
#ifndef SINCHAI_SERIAL_UPLINK
#include <ESPmDNS.h>
#include <NetworkClientSecure.h>
#include <PubSubClient.h>
#include <U8g2lib.h>
#include <WiFi.h>
#endif

#include "config.h"
// GPIO 13, 14, 18, 19, 23, 25 and 26 belong to the keypad and 21 and 22 to the display. What the firmware would do with contactors,
// charger, horn and buttons goes to pins with nothing on them.
#undef PIN_COIL_K1
#undef PIN_COIL_K2
#undef PIN_COIL_K3
#undef PIN_AUX_K1
#undef PIN_AUX_K2
#undef PIN_AUX_K3
#undef PIN_CHARGER_EN
#undef PIN_READY
#undef PIN_HORN
#undef PIN_FLOW
#undef PIN_SDA
#undef PIN_SCL
#define PIN_COIL_K1 27
#define PIN_COIL_K2 32
#define PIN_COIL_K3 33
#define PIN_AUX_K1 34
#define PIN_AUX_K2 35
#define PIN_AUX_K3 36
#define PIN_CHARGER_EN 5
#define PIN_READY 15  // has a pull-up of its own, so nobody presses it
#define PIN_HORN 2    // the blue lamp on the board
#define PIN_FLOW 39
#define PIN_SDA 21
#define PIN_SCL 22

#include "drive.h"
#define powerAtSpeed(n) 0.0f
#define flowEstimate(hz, kw) 0.0f
#define setup firmwareSetup
#include "../../firmware/src/main.cpp"
#undef setup

static const uint16_t BENCH_REGS = 60020, N_BENCH_REGS = 6;  // of board B: mA, mV, flags, sun %, ml/min, PWM %
static uint16_t benchReg[N_BENCH_REGS] = {};
static bool benchOk = false;
static String typedKeys;      // what stands on the display while somebody types
static uint32_t typedMs = 0;

// ---------------------------------------------------------------- what is going on, for the display and the app
struct Now {
  const char *phase = "idle";  // idle, locked, waiting, running, stopped, silent, no_clock
  String booking, start, end;
  long left = 0;               // seconds to the start (locked, waiting) or to the end (running)
  float litres = 0;            // of this booking
};
static String lastRun;         // the booking whose water ran last, and its litres: the app may have missed the end of the run
static float lastLitres = 0;
static long secondsUntil(const char *minute, const struct tm &now) {  // both on the same day, or the next
  const int m = atoi(minute + 11) * 60 + atoi(minute + 14);
  long s = m * 60L - (now.tm_hour * 3600L + now.tm_min * 60L + now.tm_sec);
  return s < -43200 ? s + 86400 : s;
}
static Now lookNow() {
  Now n;
  struct tm t;
  char at[17];
  const bool clock = clockNow(t);
  if (clock) strftime(at, sizeof(at), "%Y-%m-%dT%H:%M", &t);
  for (JsonObject s : plan["slots"].as<JsonArray>()) {
    if (!clock || strcmp(s["kind"] | "", "water") || strcmp(at, s["end"] | "") >= 0) continue;
    n.booking = s["booking_id"] | "";
    n.start = s["start"] | "";
    n.end = s["end"] | "";
    const bool open = strcmp(at, s["start"] | "") >= 0;
    n.phase = !(s["paid"] | false) ? "locked" : "waiting";
    n.left = open ? 0 : secondsUntil(n.start.c_str(), t);
    n.litres = (totals[n.booking]["m3"] | 0.0f) * 1000;
    break;
  }
  if (active.motor == 0) {
    n.phase = "running";
    n.booking = active.booking;
    n.left = clock ? max(0L, secondsUntil(active.end.c_str(), t)) : 0;
    n.litres = (totals[active.id]["m3"] | 0.0f) * 1000;
    if (lastRun != active.id) { lastRun = active.id; lastLitres = 0; }
  }
  if (lastRun.length()) lastLitres = max(lastLitres, (totals[lastRun]["m3"] | 0.0f) * 1000);
  if (tripped.length() || held) n.phase = "stopped";
  else if (silent || !heardAt) n.phase = "silent";
  else if (!clock) n.phase = "no_clock";
  return n;
}

static void readBench() {
  // Never while the firmware keeps silent on the cable: board B's time-out has to run out then.
  benchOk = !silent && commissioned && heardAt && millis() - heardAt < 2000 && modbus.readHoldingRegisters(BENCH_REGS, N_BENCH_REGS) == modbus.ku8MBSuccess;
  for (int i = 0; i < N_BENCH_REGS && benchOk; i++) benchReg[i] = modbus.getResponseBuffer(i);
}

static void tellApp(const Now &n) {
  if (!uplinkReady()) return;
  JsonDocument d;
  d["pump_id"] = SINCHAI_PUMP_ID;
  d["board"] = "esp32";
  d["phase"] = n.phase;
  d["clock"] = localNow() > 0;
  d["plan_version"] = plan["version"];
  if (n.booking.length()) { d["booking_id"] = n.booking; d["litres"] = rounded(n.litres, 3); }
  if (lastRun.length()) { d["last"]["booking_id"] = lastRun; d["last"]["litres"] = rounded(lastLitres, 3); }
  d["stop_n"] = stopN;
  d["held"] = held;
  if (tripped.length()) d["tripped"] = tripped;
  if (benchOk) {
    const uint16_t f = benchReg[2];
    d["float_water"] = (f & 1) != 0;
    d["float_fitted"] = (f & 8) != 0;
    d["flow_fitted"] = (f & 4) != 0;
    if (f & 2) { d["ma"] = benchReg[0]; d["mv"] = benchReg[1]; }
    if (f & 16) d["sun_pct"] = benchReg[3];
    d["ml_min"] = benchReg[4];
    d["pwm_pct"] = benchReg[5];
  }
#ifndef SINCHAI_SERIAL_UPLINK
  d["rssi"] = WiFi.RSSI();
#endif
  String s;
  serializeJson(d, s);
  uplinkPublish(TOPIC + "bench", s);
}

// ---------------------------------------------------------------- keypad and display
static void benchKey(char k) {
  if (millis() - typedMs > KEY_WAIT_MS || k == '*') typedKeys = "";
  typedMs = millis();
  if (k == '#') typedKeys = ""; else if (k != '*' && typedKeys.length() < 10) typedKeys += k;
}

#ifndef SINCHAI_SERIAL_UPLINK
static U8G2_SSD1306_128X64_NONAME_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE, PIN_SCL, PIN_SDA);
static bool oledFitted = false;

static void centred(int y, const String &s) { oled.drawStr((128 - oled.getStrWidth(s.c_str())) / 2, y, s.c_str()); }
static String clockText(long s) { char b[12]; snprintf(b, sizeof(b), s >= 3600 ? "%ld:%02ld:%02ld" : "%ld:%02ld", s >= 3600 ? s / 3600 : s / 60, s >= 3600 ? s / 60 % 60 : s % 60, s % 60); return b; }

static void draw(const Now &n) {
  String big, small;
  if (typedKeys.length() && millis() - typedMs < KEY_WAIT_MS) { big = typedKeys; small = "# = OK   * = clear"; }
  else if (!strcmp(n.phase, "running")) { big = clockText(n.left); small = String("PUMP ON   ") + String(n.litres, 2) + " L"; }
  else if (!strcmp(n.phase, "locked")) { big = "LOCKED"; small = String("code + #   ") + n.start.substring(11, 16); }
  else if (!strcmp(n.phase, "waiting")) { big = clockText(n.left); small = String("READY, starts ") + n.start.substring(11, 16); }
  else if (!strcmp(n.phase, "stopped")) { big = "STOPPED"; small = benchOk && !(benchReg[2] & 1) ? "well is empty" : "0 # = start again"; }
  else if (!strcmp(n.phase, "silent")) { big = "NO DRIVE"; small = "check A-B cable"; }
  else if (!strcmp(n.phase, "no_clock")) { big = "WAIT"; small = "no time from the app"; }
  else { big = "PUMP OFF"; small = "no booking"; }
  oled.clearBuffer();
  oled.setFont(u8g2_font_6x12_tf);
  oled.drawStr(0, 10, "SinchaiSlot");
  const String net = WiFi.status() != WL_CONNECTED ? "no Wi-Fi" : !uplinkReady() ? "no app" : "online";
  oled.drawStr(128 - oled.getStrWidth(net.c_str()), 10, net.c_str());
  oled.drawHLine(0, 14, 128);
  oled.setFont(big.length() > 8 ? u8g2_font_helvB14_tf : u8g2_font_helvB18_tf);
  centred(42, big);
  oled.setFont(u8g2_font_6x12_tf);
  centred(61, small);
  oled.sendBuffer();
}

// ---------------------------------------------------------------- Wi-Fi and the app's address
// The laptop gets another address in every network. So the set-up keeps its name too (Macs answer to <name>.local), and when the
// broker cannot be reached the board asks for the name. In a task of its own: the answer can take seconds.
static String brokerName;
static std::atomic<int> asking{0};  // 0 idle, 1 asking, 2 found
static IPAddress found;
static void nameTask(void *) {
  found = MDNS.queryHost(brokerName, 3000);
  asking = found == IPAddress() ? 0 : 2;
  vTaskDelete(nullptr);
}
static void keepBroker() {
  static uint32_t askedMs = 0, goodMs = 0;
  static bool mdns = false;
  if (uplinkReady()) goodMs = millis();
  if (asking == 2 && dial == DIAL_IDLE) {
    asking = 0;
    const String now = found.toString();
    if (now != broker) {
      Serial.printf("the app is at %s now\n", now.c_str());
      broker = now;
      nvs.putString("broker", broker);
      mqtt.setServer(broker.c_str(), brokerPort);
    }
  }
  if (!brokerName.length() || !online() || uplinkReady() || asking || millis() - goodMs < 15000 || millis() - askedMs < 15000) return;
  askedMs = millis();
  if (!mdns) mdns = MDNS.begin("sinchai-bench");
  asking = 1;
  if (!mdns || xTaskCreatePinnedToCore(nameTask, "name", 4096, nullptr, 1, nullptr, 0) != pdPASS) asking = 0;
}

// ---------------------------------------------------------------- set-up over USB: one line of JSON, sent by `make bench-setup`
static void onSerialLine(const String &line) {
  if (line == "status") {
    const Now n = lookNow();
    Serial.printf("wifi %s, app %s at %s, drive %s, %s\n", online() ? WiFi.localIP().toString().c_str() : "not connected",
                  uplinkReady() ? "connected" : "not connected", broker.c_str(), heardAt && !silent ? "answers" : "silent", n.phase);
    return;
  }
  JsonDocument d;
  if (deserializeJson(d, line) || strcmp(d["type"] | "", "setup")) return (void)Serial.println("not understood: `status`, or the line of make bench-setup");
  for (const char *key : {"ssid", "wpa", "broker", "mquser", "mqpass", "secret", "brokername"})
    if (d[key].is<const char *>()) nvs.putString(key, d[key].as<const char *>());
  Serial.println("setup saved");
  Serial.flush();
  delay(200);
  ESP.restart();
}
static void serveSerial() {
  static String line;
  while (Serial.available()) {
    const char c = Serial.read();
    if (c != '\n' && c != '\r') { if (line.length() < 1024) line += c; continue; }
    if (line.length()) onSerialLine(line);
    line = "";
  }
}
#endif

static void benchPass() {
  static uint32_t lookMs = 0;
#ifndef SINCHAI_SERIAL_UPLINK
  serveSerial();
  keepBroker();
#endif
  if (millis() - lookMs < 500 || startPhase != Start::none) return;
  lookMs = millis();
  readBench();
  const Now n = lookNow();
  tellApp(n);
#ifndef SINCHAI_SERIAL_UPLINK
  if (oledFitted) draw(n);
#endif
}

void setup() {
  // What is always so on the bench, before the firmware reads its settings.
  Preferences p;
  if (!p.begin("sinchai", false, "edge")) {
    nvs_flash_erase_partition("edge");
    p.begin("sinchai", false, "edge");
  }
  if (p.getBool("contactors", true)) p.putBool("contactors", false);
  if (p.getFloat("litres", 100) != 0.001f) p.putFloat("litres", 0.001f);
  p.end();
  firmwareSetup();
#ifndef SINCHAI_SERIAL_UPLINK
  keypadBegin();
  brokerName = nvs.getString("brokername", "");
  if (nvs.getString("ssid", "").length() == 0) Serial.println("not set up yet: run `make bench-setup` on the laptop");
  Wire.beginTransmission(0x3C);
  oledFitted = Wire.endTransmission() == 0;
  if (oledFitted) { oled.setBusClock(400000); oled.begin(); } else Serial.println("no display found on GPIO 21/22");
#endif
}
