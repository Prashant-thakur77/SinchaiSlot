#pragma once
// One drive, three motors: the changeover sequence of services/devices/sinchai_devices/changeover.py, with the same
// steps, limits and failures. step() does one step and returns, so messages are served in between.
#include <Arduino.h>

#include "commissioning.h"
#include "config.h"
#include "contactors.h"
#include "drive.h"

static const char *const MOTOR[3] = {"pump", "mill", "chaff"};  // index = drive configuration = contactor K1..K3
static const char *const MOTOR_LABEL[3] = {"Pump", "Flour mill", "Chaff cutter"};
static const char *const MOTOR_START[3] = {"Pump curve; no special start",
                                           "Starts with the hopper shut; grain is fed only once the mill is at speed",
                                           "Starts with the feed rollers idle"};

enum class Step : uint8_t { idle, stop, zero, open, select, interlock, close, start };

struct Changeover {
  int current = -1;  // the motor behind the drive; -1 = none, as after a power cut or a failure
  int target = -1;
  Step state = Step::idle;
  String failed;
  Wrong wrong;  // the drive's setting that ended the last one
  float seconds = 0;  // how long the last one took

  bool switching() const { return target >= 0; }
  bool ready(int motor) const { return !switching() && motor == current && contactClosed(motor); }

  void request(int motor, const Drive &d) {
    target = motor;
    failed = "";
    wrong = Wrong();
    t0_ = millis();
    go(Step::stop, "stop", String(current < 0 ? "Nothing" : MOTOR_LABEL[current]) + " -> " + MOTOR_LABEL[motor]);
    driveStop();
  }

  void fail(const String &why) {
    failed = why;
    driveStop();
    openAll();
    go(Step::idle, "failed", why);
    current = target = -1;
  }

  // The contactor of the running motor has opened by itself. The drive says nothing about that (OPL = OAC) and would catch the
  // motor again when the contactor is back, so somebody has to look first.
  void lost() {
    t0_ = millis();
    wrong = Wrong();
    fail(name(current) + " opened while its motor ran: all coils off");
  }

  // The drive does not answer any more: end the sequence and leave the contactors as they are, because the motor may still
  // turn. The caller opens them once it cannot.
  void giveUp() {
    state = Step::idle;
    failed = "";
    current = target = -1;
  }

  // `wanted` is the motor the plan wants at this moment, -1 for none. The motor is only started if it is still this
  // one: a slot that has ended, a fault or a stop command must not end in a machine that starts by itself.
  void step(const Drive &d, int wanted) {
    const int k = target;
    const float waited = secondsSince(since_);
    switch (state) {
      case Step::stop:
        go(Step::zero, "zero", "decelerating from " + String(d.hz, 1) + " Hz");
        break;
      case Step::zero: {
        uint16_t lcr = 0;
        const bool asked = d.hz == 0.0f && !d.running && readReg(REG_LCR, lcr);
        const float amps = lcr / 10.0f;
        if (asked && amps < STILL_A) {
          go(Step::open, "open", "RFR = 0.0 Hz, " + String(amps, 1) + " A, drive " + stateName(d.eta) + "; opening " + name(current));
          openAll();
        } else if (waited > STOP_TIMEOUT_S) {
          fail(asked ? "current still flows 30 s after the stop (LCR " + String(amps, 1) + " A)"
                     : "drive did not reach 0 Hz in 30 s (RFR " + String(d.hz, 1) + " Hz)");
        }
        break;
      }
      case Step::open: {
        int stuck = -1;
        for (int i = 0; i < 3; i++)
          if (contactClosed(i)) stuck = i;
        if (stuck >= 0) {
          if (waited > OPEN_TIMEOUT_S) fail(name(stuck) + " stuck closed: changeover stopped, all coils off");
          break;
        }
        if (!setUp(k, ONCE)) break;
        configBits = k == 1 ? CMD_CONFIG_1 : k == 2 ? CMD_CONFIG_2 : 0;
        if (writeCmd(CMD_SWITCH_ON))  // sent again at the next look if the drive did not take it
          go(Step::select, "select", name(current) + " open; requesting configuration " + String(k));
        break;
      }
      case Step::select: {
        uint16_t cnfs;
        if (!readReg(REG_CNFS, cnfs)) break;
        if (cnfs == k + 1 && commissionDrive()) {  // each configuration has its own answer to a silent board (SLL)
          if (setUp(k, EACH)) go(Step::interlock, "interlock", "CNFS = " + String(cnfs) + ": configuration " + String(k) + " (" + MOTOR[k] + ") active");
        } else if (waited > SELECT_TIMEOUT_S) {
          fail("configuration " + String(k) + " not confirmed (CNFS " + String(cnfs) + ")");
        }
        break;
      }
      case Step::interlock:
        if (!allOpen()) { fail("interlock: a contactor still reads closed"); break; }
        go(Step::close, "close", "all open; closing " + name(k));
        closeOnly(k);
        break;
      case Step::close:
        if (contactClosed(k)) {
          if (wanted != k) { finish("off", "not wanted any more; the motor stays off"); break; }
          go(Step::start, "start", name(k) + " closed; run command. " + MOTOR_START[k]);
          driveStart();
        } else if (waited > CLOSE_TIMEOUT_S) {
          fail(name(k) + " did not close within 0.15 s: all coils off");
        }
        break;
      case Step::start:
        if (wanted != k) {
          if (d.running || startPhase != Start::none) driveStop();
          finish("off", "not wanted any more; the motor stays off");
        } else if (d.running && (d.hz >= 45.0f || waited > SPEED_TIMEOUT_S)) {
          finish("running", String(d.hz, 1) + " Hz, " + String(d.kw, 2) + " kW" + (k == 1 ? ". Hopper opens" : ""));
        } else if (startPhase == Start::none && waited > SPEED_TIMEOUT_S) {
          finish("off", "the drive did not start; the contactor is in and the start is tried again");
        }
        break;
      case Step::idle:
        break;
    }
  }

 private:
  uint32_t t0_ = 0, since_ = 0;

  static String name(int k) { return k < 0 ? String("all contactors") : "K" + String(k + 1); }
  // False: the drive is not set up for this motor, or did not answer and is asked again at the next look.
  bool setUp(int k, uint8_t which) {
    if (!readSettings(k, true, which, wrong)) return false;
    if (wrong.setting) fail(String(wrong.setting->name) + " reads " + String(wrong.reads) + ", needs " + wrong.setting->needs);
    return !wrong.setting;
  }
  void go(Step s, const char *word, const String &detail) {
    state = s;
    since_ = millis();
    seconds = secondsSince(t0_);
    Serial.printf("changeover %.2f s %s: %s\n", seconds, word, detail.c_str());
  }
  void finish(const char *word, const String &detail) {
    go(Step::idle, word, detail);
    current = target;
    target = -1;
  }
};
