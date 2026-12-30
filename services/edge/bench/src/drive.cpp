// Board B of the bench: stands in for the Altivar Solar ATV320. It answers Modbus RTU on the drive's register addresses
// (docs/schneider/register_map.yaml) with the state machine of services/devices/sinchai_devices/altivar_model.py, and turns the
// speed it is asked for into PWM for a small pump. It is not an Altivar.
//
// The pump stands: at start-up, without a run command, 5 s after the last request (the drive's own Modbus time-out), when the
// float says that the well is empty, and when it takes too much current. Type `help` on the USB serial port (115200 baud).
//
// GPIO 25 pump (MOSFET gate) · 27 flow sensor · 33 float switch · 34 sunlight knob · 35 solar panel (through its divider)
//      21/22 INA219 · 16/17/4 RS-485 receive/transmit/direction · 32 relay to the mill: left alone, so the relay stays on the pump
#include <Arduino.h>
#include <Preferences.h>
#include <Wire.h>

static const int PIN_PUMP = 25, PIN_FLOW = 27, PIN_FLOAT = 33, PIN_KNOB = 34, PIN_PANEL = 35, PIN_DE = 4, PIN_RX = 16, PIN_TX = 17, PIN_SDA = 21, PIN_SCL = 22;
static const uint8_t ADDRESS = 1;
static const uint32_t PWM_HZ = 20000;
static const uint16_t LFT_OLF = 17, LFT_ULF = 100;  // motor overload, process underload (docs/schneider/fault_codes.yaml)
static const uint32_t DRY_MS = 1000, OVER_MS = 500;  // so long before the pump is stopped: water sloshes, and a motor starts with a surge

// ---------------------------------------------------------------- settings, kept in flash
struct Setting { const char *key; float value, lowest, highest; const char *what; };
static Setting SET[] = {
    {"ppl", 5880, 0, 100000, "pulses of the flow sensor for 1 litre (measure it: `cal`); 0 = no flow sensor"},
    {"rated", 1500, 100, 30000, "power of the pump at full speed in mW; reported as 100 %"},
    {"maxma", 1500, 50, 3000, "stop above this current in mA; 0.5 s is allowed"},
    {"duty", 100, 20, 100, "PWM at 50 Hz in %; less for a pump that must not get the whole 5 V"},
    {"float", 1, 0, 2, "0 = no float switch, 1 = contact closed while there is water, 2 = open while there is water"},
    {"sun", 0, 0, 2, "what limits the speed: 0 = nothing (full sun), 1 = knob, 2 = solar panel"},
    {"panel", 6000, 1000, 10000, "voltage of the panel in full sun, in mV"},
};
enum { PPL, RATED, MAXMA, DUTY, FLOAT, SUN, PANEL, N_SET };
static Preferences store;
static float cfg(int i) { return SET[i].value; }

// ---------------------------------------------------------------- the drive
enum State : uint8_t { NO_VOLTAGE, READY, SWITCHED_ON, ENABLED, QUICK_STOP, FAULT };
static const uint16_t ETA_OF[] = {0x0050, 0x0031, 0x0033, 0x0037, 0x0017, 0x0018};  // NVE41308 p.49
static const char *const STATE_NAME[] = {"switch on disabled", "ready to switch on", "switched on", "running", "quick stop", "FAULT"};
static State state = NO_VOLTAGE;
static uint16_t lft = 0;
static float hz = 0, refHz = 50;
static uint32_t heardMs = 0;
static bool heard = false;   // a request came, and the time-out counts from it
static uint32_t requests = 0;
static float manualHz = 0;   // `run` on the serial port, without a controller
static uint32_t manualFrom = 0, manualMs = 0;

