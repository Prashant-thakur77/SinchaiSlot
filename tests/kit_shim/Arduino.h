// Just enough of an ESP32 to run the sketches of Harsh's kit on this computer, unchanged and by a clock that the test moves
// (tests/kit_boards.py). Each sketch is a program of its own; what it prints to a port comes out as "<port>|<text>".
#pragma once
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#define IRAM_ATTR
enum { LOW, HIGH };
enum { INPUT, OUTPUT, INPUT_PULLUP };
enum { RISING };
enum { SERIAL_8E1 };
typedef uint8_t byte;
struct World { uint32_t ms = 0; int pin[40] = {}; int pot = 1393; int pwm = 0; int mv = 5200; bool ina = true, stuck = false, blocked = false; char key = 0; void (*pulse)() = nullptr; double water = 0; };
extern World W;
inline uint32_t millis() { return W.ms; }
inline void delay(int) {}
inline void pinMode(int, int) {}
inline void digitalWrite(int p, int v) { W.pin[p] = v; }
inline int digitalRead(int p) { return W.pin[p]; }
inline int analogRead(int) { return W.pot; }
inline int digitalPinToInterrupt(int p) { return p; }
inline void attachInterrupt(int, void (*f)(), int) { W.pulse = f; }
inline bool ledcAttach(int, int, int) { return true; }
inline bool ledcWrite(int, int d) { W.pwm = d; return true; }
inline void ledcDetach(int) {}
struct Port {
  int n; std::string in, out;
  void begin(int, int = 0, int = 0, int = 0) {}
  int available() { return in.size(); }
  int read() { if (in.empty()) return -1; const char c = in[0]; in.erase(0, 1); return (uint8_t)c; }
  void println(const char *s) { out += s; out += "\r\n"; }
  void printf(const char *f, ...) { char b[300]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a); out += b; }
};
extern Port Serial, Serial2;
