// stdin, one step a line: "<ms> <hex for Serial or -> <hex for Serial2 or -> [what=value ...]"; stdout: "<hex of Serial> <hex of Serial2> <pwm>".
#include "Arduino.h"
#include SKETCH
World W;
Port Serial{0}, Serial2{2};
static std::string unhex(const char *s) { std::string o; if (*s != '-') for (; s[0] && s[1]; s += 2) o += (char)strtol(std::string(s, 2).c_str(), nullptr, 16); return o; }
static void hex(std::string &s) { if (s.empty()) putchar('-'); for (unsigned char c : s) printf("%02x", c); s.clear(); }
int main() {
  W.pin[33] = LOW;
  setup();
  static char line[20000];
  while (fgets(line, sizeof line, stdin)) {
    const int ms = atoi(strtok(line, " \n"));
    Serial.in += unhex(strtok(nullptr, " \n"));
    Serial2.in += unhex(strtok(nullptr, " \n"));
    while (char *w = strtok(nullptr, " \n")) {
      char *v = strchr(w, '='); *v++ = 0;
      if (!strcmp(w, "key")) W.key = *v; else if (!strcmp(w, "dry")) W.pin[33] = atoi(v); else if (!strcmp(w, "stuck")) W.stuck = atoi(v);
      else if (!strcmp(w, "blocked")) W.blocked = atoi(v); else if (!strcmp(w, "ina")) W.ina = atoi(v); else if (!strcmp(w, "mv")) W.mv = atoi(v);
    }
    for (int i = 0; i < ms; i++) {
      W.ms++;
      if (W.pulse && W.pwm && !W.pin[33] && !W.blocked && (W.water += W.pwm / 102.0 * 0.03) >= 1) { W.water -= 1; W.pulse(); }
      loop();
    }
    hex(Serial.out); putchar(' '); hex(Serial2.out); printf(" %d\n", W.pwm); fflush(stdout);
  }
}