// The settings that the controller reads before it starts the pump (docs/schneider/commissioning.yaml) as on a drive that the
// electrician has set up, and the two that it writes. A test compares them with the yaml. Ramps of 2 s, the shortest it accepts.
static struct { uint16_t reg, value; } settings[] = {
    {6001, 1},   {6005, 100}, {7010, 1},  {8401, 1},  {8413, 164}, {8411, 96}, {7131, 129}, {7090, 0},    {7006, 1},
    {7122, 0},   {9607, 7},   {9020, 1},  {9001, 20}, {9002, 20},  {3105, 300}, {14411, 20}, {8501, 0},   {8502, 500},
};
static uint16_t *setting(uint16_t reg) {
  for (auto &s : settings) if (s.reg == reg) return &s.value;
  return nullptr;
}
static float rampHzPerS(uint16_t reg) { return 50.0f / max(*setting(reg) * 0.1f, 0.1f); }

// ---------------------------------------------------------------- sensors
struct Sensors {
  bool wet = false, ina = false;
  float mA = 0, mV = 0, sun = 100, mlMin = 0;
  uint32_t ml = 0;  // since the start of this board
};
static Sensors sense;
static float duty = 0;  // of the PWM, 0 to 1

#ifdef BENCH_EMULATED
// The emulator has no pump: water and current follow the speed, and `sim` on the serial port plays the rest.
static bool simWet = true, simStuck = false;
static float simMl = 0;
static uint32_t pulseCount() { return lroundf(simMl * cfg(PPL) / 1000); }
static void hardwareBegin() {}
static void setPump(float d) { duty = d; }
static void readSensors(float dt) {
  sense.wet = simWet;
  sense.ina = true;
  sense.mA = simStuck && duty > 0 ? 2500 : 300 * duty;
  sense.mV = 5000;
  if (duty > 0.4f && simWet) simMl += dt * 20 * (duty - 0.4f) / 0.6f;  // 1.2 litres a minute at full speed
}
#else
static volatile uint32_t pulses = 0;
static void IRAM_ATTR onPulse() { pulses = pulses + 1; }
static uint32_t pulseCount() { return pulses; }

static const uint8_t INA = 0x40;
static bool inaWrite(uint8_t reg, uint16_t v) {
  Wire.beginTransmission(INA);
  Wire.write(reg); Wire.write(v >> 8); Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}
static bool inaRead(uint8_t reg, int16_t &v) {
  Wire.beginTransmission(INA);
  Wire.write(reg);
  if (Wire.endTransmission() || Wire.requestFrom(INA, (uint8_t)2) != 2) return false;
  v = Wire.read() << 8;
  v |= Wire.read();
  return true;
}
static void hardwareBegin() {
  ledcAttach(PIN_PUMP, PWM_HZ, 10);
  ledcWrite(PIN_PUMP, 0);
  pinMode(PIN_FLOAT, INPUT_PULLUP);
  pinMode(PIN_FLOW, INPUT);  // the divider on the wire pulls it down
  attachInterrupt(digitalPinToInterrupt(PIN_FLOW), onPulse, RISING);
  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setTimeOut(20);
}
static void setPump(float d) {
  duty = d;
  ledcWrite(PIN_PUMP, lroundf(d * 1023));
}
static float smooth(float old, float now) { return old + (now - old) * 0.2f; }
static void readSensors(float) {
  static uint32_t lookMs = 0, inaMs = 0;
  if (millis() - lookMs < 70) return;  // the current sensor averages 128 readings, which takes 68 ms
  lookMs = millis();
  const bool closed = digitalRead(PIN_FLOAT) == LOW;
  sense.wet = cfg(FLOAT) == 0 || closed == (cfg(FLOAT) == 1);
  if (cfg(SUN) == 1) sense.sun = smooth(sense.sun, constrain(analogReadMilliVolts(PIN_KNOB) / 31.0f, 0.0f, 100.0f));
  else if (cfg(SUN) == 2) sense.sun = smooth(sense.sun, constrain(analogReadMilliVolts(PIN_PANEL) * 4 * 100.0f / cfg(PANEL), 0.0f, 100.0f));
  else sense.sun = 100;
  if (!sense.ina) {
    if (inaMs && millis() - inaMs < 5000) return;
    inaMs = millis();
    sense.ina = inaWrite(0, 0x3FFF);  // 32 V, 320 mV across the shunt, 128 readings averaged
    return;
  }
  int16_t shunt, bus;
  if (!inaRead(1, shunt) || !inaRead(2, bus)) { sense.ina = false; sense.mA = sense.mV = 0; return; }
  sense.mA = max(shunt * 0.1f, 0.0f);  // 10 uV a step, 0.1 ohm on the module
  sense.mV = (uint16_t)bus / 8 * 4;
}
#endif

