#pragma once
#include "Wire.h"
#define SSD1306_SWITCHCAPVCC 0
#define SSD1306_WHITE 1
struct Adafruit_SSD1306 {
  Adafruit_SSD1306(int, int, Wire_ *, int) {}
  bool begin(int, int, bool, bool) { return true; }
  void clearDisplay() {} void setCursor(int, int) {} void setTextSize(int) {} void setTextColor(int) {} void display() {}
  void println(const char *) {} void printf(const char *, ...) {}
};
