#pragma once
// A 4x4 keypad behind a PCF8574 port chip on the clock chip's two wires: rows on P0 to P3, columns on P4 to P7.
// keyTyped() gives one character for each press. main.cpp decides what it means.
#include <Arduino.h>

#ifdef SINCHAI_SERIAL_UPLINK
static char keyTyped() { return 0; }  // the bench types with {"type":"keys","keys":"123456789#"}
#else
#include <Wire.h>
static const uint8_t KEYPAD = 0x20;
static const char KEYS[] = "123A456B789C*0#D";
static uint32_t keypadMs = 0, keypadPause = 0;

static bool portWrite(uint8_t v) {
  Wire.beginTransmission(KEYPAD);
  Wire.write(v);
  return Wire.endTransmission() == 0;
}
static char keyDown() {  // one row low at a time; the columns are pulled up inside the chip
  for (int row = 0; row < 4; row++) {
    if (!portWrite(0xFF & ~(1 << row)) || Wire.requestFrom(KEYPAD, (uint8_t)1) != 1) {
      keypadPause = 10000;  // no keypad on this board, or its wire is off: do not hold up the loop
      return 0;
    }
    const uint8_t columns = Wire.read() >> 4;
    for (int col = 0; col < 4; col++)
      if (!(columns & 1 << col)) return KEYS[row * 4 + col];
  }
  return 0;
}
static char keyTyped() {
  static char seen = 0, taken = 0;
  if (millis() - keypadMs < keypadPause) return 0;
  keypadMs = millis();
  keypadPause = 20;
  const char k = keyDown();
  if (k != seen) { seen = k; return 0; }  // the same key twice in a row: contacts bounce
  if (k == taken) return 0;
  taken = k;
  return k;
}
#endif
