"""When cloud comes while a field has its water, the farmer hears a new end. How often is that end too early?

On every day of 2022 and 2023 on which the planner's own rule saw a cloud, three sizes of field are watered to the end with the real
sun, and the end is compared with the one we would have told. 2024 and 2025 are not looked at.

    python -m sinchai_sim.cloud_margin      # writes reports/cloud_margin.json, a few seconds
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sinchai_devices.physics import default_pump
from sinchai_planner import nowcast
from sinchai_planner.forecast import TRAIN_YEARS
from sinchai_schemas import constants as C

from . import data
from . import engine as E

STEP_H, FIRST_H, LAST_H = 0.5, 8, 17
LEFT_M3 = (12, 24, 36)  # what the field still needs when the cloud comes: a half hour to three hours of water


def _half_hours(hourly: np.ndarray) -> np.ndarray:
    hours = np.array(E.SLOT_HOURS) + 1.0
    return np.clip(np.interp(np.arange(6, 18, STEP_H) + STEP_H / 2, hours, hourly, left=0.0, right=0.0), 0, None)


def _end(water: np.ndarray, first: int, m3: float) -> int | None:
    """The half hour in which `m3` is complete, counted from 6:00; None when the day is over before that."""
    total = np.cumsum(water[first:int((LAST_H - 6) / STEP_H)])
    k = int(np.searchsorted(total, m3 - 1e-9))
    return first + k if k < len(total) else None


def measure() -> dict:
    pump, pv, fc = default_pump(), data.pv_actual(), data.tuning_forecast_pv()
    most, days, rows = C.get("pv_kwp"), 0, []
    for d in pd.date_range(f"{TRAIN_YEARS[0]}-01-01", f"{TRAIN_YEARS[-1]}-12-31", freq="D"):
        idx = [pd.Timestamp(f"{d.date()} {h:02d}:30", tz="Asia/Kolkata") for h in E.SLOT_HOURS]
        f = fc.reindex(idx)
        if f["q50"].isna().any():
            continue
        sun = _half_hours(pv.reindex(idx).fillna(0).to_numpy())
        dim, middle = (_half_hours(f[q].to_numpy()) for q in ("q10", "q50"))
        off = next((t for t in range(int((FIRST_H - 6) / STEP_H), 18) if nowcast.left_forecast(sun[t], middle[t])), None)
        if off is None or (r := nowcast.ratio(sun[off], middle[off])) >= 1:
            continue
        days += 1
        real = pump.flow_for_power(sun) * STEP_H
        told = pump.flow_for_power(nowcast.scaled(dim, off, r, STEP_H, most)) * STEP_H
        for m3 in LEFT_M3:
            if (end := _end(told, off + 1, m3)) is not None:
                rows.append((end, _end(real, off + 1, m3)))
    late = lambda more: sum(true is None or true > end + more for end, true in rows) / len(rows)  # noqa: E731
    return {"years": list(TRAIN_YEARS), "days_with_a_cloud": days, "cases": len(rows), "left_m3": list(LEFT_M3),
            "water_ran_past_the_time_told": {"dim forecast": round(late(0), 3), "and half an hour more": round(late(1), 3)}}


if __name__ == "__main__":
    out = {"generated_by": "python -m sinchai_sim.cloud_margin", **measure()}
    (data.REPORTS / "cloud_margin.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
