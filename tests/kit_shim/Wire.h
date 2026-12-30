#pragma once
#include "Arduino.h"
// An INA219: register 1 is the shunt in 10 uV (0.1 mA with 0.1 ohm), register 2 the bus in 4 mV above three status bits.
struct Wire_ {
  uint8_t reg = 0; int sent = 0;
  void begin(int, int) {}
  void setTimeOut(int) {}
  void beginTransmission(int) {}
  void write(int r) { reg = r; }
  int endTransmission(bool = true) { return W.ina ? 0 : 2; }
  int requestFrom(uint8_t, size_t n) { sent = 0; return W.ina ? n : 0; }
  int read() {
    const int ma = W.pwm ? (W.stuck ? 900 : W.pwm * 94 / 102) : 0;
    const uint16_t v = reg == 1 ? (uint16_t)(int16_t)(ma * 10) : (uint16_t)((W.mv - (W.pwm ? 90 : 0)) / 4 << 3);
    return sent++ ? v & 0xFF : v >> 8;
  }
};
static Wire_ Wire;
