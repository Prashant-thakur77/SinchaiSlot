#pragma once
// Three contactors between the drive and its motors: K1 pump, K2 flour mill, K3 chaff cutter.
// They are interlocked through each other's auxiliary contacts; the rule here comes on top: no coil
// is energised unless all three contactors read open.
#include <Arduino.h>

#include "config.h"

static const uint8_t COIL_PIN[3] = {PIN_COIL_K1, PIN_COIL_K2, PIN_COIL_K3};
static const uint8_t AUX_PIN[3] = {PIN_AUX_K1, PIN_AUX_K2, PIN_AUX_K3};
static bool coilOn[3] = {false, false, false};

#ifdef SINCHAI_SIM_CONTACTORS
// The emulator has no contactors. These follow their coils, and the bench can make one stick or fail to close:
// {"type":"contactor","stuck_closed":"K1"} or {"type":"contactor","fails_to_close":"K2"}, which also drops out if it was
// closed; without a name all are free.
static bool simClosed[3] = {false, false, false};
static int simStuck = -1, simFails = -1;
static void simMove() {
  for (int k = 0; k < 3; k++) {
    bool want = coilOn[k];
    if (simClosed[k] && k == simStuck) want = true;
    if (k == simFails) want = false;
    if (want && !simClosed[k] && (simClosed[(k + 1) % 3] || simClosed[(k + 2) % 3])) want = false;  // interlock
    if (want == simClosed[k]) continue;
    simClosed[k] = want;
    Serial.printf("contact K%d %s\n", k + 1, want ? "closed" : "open");
  }
}
static bool contactClosed(int k) { return simClosed[k]; }
#else
static void simMove() {}
static bool contactClosed(int k) { return digitalRead(AUX_PIN[k]) == HIGH; }
#endif

static void setCoil(int k, bool on) {
  if (coilOn[k] != on) Serial.printf("coil K%d %s\n", k + 1, on ? "on" : "off");
  coilOn[k] = on;
  digitalWrite(COIL_PIN[k], on ? HIGH : LOW);
}

// Asked twice: a disturbance on the wire is not a contactor that opened.
static bool contactLost(int k) {
  if (contactClosed(k)) return false;
  delay(PRESS_MS);
  return !contactClosed(k);
}

static bool allOpen() { return !contactClosed(0) && !contactClosed(1) && !contactClosed(2); }

static void openAll() {
  for (int k = 0; k < 3; k++) setCoil(k, false);
  simMove();
}

static bool closeOnly(int k) {
  for (int i = 0; i < 3; i++)
    if (i != k) setCoil(i, false);
  if (!allOpen()) return false;
  setCoil(k, true);
  simMove();
  return true;
}

static void contactorsBegin() {
  for (int k = 0; k < 3; k++) {
    digitalWrite(COIL_PIN[k], LOW);  // the level first, then the direction, so the coil never sees a pulse
    pinMode(COIL_PIN[k], OUTPUT);
    pinMode(AUX_PIN[k], INPUT_PULLUP);
  }
}
