#pragma once
// When the battery charger may run. The charger and the drive both search for the panels' best working point, so it runs only
// when the drive does not search: at full speed, or stopped with nothing to run. The sun changes faster than a charger should be
// switched, so each change waits. Same rule and values as SpareSun in services/devices/sinchai_devices/charger.py.
#include <Arduino.h>

#include "config.h"

struct SpareSun {
  bool on = false;
  float sinceS = 1e9f;  // in this state; the first time it may go on as soon as there is sun to spare
  float spareS = 0, goneS = 0, lowS = 0;
  bool step(float dtS, bool spare, bool low, bool allowed) {
    sinceS += dtS;
    spareS = spare ? spareS + dtS : 0;
    goneS = spare ? 0 : goneS + dtS;
    lowS = low ? lowS + dtS : 0;
    const bool next = on ? allowed && lowS < CHARGER_LOW_S && (sinceS < CHARGER_LEAST_S || goneS < CHARGER_GONE_S)
                         : allowed && spareS >= CHARGER_SPARE_S && sinceS >= CHARGER_LEAST_S;
    if (next != on) { on = next; sinceS = 0; }
    return on;
  }
};
