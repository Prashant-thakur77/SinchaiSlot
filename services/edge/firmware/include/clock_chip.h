#pragma once
// A DS3231 clock chip with its own battery, so that the board knows the time at sunrise without a network. It keeps local
// time (IST). chipRead() gives 0 when there is no chip, or when it stopped because its battery is empty.
#include <Arduino.h>
#include <time.h>

#include "config.h"

static bool plausible(long long t) { return t > 1700000000LL && t < 2100000000LL; }  // 2023 to 2036

#ifdef SINCHAI_SERIAL_UPLINK
// The emulator has no such chip: the bench keeps the time in two registers beside those of the drive. 0 = no chip.
#include "drive.h"
static const uint16_t SIM_CHIP = 60010;
static time_t chipRead() {
  if (modbus.readHoldingRegisters(SIM_CHIP, 2) != modbus.ku8MBSuccess) return 0;
  const uint32_t t = (uint32_t)modbus.getResponseBuffer(0) << 16 | modbus.getResponseBuffer(1);
  return plausible(t) ? t : 0;
}
static void chipWrite(time_t t) {
  writeReg(SIM_CHIP, (uint32_t)t >> 16);
  writeReg(SIM_CHIP + 1, (uint32_t)t & 0xFFFF);
}
#else
#include <Wire.h>
static const uint8_t CHIP = 0x68, CHIP_STATUS = 0x0F, CHIP_STOPPED = 0x80;

static uint8_t bcd(int v) { return v / 10 << 4 | v % 10; }
static int fromBcd(uint8_t v) { return (v >> 4) * 10 + (v & 15); }
static time_t secondsAt(int y, int m, int d, int h, int mi, int s) {  // since 1970; mktime() would apply the time zone
  y -= m <= 2;
  const int era = y / 400, yoe = y - era * 400, doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  return (era * 146097LL + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468) * 86400LL + h * 3600 + mi * 60 + s;
}
static bool chipGet(uint8_t reg, uint8_t *to, uint8_t n) {
  Wire.beginTransmission(CHIP);
  Wire.write(reg);
  if (Wire.endTransmission(false) || Wire.requestFrom(CHIP, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) to[i] = Wire.read();
  return true;
}
static time_t chipRead() {
  uint8_t status, r[7];
  if (!chipGet(CHIP_STATUS, &status, 1) || status & CHIP_STOPPED || !chipGet(0, r, 7)) return 0;
  const time_t t = secondsAt(2000 + fromBcd(r[6]), fromBcd(r[5] & 0x1F), fromBcd(r[4]), fromBcd(r[2] & 0x3F), fromBcd(r[1]), fromBcd(r[0]));
  return plausible(t) ? t : 0;
}
static void chipWrite(time_t t) {
  struct tm v;
  gmtime_r(&t, &v);
  Wire.beginTransmission(CHIP);
  Wire.write(0);
  for (int x : {v.tm_sec, v.tm_min, v.tm_hour, v.tm_wday + 1, v.tm_mday, v.tm_mon + 1, v.tm_year - 100}) Wire.write(bcd(x));
  uint8_t status;
  if (Wire.endTransmission() || !chipGet(CHIP_STATUS, &status, 1)) return;
  Wire.beginTransmission(CHIP);  // it runs again: take back the mark that it had stopped
  Wire.write(CHIP_STATUS);
  Wire.write(status & ~CHIP_STOPPED);
  Wire.endTransmission();
}
#endif
