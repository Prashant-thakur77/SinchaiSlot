#pragma once
// The ready button and the horn at the mill and the chaff cutter. main.cpp has the rule that uses them.
#include <Arduino.h>

#include "config.h"

static bool hornOn = false;
static uint32_t hornMs = 0;

static void readyBegin() {
  digitalWrite(PIN_HORN, LOW);
  pinMode(PIN_HORN, OUTPUT);
  pinMode(PIN_READY, INPUT_PULLUP);
}

static void sound(bool on) {
  if (on == hornOn) return;
  hornOn = on;
  hornMs = millis();
  digitalWrite(PIN_HORN, on ? HIGH : LOW);
  Serial.printf("horn %s\n", on ? "on" : "off");
}

// True once for each press. The button has to be seen up and then down, each for PRESS_MS: a button that sticks or a wire
// that touches earth lets one machine start at most, and a cut wire none. Call it on every pass of the loop.
static bool readyPressed() {
  static bool seen = true, down = true;  // down when the board starts does not count
  static uint32_t since = 0;
  const bool now = digitalRead(PIN_READY) == LOW;
  if (now != seen) { seen = now; since = millis(); }
  if (seen == down || millis() - since < PRESS_MS) return false;
  down = seen;
  return down;
}
