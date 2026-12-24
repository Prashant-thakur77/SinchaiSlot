#pragma once
// One reading a minute is kept in flash while nobody listens: 8192 places of 32 bytes in the partition `readings`, more than
// five days. A reading's place is its number modulo 8192, so the newest overwrite the oldest. Flash can clear single bits but
// sets them only by the sector of 4 kB: "sent" is a mark written over the reading, and a sector is erased when its first
// place is needed. Nothing else has to be stored: a start of the board finds the newest and the oldest unsent by looking.
#include <Arduino.h>
#include <esp_partition.h>

struct __attribute__((packed)) Reading {
  uint32_t n;  // counts up; 0xFFFFFFFF = an empty place
  uint32_t t;  // local seconds
  uint16_t hz10, watts, eta, lft;
  int32_t budget100;  // m3 left, in hundredths
  uint32_t stopN;
  uint8_t flags;  // READ_ below, and the three contactors from bit 4
  int8_t load, waiting;  // motor, or -1
  uint8_t spare;
  uint16_t check;
  uint16_t sent;  // 0xFFFF = not yet
};
static_assert(sizeof(Reading) == 32, "places in flash");
enum { READ_DRIVE_OK = 1, READ_CHARGER = 2, READ_HELD = 4, READ_STOP_SEEN = 8, READ_K1 = 16 };

static const uint32_t SECTOR = 4096, PER_SECTOR = SECTOR / sizeof(Reading);
static const esp_partition_t *kept = nullptr;
static uint32_t places = 0, nextReading = 0, oldestUnsent = 0;

static uint16_t checkOf(const Reading &r) {  // CRC-16 over what stands before `check`
  uint16_t c = 0xFFFF;
  for (size_t i = 0; i < offsetof(Reading, check); i++) {
    c ^= ((const uint8_t *)&r)[i];
    for (int b = 0; b < 8; b++) c = c & 1 ? c >> 1 ^ 0xA001 : c >> 1;
  }
  return c;
}
static uint32_t placeOf(uint32_t n) { return n % places * sizeof(Reading); }
static bool sound(const Reading &r, uint32_t place) { return r.n != UINT32_MAX && r.n % places == place && r.check == checkOf(r); }

static void readingsBegin() {
  kept = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, (esp_partition_subtype_t)0x40, "readings");
  if (!kept) return (void)Serial.println("no room for readings: flash the partition table too");
  places = kept->size / sizeof(Reading);
  std::unique_ptr<Reading[]> page(new Reading[PER_SECTOR]);
  bool any = false, unsent = false;
  uint32_t newest = 0, oldest = 0;
  for (uint32_t p = 0; p < places; p++) {
    if (p % PER_SECTOR == 0 && esp_partition_read(kept, p * sizeof(Reading), page.get(), SECTOR) != ESP_OK) return;
    const Reading &r = page[p % PER_SECTOR];
    if (!sound(r, p)) continue;
    if (!any || r.n > newest) newest = r.n;
    if (r.sent == 0xFFFF && (!unsent || r.n < oldest)) { oldest = r.n; unsent = true; }
    any = true;
  }
  nextReading = any ? newest + 1 : 0;
  for (Reading r; nextReading % PER_SECTOR; nextReading++) {  // a place half written when the power went is left out
    static const uint8_t EMPTY = 0xFF;
    if (esp_partition_read(kept, placeOf(nextReading), &r, sizeof(r)) != ESP_OK) break;
    const uint8_t *b = (const uint8_t *)&r;
    if (std::all_of(b, b + sizeof(r), [](uint8_t x) { return x == EMPTY; })) break;
  }
  oldestUnsent = unsent ? oldest : nextReading;
  Serial.printf("readings waiting: %u\n", (unsigned)(nextReading - oldestUnsent));
}

static void readingsAdd(Reading &r) {
  if (!kept) return;
  if (nextReading % PER_SECTOR == 0) {
    esp_partition_erase_range(kept, placeOf(nextReading), SECTOR);
    if (nextReading + PER_SECTOR > places) oldestUnsent = std::max(oldestUnsent, nextReading + PER_SECTOR - places);
  }
  r.n = nextReading;
  r.check = checkOf(r);
  r.sent = 0xFFFF;
  esp_partition_write(kept, placeOf(nextReading), &r, sizeof(r));
  nextReading++;
}

// The oldest reading that is not sent, or false.
static bool readingsNext(Reading &r) {
  for (; kept && oldestUnsent < nextReading; oldestUnsent++)
    if (esp_partition_read(kept, placeOf(oldestUnsent), &r, sizeof(r)) == ESP_OK && sound(r, oldestUnsent % places)) return true;
  return false;
}
static void readingsSent() {
  const uint16_t mark = 0;
  esp_partition_write(kept, placeOf(oldestUnsent) + offsetof(Reading, sent), &mark, sizeof(mark));
  oldestUnsent++;
}