static void countWater() {
  static uint32_t seen = 0, rateMs = 0, rateMl = 0;
  static float part = 0;
  const uint32_t n = pulseCount(), more = n - seen;
  seen = n;
  if (cfg(PPL) > 0) {
    part += more * 1000.0f / cfg(PPL);
    const uint32_t whole = part;
    sense.ml += whole;
    part -= whole;
  }
  const uint32_t t = millis() - rateMs;
  if (t < 2000) return;
  sense.mlMin = (sense.ml - rateMl) * 60000.0f / t;
  rateMs = millis();
  rateMl = sense.ml;
}

// ---------------------------------------------------------------- behaviour of the drive
static void trip(uint16_t code) {
  state = FAULT;
  lft = code;
  hz = manualHz = 0;
  setPump(0);  // at once, without a ramp
  Serial.printf("fault %u: %s\n", code, code == LFT_ULF ? "the well is empty" : "the pump takes too much current");
}

static void onCommand(uint16_t cmd) {  // NVE41308 p.46, p.51-52, as in altivar_model.py
  if (state == FAULT) {
    if (!(cmd & 0x80)) return;
    if (lft == LFT_ULF && !sense.wet) return;  // the cause has to be gone
    state = NO_VOLTAGE;
    lft = 0;
    return;
  }
  const bool b0 = cmd & 1, b1 = cmd & 2, b2 = cmd & 4, b3 = cmd & 8;
  if (!b1) state = NO_VOLTAGE;
  else if (!b2) state = state == ENABLED ? QUICK_STOP : NO_VOLTAGE;
  else if (!b0) state = READY;
  else if (state == READY || state == SWITCHED_ON || state == ENABLED) state = b3 ? ENABLED : SWITCHED_ON;
}

static void step(float dt) {
  readSensors(dt);
  countWater();
  // The drive's own Modbus time-out, set by the controller: a ramp stop without a fault (SLL = 2), or fault SLF1 as from the factory.
  if (heard && millis() - heardMs > *setting(6005) * 100UL) {
    heard = false;
    if (state == ENABLED) { state = SWITCHED_ON; Serial.println("no controller on the cable: stop"); }
  }
  if (manualHz > 0 && millis() - manualFrom >= manualMs) { manualHz = 0; Serial.printf("test over, %u ml so far\n", (unsigned)sense.ml); }

  float target = state == ENABLED ? max(refHz, *setting(3105) / 10.0f) : manualHz;
  target = min(target, sense.sun < 20 ? 0.0f : sense.sun / 2);  // full sun = 50 Hz
  if (state == QUICK_STOP || state == FAULT) target = 0;
  hz = hz < target ? min(target, hz + rampHzPerS(9001) * dt) : max(target, hz - rampHzPerS(9002) * dt);
  setPump(hz / 50 * cfg(DUTY) / 100);

  static uint32_t dryMs = 0, overMs = 0;
  const bool turning = hz > 0;
  if (sense.wet) dryMs = millis();  // also while it stands: a pump in an empty well is not even started
  if (!turning || sense.mA <= cfg(MAXMA)) overMs = millis();
  if (turning && millis() - dryMs > DRY_MS) trip(LFT_ULF);
  else if (millis() - overMs > OVER_MS) trip(LFT_OLF);
}

