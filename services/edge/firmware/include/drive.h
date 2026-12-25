#pragma once
// The Altivar drive over Modbus RTU: telemetry, run and stop. Nothing here waits for the drive to change state.
#include <Arduino.h>
#include <ModbusMaster.h>

#include "config.h"
#include "old_controller.h"
#include "pump_curve.h"

struct Drive {
  bool ok = false;  // every register below was read
  uint16_t eta = 0, lft = 0;
  float hz = 0, kw = 0;
  bool running = false;  // operation enabled
  bool fault = false;    // from the status word: LFT only names the last fault, and not every number is known
  bool noSun = false;    // that fault is only the evening: nobody has to look at it
  bool sto = false;      // the emergency stop is pressed; it cuts the motor's torque by wire
};

enum class Start : uint8_t { none, ready, enable };

static ModbusMaster modbus;
static uint16_t configBits = 0;  // bits 12/13 select the motor settings all the time, so every command carries them
static Start startPhase = Start::none;
static uint32_t startMs = 0;

static float secondsSince(uint32_t ms) { return (millis() - ms) * (float)SINCHAI_TIME_SCALE / 1000.0f; }

static void preTx() { digitalWrite(RS485_DE_PIN, HIGH); }
static void postTx() { digitalWrite(RS485_DE_PIN, LOW); }
static void driveBegin() {
  pinMode(RS485_DE_PIN, OUTPUT);
  postTx();
  if (old.fitted) Serial2.begin(old.baud, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
  else Serial2.begin(MODBUS_BAUD, MODBUS_CONFIG, PIN_RS485_RX, PIN_RS485_TX);
  modbus.begin(old.fitted ? old.meter : DRIVE_ADDR, Serial2);
  modbus.preTransmission(preTx);
  modbus.postTransmission(postTx);
}
static bool writeReg(uint16_t reg, uint16_t v) { return modbus.writeSingleRegister(reg, v) == modbus.ku8MBSuccess; }
static bool writeCmd(uint16_t v) { return old.fitted || writeReg(REG_CMD, v | configBits); }
static bool readReg(uint16_t reg, uint16_t &v) {
  if (modbus.readHoldingRegisters(reg, 1) != modbus.ku8MBSuccess) return false;
  v = modbus.getResponseBuffer(0);
  return true;
}

static uint16_t stateOf(uint16_t eta) { return eta & 0x6F; }  // NVE41308 p.49
static const char *stateName(uint16_t eta) {
  if (eta & ETA_FAULT) return "fault";
  switch (stateOf(eta)) {
    case 0x40: return "switch_on_disabled";
    case 0x21: return "ready_to_switch_on";
    case 0x23: return "switched_on";
    case 0x27: return "operation_enabled";
    case 0x07: return "quick_stop_active";
    default: return "unknown";
  }
}

static Drive readDrive() {
  Drive d;
  if (old.fitted) {
    d.ok = oldReadKw(modbus, d.kw);
    if (!d.ok) return d;
    d.running = oldRuns();
    d.eta = d.running ? 0x27 : 0x23;  // in the words of a drive, so that the messages read the same
    d.hz = d.running ? oldSpeedHz(d.kw) : 0;
    d.sto = stopPressed();
    return d;
  }
  uint16_t rfr = 0, opr = 0, hmis = 0;
  d.ok = readReg(REG_ETA, d.eta) && readReg(REG_RFR, rfr) && readReg(REG_OPR, opr) && readReg(REG_LFT, d.lft) && readReg(REG_HMIS, hmis);
  if (!d.ok) return d;
  d.hz = (int16_t)rfr / 10.0f;
  // OPR is a share of the rated power of the motor whose settings are active.
  d.kw = (int16_t)opr / 100.0f * (configBits & CMD_CONFIG_1 ? MILL_RATED_KW : configBits & CMD_CONFIG_2 ? CHAFF_RATED_KW : PUMP_RATED_KW);
  d.running = stateOf(d.eta) == 0x27;
  d.fault = d.eta & ETA_FAULT;
  d.noSun = d.fault && d.lft == LFT_NO_SUN;
  d.sto = hmis == HMIS_STO;
  return d;
}

// Both settings are writable only with the motor stopped. Returns false until the drive has taken them.
static bool commissionDrive() {
  if (old.fitted) return true;  // nothing to set
  uint16_t eta, sll;
  if (!readReg(REG_ETA, eta)) return false;
  if (stateOf(eta) == 0x27) writeCmd(CMD_SWITCH_ON);
  return writeReg(REG_TTO, COMM_TIMEOUT_DS) && writeReg(REG_SLL, SLL_PER_STT) && readReg(REG_SLL, sll) && sll == SLL_PER_STT;
}

static void driveStop() {
  startPhase = Start::none;
  if (old.fitted) return oldRun(false);
  writeCmd(CMD_SWITCH_ON);
}

// NVE41308 p.51-52: shutdown, "ready to switch on", reference, enable operation, "operation enabled".
static void driveStart() {
  startPhase = Start::ready;
  startMs = millis();
  if (old.fitted) return oldRun(true);
  writeCmd(CMD_SHUTDOWN);
}
// One look at the drive per call. 1 = the motor runs, 0 = not yet, -1 = no answer in time. A command the drive
// missed is sent again.
static int driveStartPoll() {
  uint16_t eta;
  if (old.fitted) {
    startPhase = Start::none;
    return 1;
  }
  if (readReg(REG_ETA, eta)) {
    if (startPhase == Start::ready) {
      if (stateOf(eta) == 0x21) startPhase = Start::enable; else writeCmd(CMD_SHUTDOWN);
    } else if (stateOf(eta) == 0x27) {
      startPhase = Start::none;
      return 1;
    }
    if (startPhase == Start::enable && stateOf(eta) == 0x21 && writeReg(REG_LFR, 500))  // 50.0 Hz; the sun limits the speed
      writeCmd(CMD_ENABLE_OP);
  }
  if (millis() - startMs <= START_TIMEOUT_MS) return 0;
  driveStop();
  return -1;
}
