#pragma once
// The settings this board reads from the drive before it starts a motor: the ones with a `raw` value in
// docs/schneider/commissioning.yaml, in the same order. A test compares the two.
#include "drive.h"

enum : uint8_t { PUMP = 1, MILL = 2, CUTTER = 4, EACH = PUMP | MILL | CUTTER, ONCE = 8 };  // ONCE = the drive has it once, not for each motor

struct Setting {
  const char *name;
  uint16_t reg, lowest, highest;
  uint8_t motors;
  bool contactors;  // only matters where contactors switch the drive between motors
  const char *needs;
};

static const Setting SETTINGS[] = {
    {"CHCF", 8401, 1, 1, EACH, false, "Not separate (SIM)"},
    {"FR1", 8413, 164, 164, EACH, false, "Modbus (MDB)"},
    {"RFC", 8411, 96, 96, EACH, false, "Channel 1 (FR1)"},
    {"CHM", 8025, 1, 1, ONCE, true, "Yes"},
    {"CNF1", 8021, 188, 188, ONCE, true, "C112"},
    {"CNF2", 8022, 189, 189, ONCE, true, "C113"},
    {"OPL", 9611, 2, 2, EACH, true, "No error triggered (OAC)"},
    {"R2", 5002, 2, 2, EACH, true, "Drive running (RUN)"},
    {"ETF", 7131, 129, 134, EACH, false, "DI2"},
    {"LET", 7090, 1, 1, EACH, false, "Active high (HIG)"},
    {"EPL", 7006, 1, 1, EACH, false, "Freewheel stop (YES)"},
    {"ATR", 7122, 0, 0, EACH, false, "No"},
    {"ADC", 10401, 0, 0, EACH, true, "No"},
    {"CTT", 9607, 6, 7, PUMP, false, "Energy saving (NLD) or V/F Quad. (UFQ)"},
    {"CTT", 9607, 0, 0, MILL | CUTTER, false, "SVC V (VVC)"},
    {"INR", 9020, 1, 1, EACH, false, "0.1 s"},
    {"ACC", 9001, 20, 50, PUMP, false, "5.0 s"},
    {"DEC", 9002, 20, 50, PUMP, false, "5.0 s"},
    {"LSP", 3105, 300, 450, PUMP, false, "30 Hz, then up until water comes"},
    {"ACC", 9001, 50, 200, MILL | CUTTER, false, "10.0 s"},
    {"DEC", 9002, 50, 100, MILL | CUTTER, false, "10.0 s"},
    {"ULT", 14411, 1, 100, PUMP, false, "20 s"},
};

struct Wrong {
  const Setting *setting = nullptr;
  uint16_t reads = 0;
  int motor = -1;
};

// The first setting that does not let this motor run. `which`: ONCE, EACH (what the drive keeps for each motor) or both. False when
// the drive did not answer.
static bool readSettings(int motor, bool contactors, uint8_t which, Wrong &wrong) {
  wrong = Wrong();
  if (old.fitted) return true;  // these are the settings of an Altivar
  for (const Setting &s : SETTINGS) {
    if (!(s.motors & ONCE ? which & ONCE : which & EACH && s.motors & 1 << motor) || (s.contactors && !contactors)) continue;
    uint16_t v;
    if (!readReg(s.reg, v)) return false;
    if (v >= s.lowest && v <= s.highest) continue;
    wrong.setting = &s;
    wrong.reads = v;
    wrong.motor = motor;
    return true;
  }
  return true;
}