static uint16_t hmis() {  // what the display would show: HMIS in altivar_map.py
  if (state == FAULT) return 23;
  if (state != ENABLED) return state == READY || state == SWITCHED_ON ? 2 : 3;
  return hz < refHz - 0.5f && sense.sun >= 100 ? 5 : 4;  // accelerating, running
}

// ---------------------------------------------------------------- Modbus RTU
static bool readRegister(uint16_t a, uint16_t &v) {
  const float watts = sense.mA * sense.mV / 1e6f;
  switch (a) {
    case 3201: v = ETA_OF[state] | 0x0200 | (state == ENABLED && fabsf(hz - refHz) < 0.05f ? 0x0400 : 0); return true;
    case 3202: v = lroundf(hz * 10); return true;
    case 3204: v = lroundf(sense.mA / 100); return true;                     // 0.1 A
    case 3208: v = lroundf(sense.mV / 1000 * duty); return true;             // V at the motor
    case 3209: v = 30; return true;                                         // there is no thermal model here
    case 3211: v = lroundf(watts * 1e5f / cfg(RATED)); return true;          // % of the pump's rated power
    case 3230: v = 0; return true;
    case 3234: v = 0x29; return true;
    case 3240: v = hmis(); return true;
    case 7121: v = lft; return true;
    case 8020: v = 1; return true;                                          // the settings of motor 0, the pump
    // Not registers of an Altivar: the bench's own, in the block the simulator uses for its extras (60000+).
    case 60003: v = sense.ml & 0xFFFF; return true;                         // the water meter: one count is 1 ml
    case 60020: v = lroundf(sense.mA); return true;
    case 60021: v = lroundf(sense.mV); return true;
    case 60022: v = (sense.wet ? 1 : 0) | (sense.ina ? 2 : 0) | (cfg(PPL) > 0 ? 4 : 0) | (cfg(FLOAT) > 0 ? 8 : 0) | (cfg(SUN) > 0 ? 16 : 0); return true;
    case 60023: v = lroundf(sense.sun); return true;
    case 60024: v = lroundf(sense.mlMin); return true;
    case 60025: v = lroundf(duty * 100); return true;
  }
  const uint16_t *s = setting(a);
  if (s) v = *s;
  return s;
}

static bool writeRegister(uint16_t a, uint16_t v) {
  uint16_t *s = setting(a);
  if (!s) return false;
  *s = v;
  if (a == 8501) { manualHz = 0; onCommand(v); }
  else if (a == 8502) refHz = constrain((int16_t)v / 10.0f, 0.0f, 50.0f);
  return true;
}

static uint16_t crc16(const uint8_t *p, size_t n) {
  uint16_t c = 0xFFFF;
  while (n--) {
    c ^= *p++;
    for (int i = 0; i < 8; i++) c = c & 1 ? c >> 1 ^ 0xA001 : c >> 1;
  }
  return c;
}

static uint8_t rx[256];
static size_t rxLen = 0;

static void answer(uint8_t *p, size_t n) {
  const uint16_t c = crc16(p, n);
  p[n++] = c & 0xFF;
  p[n++] = c >> 8;
  delay(2);  // the 3.5 characters of silence between two messages
  digitalWrite(PIN_DE, HIGH);
  Serial2.write(p, n);
  Serial2.flush();  // until the last stop bit is out
  digitalWrite(PIN_DE, LOW);
}

