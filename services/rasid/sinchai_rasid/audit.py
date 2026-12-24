"""Rasid anomaly audit: physical rules plus an Isolation Forest over receipt features.

The seals (integrity.py) show whether a receipt was changed after it was written. These rules ask whether it could
be true when it was written.

Rules
  R1 impossible water: more m3 per kWh than the pump curve allows at any speed, or more m3 than the pump can move in
     that time at full speed (+15% tolerance)
  R2 energy with no booking: pump energy recorded in a slot with no water receipt
  R3 booking with no energy: a water receipt with water but ~zero energy
  R4 meter disagreement: flow meter and drive estimate differ by more than 20%
  R5 impossible power: more kWh than the machine's rating allows in that time (+5%, and two minutes for rounding)
  R6 one pump, two receipts at the same time (machines' day totals are not compared: they have no exact time)
  R7 darkness: solar energy used before sunrise or after sunset
  R8 running backwards: negative amounts, an end before the start, or a booking whose later receipt starts before its
     earlier one ended
Statistical
  S1 Isolation Forest outlier on (m3/kWh, kWh/hour, duration, start hour)
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache

import numpy as np
from sinchai_devices.physics import PumpModel, default_pump
from sinchai_schemas import constants as C

from .ledger import Receipt

DAY_TOTAL_H = 6.0  # a machine receipt longer than this is the total of a day
ROUNDING_H = 2 / 60  # times are kept to the minute
TWILIGHT = timedelta(minutes=20)


@dataclass
class Finding:
    receipt_id: str | None
    rule: str
    severity: str
    detail: str


def max_m3_per_kwh(pump: PumpModel) -> float:
    p = np.linspace(pump.p_cutoff_kw + 0.05, pump.rated_kw, 200)
    return float(np.max(pump.flow_for_power(p) / p))


@lru_cache(maxsize=4000)
def sun_times(d: date) -> tuple[datetime, datetime]:
    """Sunrise and sunset at the site in Indian time (within a few minutes; NOAA's short formula)."""
    g = 2 * math.pi / 365 * (d.timetuple().tm_yday - 1)
    eq_min = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
           - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    lat = math.radians(C.get("site_lat"))
    ha = math.degrees(math.acos(math.cos(math.radians(90.833)) / (math.cos(lat) * math.cos(dec)) - math.tan(lat) * math.tan(dec)))
    noon = datetime(d.year, d.month, d.day) + timedelta(minutes=720 - 4 * C.get("site_lon") - eq_min + 330)
    return noon - timedelta(minutes=4 * ha), noon + timedelta(minutes=4 * ha)


def _limits_kw(pump: PumpModel) -> dict[str, float]:
    return {"water": pump.rated_kw, "mill": C.get("mill_rated_kw"), "chaff": C.get("chaff_cutter_kw"), "battery": C.get("pv_kwp")}


def rules(receipts: list[Receipt], pump: PumpModel | None = None) -> list[Finding]:
    """The rules that look at receipts alone. Fast enough to run with every check of the ledger."""
    pump = pump or default_pump()
    per_kwh, per_h, kw = max_m3_per_kwh(pump) * 1.15, pump.q_rated_m3h * 1.15, _limits_kw(pump)
    out: list[Finding] = []
    by_pump: dict[str, list[tuple[datetime, datetime, Receipt]]] = defaultdict(list)
    by_booking: dict[str, Receipt] = {}

    def found(r: Receipt, rule: str, severity: str, detail: str) -> None:
        out.append(Finding(r.receipt_id, rule, severity, detail))

    for r in receipts:
        try:
            a, b = datetime.fromisoformat(r.start), datetime.fromisoformat(r.end)
            hours = (b - a).total_seconds() / 3600
        except (TypeError, ValueError):
            found(r, "R8", "high", f"unreadable time {r.start} to {r.end}")
            continue
        if min(r.m3, r.kwh, r.amount_rs) < 0 or hours < 0:
            found(r, "R8", "high", f"runs backwards: {r.m3} m3, {r.kwh} kWh, Rs {r.amount_rs}, {r.start} to {r.end}")
            continue
        water = r.kind == "water"
        if water and r.kwh > 0.05 and r.m3 / r.kwh > per_kwh:
            found(r, "R1", "high", f"{r.m3 / r.kwh:.1f} m3/kWh exceeds pump limit {per_kwh:.1f}")
        elif water and r.m3 > per_h * (hours + ROUNDING_H):
            found(r, "R1", "high", f"{r.m3:.1f} m3 in {hours * 60:.0f} min; the pump moves at most {per_h * (hours + ROUNDING_H):.1f}")
        if water and r.m3 > 1 and r.kwh < 0.05:
            found(r, "R3", "high", "water recorded with no pump energy")
        if water and r.m3_meter is not None and r.m3_drive is not None and abs(r.m3_meter - r.m3_drive) > 0.2 * max(r.m3_drive, 1.0):
            found(r, "R4", "medium", f"meter {r.m3_meter:.1f} vs drive {r.m3_drive:.1f} m3")
        if r.kind in kw and r.kwh > kw[r.kind] * 1.05 * (hours + ROUNDING_H):
            found(r, "R5", "high", f"{r.kwh:g} kWh in {hours * 60:.0f} min needs {r.kwh / max(hours, ROUNDING_H):.1f} kW; "
                                   f"this machine is rated {kw[r.kind]:g} kW")
        rise, sets = sun_times(a.date())
        if a < rise - TWILIGHT or b > sets + TWILIGHT:
            found(r, "R7", "high", f"solar energy from {r.start[11:16]} to {r.end[11:16]}, but the sun was up from {rise:%H:%M} to {sets:%H:%M}")
        if water or (r.kind in ("mill", "chaff") and hours <= DAY_TOTAL_H):
            by_pump[r.pump_id].append((a, b, r))
        if water and r.booking_id:
            earlier = by_booking.get(r.booking_id)
            if earlier is not None and r.start < earlier.end:
                found(r, "R8", "high", f"booking {r.booking_id} already had water until {earlier.end[11:16]} ({earlier.receipt_id})")
            by_booking[r.booking_id] = r
    for runs in by_pump.values():
        runs.sort(key=lambda x: (x[0], x[1]))
        busy: tuple[datetime, datetime, Receipt] | None = None
        for run in runs:
            if busy is not None and run[0] < busy[1]:
                found(run[2], "R6", "high", f"{run[2].pump_id} was already running until {busy[1]:%H:%M} for {busy[2].receipt_id}")
            if busy is None or run[1] > busy[1]:
                busy = run
    return out


def audit(receipts: list[Receipt], pump_energy_slots: list[tuple[str, float]] | None = None,
          pump: PumpModel | None = None, contamination: float = 0.01) -> list[Finding]:
    out = rules(receipts, pump)
    unreadable = {f.receipt_id for f in out if f.rule == "R8"}
    water = [r for r in receipts if r.kind == "water" and r.receipt_id not in unreadable]
    if pump_energy_slots:
        covered = {(r.start[:13]) for r in water}
        for start, kwh in pump_energy_slots:
            if kwh > 0.2 and start[:13] not in covered:
                out.append(Finding(None, "R2", "medium", f"{kwh:.2f} kWh pump energy at {start} with no booking"))
    if len(water) >= 50:
        from sklearn.ensemble import IsolationForest

        h = [max((datetime.fromisoformat(r.end) - datetime.fromisoformat(r.start)).total_seconds() / 3600, 1e-6) for r in water]
        X = np.array([[r.m3 / max(r.kwh, 1e-3), r.kwh / x, x, datetime.fromisoformat(r.start).hour] for r, x in zip(water, h, strict=True)])
        iso = IsolationForest(n_estimators=200, contamination=contamination, random_state=0).fit(X)
        for r, f in zip(water, iso.predict(X), strict=True):
            if f == -1:
                out.append(Finding(r.receipt_id, "S1", "low", "statistical outlier among receipts"))
    return out
