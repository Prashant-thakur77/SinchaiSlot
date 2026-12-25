#pragma once
// A pump that keeps the controller it came with, of whatever make: the relay that would close K1 sits in that controller's
// remote-stop input and runs the pump, and an energy meter in the cable from the panels says what it takes. Same rules as
// services/devices/sinchai_devices/edge_kit.py. There is no Altivar on the cable then, and no second motor.
//
// The registers of the meter are settings. The values here are those of the RISH DC2111 MOD in our parts list (Modbus manual
// DMAN-00IM-1669 rev. D, p. 6-8: power in watts as a float in 4100 and 4101, read with function 03, high word first; 9600 baud, 8N1).
// Another meter, for example the Acrel DJSF1352-RN: power in kW in 54 and 55 (user manual V2.4, 7.4.1).
#include <Arduino.h>
#include <ModbusMaster.h>

#include "contactors.h"
#include "pump_curve.h"

struct OldController {
  bool fitted = false;
  uint8_t meter = 1;       // its address
  uint16_t power = 4100;   // the first of the two registers with the power
  float unit = 0.001f;     // what one of the meter's units is in kW: 0.001 for a meter that counts watts, 1 for kilowatts
  uint32_t baud = 9600;
  float idleKw = 0.05f;    // a controller that takes no more than this does not run its pump. Read off the meter while the pump stands
};
static OldController old;

static bool oldRuns() { return coilOn[0]; }
static void oldRun(bool on) { setCoil(0, on); }

// The red button has two contacts. One is in the wire of the relay, so the controller stops without this board. The other is on
// this input, so that the pump stays off after the button is let go, until somebody resets it. An ordinary stop, not a safety function.
#ifdef SINCHAI_SERIAL_UPLINK
static bool simStop = false;  // the emulator has no button: {"type":"red_button","pressed":true}
static bool stopContactOpen() { return simStop; }
#else
static bool stopContactOpen() { return digitalRead(PIN_STOP) == HIGH; }
#endif
// Call it on every pass of the loop. Seen open twice, PRESS_MS apart, counts as pressed: a disturbance on the wire is shorter, and
// the button stays in until somebody turns it.
static bool stopPressed() {
  static bool open = false;
  static uint32_t since = 0;
  const bool now = old.fitted && stopContactOpen();
  if (now && !open) since = millis();
  open = now;
  return open && millis() - since >= PRESS_MS;
}

static bool oldReadKw(ModbusMaster &bus, float &kw) {
  if (bus.readHoldingRegisters(old.power, 2) != bus.ku8MBSuccess) return false;
  const uint32_t raw = (uint32_t)bus.getResponseBuffer(0) << 16 | bus.getResponseBuffer(1);
  memcpy(&kw, &raw, sizeof kw);
  kw *= old.unit;
  return isfinite(kw) && fabsf(kw) < 100;  // anything else is another register, another word order or another unit
}

// Nobody measures the speed. This is the one at which our pump would take that power, so that a sun too weak for the motor and the
// second figure for the water are judged as with a drive that reports it.
static float oldSpeedHz(float kw) { return kw > old.idleKw ? 50.0f * speedForPower(kw) : 0.0f; }