static void onFrame(const uint8_t *f) {
  static uint8_t out[256];
  const uint8_t fc = f[1];
  const uint16_t a = f[2] << 8 | f[3], n = f[4] << 8 | f[5];
  uint8_t error = 0;
  size_t len = 0;
  out[0] = ADDRESS;
  out[1] = fc;
  if (a < 60000) { heard = true; heardMs = millis(); }  // the bench's extras are no sign of life, as in the simulator
  requests++;
  if (fc == 3) {
    if (n < 1 || n > 120) error = 3;
    out[2] = n * 2;
    for (uint16_t i = 0; i < n && !error; i++) {
      uint16_t v = 0;
      if (!readRegister(a + i, v)) error = 2;
      out[3 + 2 * i] = v >> 8;
      out[4 + 2 * i] = v & 0xFF;
    }
    len = 3 + 2 * n;
  } else if (fc == 6) {
    if (!writeRegister(a, n)) error = 2;
    memcpy(out + 2, f + 2, 4);
    len = 6;
  } else {  // 16
    for (uint16_t i = 0; i < n && !error; i++)
      if (!writeRegister(a + i, f[7 + 2 * i] << 8 | f[8 + 2 * i])) error = 2;
    memcpy(out + 2, f + 2, 4);
    len = 6;
  }
  if (error) { out[1] = fc | 0x80; out[2] = error; len = 3; }
  answer(out, len);
}

static void serveModbus() {
  static uint32_t byteMs = 0;
  if (rxLen && !Serial2.available() && millis() - byteMs > 20) rxLen = 0;  // a message that broke off
  while (Serial2.available()) {
    byteMs = millis();
    rx[rxLen++] = Serial2.read();
    for (;;) {
      if (rxLen < 7) break;
      const uint8_t fc = rx[1];
      const bool ours = rx[0] == ADDRESS && (fc == 3 || fc == 6 || (fc == 16 && rx[6] == 2 * (rx[4] << 8 | rx[5]) && rx[6] > 0 && rx[6] <= 240));
      const size_t need = fc == 16 ? 9 + rx[6] : 8;
      if (ours && rxLen < need) break;
      if (ours && crc16(rx, need - 2) == (uint16_t)(rx[need - 2] | rx[need - 1] << 8)) {
        rxLen = 0;
        onFrame(rx);
        while (Serial2.available()) Serial2.read();  // the receiver floats while we send
        return;
      }
      memmove(rx, rx + 1, --rxLen);  // not the beginning of a message: look one byte further
    }
  }
}

// ---------------------------------------------------------------- serial port, for building and testing
static void status() {
  Serial.printf("state     %s%s, %.1f Hz, PWM %.0f %%\n", STATE_NAME[state], state == FAULT ? lft == LFT_ULF ? " (well empty)" : " (current)" : "", hz, duty * 100);
  Serial.printf("cable     %s, %u requests so far\n", heard ? "a controller is asking" : "no controller", (unsigned)requests);
  Serial.printf("float     %s\n", cfg(FLOAT) == 0 ? "not fitted" : sense.wet ? "water" : "DRY: the pump will not run");
  Serial.printf("flow      %u ml so far, %.0f ml/min, %u pulses\n", (unsigned)sense.ml, sense.mlMin, (unsigned)pulseCount());
  if (sense.ina) Serial.printf("current   %.0f mA at %.2f V = %.0f mW\n", sense.mA, sense.mV / 1000, sense.mA * sense.mV / 1000);
  else Serial.println("current   no INA219 found on GPIO 21/22: no protection against a stuck pump");
  Serial.printf("sun       %.0f %%\n", sense.sun);
  for (auto &s : SET) Serial.printf("set %-6s %-7g %s\n", s.key, s.value, s.what);
}

