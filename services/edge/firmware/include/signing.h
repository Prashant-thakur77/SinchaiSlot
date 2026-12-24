#pragma once
// Signatures on plans and commands: the same text and the same HMAC as services/edge/sinchai_edge/signing.py. The text is
// defined in docs/edge-protocol.md.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <mbedtls/md.h>

static void hmacSha256(const String &secret, const String &text, uint8_t out[32]) {
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), (const unsigned char *)secret.c_str(), secret.length(),
                  (const unsigned char *)text.c_str(), text.length(), out);
}

// Thousandths as a whole number, half rounded up. Both sides count in these, so they never differ in a last digit.
static long long milli(JsonVariantConst v) { return (long long)floor((v | 0.0) * 1000.0 + 0.5); }

static String planText(JsonVariantConst p) {
  JsonArrayConst slots = p["slots"].as<JsonArrayConst>();
  String s;
  s.reserve(80 + 90 * slots.size());
  s = String("plan|") + (p["pump_id"] | "") + "|" + p["version"].as<int>() + "|" + milli(p["budget_remaining_m3"]) + "|" +
      milli(p["load_kwh"]["mill"]) + "|" + milli(p["load_kwh"]["chaff"]) + "|" + milli(p["load_kwh"]["battery"]);
  for (JsonObjectConst x : slots)
    s += String("\n") + (x["start"] | "") + "|" + (x["end"] | "") + "|" + (x["kind"] | "") + "|" + (x["booking_id"] | "") + "|" +
         milli(x["m3"]) + "|" + ((x["paid"] | false) ? "1" : "0");
  return s;
}

static String commandText(const char *type, const char *pump, long long number) {
  return String(type) + "|" + pump + "|" + number;
}

// With no secret nothing is good: everybody can sign with an empty one.
static bool goodSignature(const String &secret, const String &text, JsonVariantConst given) {
  const char *mac = given | "";
  if (!secret.length() || strlen(mac) != 64) return false;
  uint8_t h[32], differs = 0;
  char hex[3];
  hmacSha256(secret, text, h);
  for (int i = 0; i < 32; i++) {
    snprintf(hex, sizeof(hex), "%02x", h[i]);
    differs |= (hex[0] ^ mac[2 * i]) | (hex[1] ^ mac[2 * i + 1]);
  }
  return !differs;
}
