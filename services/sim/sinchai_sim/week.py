"""The six days after the demo day, for the running village (`python -m sinchai_sim.week` writes reports/week.json).

The demo day is picked by a rule (proof.demo_day); the days after it are simply the next ones on the calendar, with their
real sun and the forecast of the evening before, so nobody chose them either.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd
from sinchai_devices.physics import default_pump

from . import data
from . import engine as E
from . import policies as P
from .data import ROOT

DAYS = 6


def week(first: str, recent_days_m3: list[float]) -> dict:
    """The days after `first` as proof.demo_day writes the day itself; `recent_days_m3` moves on by one real day each time."""
    pv, fc, rain = data.pv_actual(), data.forecast_pv(), data.daily_weather()["rain_mm"]
    pump, slots = default_pump(), E.Config().operator_slots
    recent, out = list(recent_days_m3), []
    for n in range(DAYS + 1):
        d = date.fromisoformat(first) + timedelta(days=n)
        idx = [pd.Timestamp(f"{d} {h:02d}:30", tz="Asia/Kolkata") for h in E.SLOT_HOURS]
        a, f = pv.reindex(idx).fillna(0).to_numpy(), fc.reindex(idx).fillna(0)
        if n:
            out.append({"date": d.isoformat(), "rain_mm": round(float(rain[pd.Timestamp(d)]), 1),
                        "pv_actual_kw": [round(float(x), 3) for x in a],
                        **{f"pv_{q}_kw": [round(float(x), 3) for x in f[q]] for q in ("q10", "q50", "q90")},
                        "recent_days_m3": list(recent)})
        recent = [*recent[1:], round(P.day_water_m3(pump, a, slots), 1)]
    return {"generated_by": "python -m sinchai_sim.week", "after": first,
            "label": "Real sun, and the forecast made the evening before, of the six days after the demo day", "days": out}


def main() -> None:
    demo = json.loads((ROOT / "reports" / "proof.json").read_text())["demo_day"]
    out = week(demo["date"], demo["recent_days_m3"])
    (ROOT / "reports" / "week.json").write_text(json.dumps(out, indent=1) + "\n")
    print("wrote reports/week.json:", ", ".join(f"{d['date'][5:]} {sum(d['pv_actual_kw']):.0f} kWh" for d in out["days"]))


if __name__ == "__main__":
    main()
