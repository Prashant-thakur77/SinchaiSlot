#pragma once
// The bench has a 4x3 membrane keypad straight on seven pins, not behind a port chip. main.cpp asks for a key on every pass of its
// loop, so this is also where the bench does its own work: the display, the USB port and the readings for the app (controller.cpp).
#include <Arduino.h>

static void benchPass();
static void benchKey(char k);

#ifdef SINCHAI_SERIAL_UPLINK
static char keyTyped() { benchPass(); return 0; }  // the tests type with {"type":"keys","keys":"123456789#"}
#else
static const uint8_t ROW_PIN[4] = {13, 14, 18, 19}, COL_PIN[3] = {23, 25, 26};
static const char KEYS[] = "123456789*0#";

static void keypadBegin() {
  for (uint8_t p : ROW_PIN) pinMode(p, INPUT);  // only the row that is being read is driven, so two pressed keys never short two outputs
  for (uint8_t p : COL_PIN) pinMode(p, INPUT_PULLUP);
}
static char keyDown() {
  char k = 0;
  for (int r = 0; r < 4 && !k; r++) {
    digitalWrite(ROW_PIN[r], LOW);
    pinMode(ROW_PIN[r], OUTPUT);
    delayMicroseconds(30);
    for (int c = 0; c < 3 && !k; c++)
      if (digitalRead(COL_PIN[c]) == LOW) k = KEYS[r * 3 + c];
    pinMode(ROW_PIN[r], INPUT);
  }
  return k;
}
static char keyTyped() {
  static char seen = 0, taken = 0;
  static uint32_t lookMs = 0;
  benchPass();
  if (millis() - lookMs < 20) return 0;
  lookMs = millis();
  const char k = keyDown();
  if (k != seen) { seen = k; return 0; }  // the same key twice in a row: contacts bounce
  if (k == taken) return 0;
  taken = k;
  if (k) benchKey(k);
  return k;
}
#endif