static void onLine(char *line) {
  static uint32_t calFrom = 0;
  char *cmd = strtok(line, " \t"), *a = strtok(nullptr, " \t"), *b = strtok(nullptr, " \t");
  if (!cmd) return;
  if (!strcmp(cmd, "status")) return status();
  if (!strcmp(cmd, "stop")) { manualHz = 0; if (state == ENABLED) state = SWITCHED_ON; return (void)Serial.println("stopping"); }
  if (!strcmp(cmd, "reset")) { onCommand(0); onCommand(0x80); return (void)Serial.println(state == FAULT ? "the well is still empty" : "ok"); }
  if (!strcmp(cmd, "run") && a) {  // run <percent> <seconds>
    if (state == ENABLED || state == FAULT) return (void)Serial.println(state == FAULT ? "there is a fault: `reset` first" : "the controller is running the pump");
    manualHz = constrain(atof(a), 0.0, 100.0) / 2;
    manualMs = constrain(b ? atof(b) : 5.0, 0.0, 120.0) * 1000;
    manualFrom = millis();
    return (void)Serial.printf("pump at %.0f %% for %.0f s\n", manualHz * 2, manualMs / 1000.0);
  }
  if (!strcmp(cmd, "cal")) {  // cal, run the pump into a measuring jug, cal <ml in the jug>
    const float ml = a ? atof(a) : 0;
    if (ml <= 0) { calFrom = pulseCount(); return (void)Serial.println("counting. Run the pump into the jug, then type: cal <ml in the jug>"); }
    const uint32_t n = pulseCount() - calFrom;
    if (n < 100) return (void)Serial.printf("only %u pulses: check the wire of the flow sensor\n", (unsigned)n);
    SET[PPL].value = n * 1000.0f / ml;
    store.putFloat("ppl", SET[PPL].value);
    return (void)Serial.printf("saved: %.0f pulses for 1 litre\n", SET[PPL].value);
  }
  if (!strcmp(cmd, "set") && a && b) {
    for (auto &s : SET) {
      if (strcmp(s.key, a)) continue;
      const float v = atof(b);
      if (v < s.lowest || v > s.highest) return (void)Serial.printf("%s has to be %g to %g\n", a, s.lowest, s.highest);
      s.value = v;
      store.putFloat(s.key, v);
      return (void)Serial.printf("saved: %s = %g\n", a, v);
    }
  }
#ifdef BENCH_EMULATED
  if (!strcmp(cmd, "sim") && a && b) {
    if (!strcmp(a, "float")) simWet = !strcmp(b, "wet");
    if (!strcmp(a, "stuck")) simStuck = !strcmp(b, "on");
    return (void)Serial.printf("sim %s %s\n", a, b);
  }
#endif
  Serial.println("status                everything this board sees\n"
                 "run <percent> <s>     run the pump without a controller, for example: run 60 5\n"
                 "stop                  stop the pump\n"
                 "reset                 clear a fault\n"
                 "cal                   measure the flow sensor: cal, run 100 60, then cal <ml in the jug>\n"
                 "set <name> <value>    change a setting; `status` lists them");
}

static void serveSerial() {
  static char line[80];
  static size_t n = 0;
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\r' || c == '\n') { line[n] = 0; n = 0; onLine(line); }
    else if (n < sizeof(line) - 1) line[n++] = c;
  }
}

void setup() {
  digitalWrite(PIN_PUMP, LOW);  // first of all: the pump off
  pinMode(PIN_PUMP, OUTPUT);
  digitalWrite(PIN_DE, LOW);  // listen
  pinMode(PIN_DE, OUTPUT);
  Serial.begin(115200);
  store.begin("bench", false);
  for (auto &s : SET) {
    const float v = store.getFloat(s.key, s.value);
    if (v >= s.lowest && v <= s.highest) s.value = v;
  }
  hardwareBegin();
  setPump(0);
  Serial2.begin(19200, SERIAL_8E1, PIN_RX, PIN_TX);  // the factory format of the Altivar (NVE41308 p.32-33)
  enableLoopWDT();  // a loop that hangs restarts the board, and the pump stands
  Serial.println("Bench drive starts: an ESP32 that stands in for an Altivar. Type help");
}

void loop() {
  static uint32_t last = 0;
  serveModbus();
  serveSerial();
  const uint32_t t = millis() - last;
  if (t < 10) { delay(1); return; }
  last = millis();
  step(min(t, (uint32_t)200) / 1000.0f);
}
