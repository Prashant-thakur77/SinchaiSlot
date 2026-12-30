#pragma once
#include "Arduino.h"
#define makeKeymap(x) ((char *)x)
struct Keypad { Keypad(char *, byte *, byte *, int, int) {} char getKey() { const char k = W.key; W.key = 0; return k; } };
