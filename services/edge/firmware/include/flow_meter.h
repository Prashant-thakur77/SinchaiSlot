#pragma once
// The water meter in the pump's outlet pipe closes a contact once for every so many litres. Same rule as in
// services/edge/sinchai_edge/controller.py: it decides what is billed as long as it counts, and when the pump runs and no pulse
// comes, the drive's estimate takes over.
#include <Arduino.h>

#include "config.h"
#include "old_controller.h"

static float litresPerPulse = 100;  // of an 80 mm meter; 0 = no meter fitted

#ifdef SINCHAI_SERIAL_UPLINK
// In the emulator the simulated drive counts the pulses, in a register beside its own (sim_server.py).
#include "drive.h"
static void flowMeterBegin() {}
static uint32_t pulseCount() {
  static uint16_t last = 0;
  static bool first = true;
  static uint32_t total = 0;
  uint16_t v;
  if (!readReg(60003, v)) return total;
  if (!first) total += (uint16_t)(v - last);
  first = false;
  last = v;
  return total;
}
#else
static volatile uint32_t pulses = 0;
static void IRAM_ATTR onPulse() {  // both edges, because the contact bounces when it opens too
  static uint32_t edge = 0;
  const uint32_t now = millis(), quiet = now - edge;
  edge = now;
  if (quiet >= PULSE_MS && digitalRead(PIN_FLOW) == LOW) pulses = pulses + 1;
}
static void flowMeterBegin() {
  pinMode(PIN_FLOW, INPUT_PULLUP);  // GPIO 34 of the ESP32 has no pull-up of its own: fit one outside
  attachInterrupt(digitalPinToInterrupt(PIN_FLOW), onPulse, CHANGE);
}
static uint32_t pulseCount() { return pulses; }
#endif

struct Water {
  bool silent = false;                // the pump runs, and the meter does not count
  float noPulseS = 0, noPulseM3 = 0;  // the pump has run this long since the last pulse, and what the drive says came
  float runDrive = 0, runMeter = 0;   // over this run, while the meter counted
  bool tail = false;                  // the pump was told to stop, but the pipe may still be running
  uint32_t seen = 0;
  float counted() {  // m3 since the last look
    if (litresPerPulse <= 0) return 0;
    const uint32_t n = pulseCount(), more = n - seen;
    seen = n;
    return more * litresPerPulse / 1000;
  }
  void newRun() { noPulseS = noPulseM3 = runDrive = runMeter = 0; }
  // What the farmer pays for. `estimated`: a part of it is the drive's estimate; `fellSilent`: since just now.
  float bill(float drive, float meter, float dtS, bool &estimated, bool &fellSilent) {
    fellSilent = false;
    if (litresPerPulse <= 0) { estimated = true; return drive; }
    if (silent) {  // what the meter may show when it is back has been billed by the estimate already
      estimated |= drive > 0;
      silent = meter == 0;
      if (!silent) noPulseS = noPulseM3 = 0;  // the wait begins again: those minutes are billed
      return drive;
    }
    if (meter > 0) noPulseS = noPulseM3 = 0; else { noPulseS += dtS; noPulseM3 += drive; }
    runDrive += drive;
    runMeter += meter;
    if (noPulseS < METER_SILENT_S || noPulseM3 < 3 * litresPerPulse / 1000) return meter;
    fellSilent = true;
    if (old.fitted) {  // power and no water: a dry well or a broken wire, and without the speed nobody can tell which
      noPulseS = noPulseM3 = 0;
      return meter;
    }
    silent = estimated = true;
    runDrive -= noPulseM3;
    return noPulseM3;
  }
  bool differs() const { return runDrive >= 1.0f && fabsf(runMeter - runDrive) > METER_DIFFERS * runDrive; }
};
