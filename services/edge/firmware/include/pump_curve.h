#pragma once
// Pump model identical to services/devices/sinchai_devices/physics.py. What stands on the plates of this site's pump and machines
// are settings (`pumpKw`, `pumpM3h`, `pumpM`, `millKw`, `chaffKw`); the values here are those of default_pump() and MOTOR_KW.
// The rest of the curve, 1.4 times the rated head at no flow and 0.7 times of it before water comes, is our assumption for any pump.
#include <math.h>
struct Plates {
  float kw = 3.7f, q = 30.0f, h = 20.0f;  // the pump: motor kW, m3/h and metres of head at 50 Hz
  float millKw = 3.7f, chaffKw = 1.5f;
  bool good() const { return kw > 0.1f && kw < 50 && q > 1 && q < 500 && h > 1 && h < 500 && millKw > 0.1f && millKw < 50 && chaffKw > 0.1f && chaffKw < 50; }
  float h0() const { return 1.4f * h; }
  float hs() const { return 0.7f * h; }
  float a() const { return (h0() - h) / (q * q); }
  float b() const { return (h - hs()) / (q * q); }
};
static Plates plates;

static inline float flowAtSpeed(float n) {
  float q2 = (plates.h0() * n * n - plates.hs()) / (plates.a() + plates.b());
  return q2 > 0 ? sqrtf(q2) : 0.0f;
}

static inline float powerAtSpeed(float n) {
  const float rhoG = 9810.0f, eta = 0.45f;
  float q = flowAtSpeed(n);
  float h = plates.hs() + plates.b() * q * q;
  float pFlow = rhoG * (q / 3600.0f) * h / 1000.0f / eta;
  float pRatedRaw = rhoG * (plates.q / 3600.0f) * plates.h / 1000.0f / eta;
  float churn = 0.35f * pRatedRaw * n * n * n;
  float p = pFlow > churn ? pFlow : churn;
  return p * plates.kw / pRatedRaw;
}

static inline float speedForPower(float kw) {
  float low = 0, high = 1;
  for (int i = 0; i < 16; i++) {
    const float n = (low + high) / 2;
    if (powerAtSpeed(n) < kw) low = n; else high = n;
  }
  return low;
}

static inline float flowForPower(float kw) { return flowAtSpeed(speedForPower(kw)); }

// The drive as a water meter. When speed and power do not belong together the pump is not lifting water normally, so nothing
// is counted. Same rule as services/devices/sinchai_devices/meter.py.
static inline float flowEstimate(float hz, float kw) {
  const float q = flowAtSpeed(hz / 50.0f);
  return fabsf(flowForPower(kw) - q) <= 0.35f * q ? q : 0;
}
