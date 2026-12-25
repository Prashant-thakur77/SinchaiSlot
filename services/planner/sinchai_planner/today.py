"""Today's real sky over Pusa, in cubic metres, and how the forecasts of the last days turned out.

Three weather services each forecast the sunlight. The array and pump models turn each into the water one 5 HP pump could
lift that day. A straight-line fit on 2025, one line per quantile, corrects their average for how far they usually are off:
the low figure is a dim day (one in ten is dimmer), the middle one is as likely too high as too low. Tested on 2026.

`make sky` downloads the history, fits the lines and writes services/data/snapshots/day_water_model.json.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sinchai_devices.physics import default_array, default_pump

from .forecast import physics_features

SNAP = Path(__file__).resolve().parents[2] / "data" / "snapshots"
MODEL = SNAP / "day_water_model.json"
LEVELS = {"low": 0.1, "mid": 0.5, "high": 0.9}
WIND_MS = 2.0
ENOUGH_HOURS = 0.85  # a day counts when at least this share of its daylight hours is there


def _clear(index: pd.DatetimeIndex) -> np.ndarray:
    """Sunlight under a clear sky, for values that are the mean of the hour before the time they carry."""
    return physics_features(index.tz_convert("UTC") - pd.Timedelta(minutes=60))["cs_ghi"].to_numpy()


def _kw(sun: pd.Series, temp_c: pd.Series) -> pd.Series:
    kw = default_array().dc_power_kw(sun.fillna(0.0), temp_c, pd.Series(WIND_MS, index=sun.index))
    return pd.Series(np.asarray(kw), index=sun.index).where(sun.notna())


def hours_to_days(hours: pd.DataFrame) -> pd.DataFrame:
    """Water per day (m3): one column per weather service, `clear` for a cloudless day, `seen` for the satellite's sun."""
    h = hours.copy()
    clear = pd.Series(_clear(h.index), index=h.index)
    if "seen" in h:  # the satellite now and then reports more than the sun can give: that hour is unknown, not bright
        most = clear * 1.15 + 60
        h["seen"] = h["seen"].where(h["seen"] <= most + 250).clip(upper=most)
    temp = h["temp_c"].ffill().bfill().fillna(25.0)
    pump, day = default_pump(), clear > 120
    names = [c for c in h if c.startswith("sun_")] + (["seen"] if "seen" in h else [])
    water = pd.DataFrame({c: pd.Series(pump.flow_for_power(_kw(h[c], temp).fillna(0).to_numpy()), index=h.index).where(h[c].notna())
                          for c in names})
    water["clear"] = pump.flow_for_power(_kw(clear, temp).to_numpy())
    dates = pd.Index([t.date() for t in h.index[day]])
    grouped = water[day].groupby(dates)
    total, count = grouped.sum(), grouped.count()
    need = count["clear"]
    for c in names:
        total[c] = (total[c] * need / count[c].replace(0, np.nan)).where(count[c] >= ENOUGH_HOURS * need)
    return total


def _inputs(days: pd.DataFrame) -> tuple[np.ndarray, pd.Series]:
    s = days[[c for c in days if c.startswith("sun_")]]
    known = s.notna().sum(axis=1) >= 2
    x = np.c_[np.ones(len(days)), s.mean(axis=1), s.max(axis=1) - s.min(axis=1), days["clear"]]
    return x, known


def predict(days: pd.DataFrame, lines: dict[str, list[float]]) -> pd.DataFrame:
    """Low, middle and high water per day; empty for days on which fewer than two services answered."""
    x, known = _inputs(days)
    q = np.sort(np.vstack([x @ np.asarray(lines[k]) for k in LEVELS]), axis=0)
    q = np.clip(q, 0, days["clear"].to_numpy() * 1.12)
    return pd.DataFrame(q.T, columns=list(LEVELS), index=days.index).where(known)


def _line(x: np.ndarray, y: np.ndarray, a: float) -> list[float]:
    """Quantile regression as a linear programme."""
    import highspy

    h = highspy.Highs()
    h.silent()
    inf = highspy.kHighsInf
    b = [h.addVariable(lb=-inf, ub=inf) for _ in range(x.shape[1])]
    over, under = [h.addVariable(lb=0) for _ in y], [h.addVariable(lb=0) for _ in y]
    for i, row in enumerate(x):
        h.addConstr(sum(float(v) * c for v, c in zip(row, b, strict=True)) + over[i] - under[i] == float(y[i]))
    h.minimize(sum(a * o + (1 - a) * u for o, u in zip(over, under, strict=True)))
    values = h.getSolution().col_value
    return [round(float(values[c.index]), 5) for c in b]


def score(days: pd.DataFrame, lines: dict[str, list[float]]) -> dict:
    """How the forecasts did on days whose sun is known. `yesterday` is the plain guess: the same water as the day before."""
    p = predict(days, lines)
    before = days["seen"].shift(1).where(pd.Series(days.index, index=days.index).diff() == pd.Timedelta(days=1))
    ok = p["mid"].notna() & days["seen"].notna()
    p, seen, before = p[ok], days.loc[ok, "seen"], before[ok]
    both = before.notna()
    return {"days": int(ok.sum()), "of_days": len(ok),
            "at_least_low": round(float((seen >= p["low"]).mean()), 3),
            "inside": round(float(((seen >= p["low"]) & (seen <= p["high"])).mean()), 3),
            "off_by_m3": round(float((p["mid"] - seen)[both].abs().mean()), 1),
            "yesterday_off_by_m3": round(float((before - seen)[both].abs().mean()), 1)}


def gaps(days: pd.DataFrame) -> str:
    """The months in which the satellite record misses most days, in words: "May to August"."""
    missing = days["seen"].isna().groupby([d.month for d in days.index]).mean()
    months = [m for m, share in missing.items() if share > 0.5]
    if not months:
        return ""
    first, last = (date(2000, m, 1).strftime("%B") for m in (months[0], months[-1]))
    return first if first == last else f"{first} to {last}"


def fit(history: pd.DataFrame, until: date = date(2025, 12, 31)) -> dict:
    days = hours_to_days(history)
    train = days[[d <= until for d in days.index]]
    test = days[[d > until for d in days.index]]
    x, known = _inputs(train)
    ok = (known & train["seen"].notna()).to_numpy()
    y = train["seen"].to_numpy()
    lines = {k: _line(x[ok], y[ok], a) for k, a in LEVELS.items()}
    return {"generated_by": "make sky (sinchai_planner.today)",
            "inputs": ["constant", "mean of the three services", "their spread", "clear-sky water"], "lines": lines,
            "fitted_on": {"from": str(train.index[ok][0]), "to": str(until), "days": int(ok.sum())},
            "test": {"from": str(test.index[0]), "to": str(test.index[-1]), **score(test, lines), "gaps": gaps(test)}}


def report(ahead: pd.DataFrame, today: pd.DataFrame, model: dict) -> dict:
    """What the site shows: today, and the forecasts made the evening before against the sun that came."""
    pump = default_pump()
    services = [c for c in today if c.startswith("sun_")]
    temp = today["temp_c"].ffill().bfill().fillna(25.0)
    kw = pd.DataFrame({c: _kw(today[c], temp) for c in services})
    shown = [t for t in today.index if 6 <= t.hour <= 18]
    day = hours_to_days(today)
    now = predict(day, model["lines"]).iloc[0]
    if now.isna().any():
        raise ValueError("fewer than two weather services answered for today")
    flow = pump.flow_for_power(kw.mean(axis=1).fillna(0).to_numpy())
    good = [t for t, q in zip(today.index, flow, strict=True) if q >= 0.5 * pump.q_rated_m3h]

    past = hours_to_days(ahead)
    p = predict(past, model["lines"])
    days = [{"date": str(d), "low": round(p.at[d, "low"]), "mid": round(p.at[d, "mid"]), "high": round(p.at[d, "high"]),
             "seen": None if pd.isna(past.at[d, "seen"]) else round(past.at[d, "seen"])}
            for d in past.index if pd.notna(p.at[d, "mid"])]
    known = [x for x in days if x["seen"] is not None]
    return {
        "date": str(day.index[0]), "clear_m3": round(day["clear"].iloc[0]),
        "water": {k: round(now[k]) for k in LEVELS},
        "good_hours": [f"{good[0].hour - 1:02d}:00", f"{good[-1].hour:02d}:00"] if good else None,  # a value is its past hour
        "hours": [f"{t.hour:02d}:00" for t in shown],
        "kw": {"low": kw.min(axis=1)[shown].fillna(0).round(2).tolist(), "mid": kw.mean(axis=1)[shown].fillna(0).round(2).tolist(),
               "high": kw.max(axis=1)[shown].fillna(0).round(2).tolist()},
        "days": days, "days_known": len(known), "at_least_low": sum(x["seen"] >= x["low"] for x in known),
        "score": score(past, model["lines"]) if known else None, "test": model["test"], "fitted_on": model["fitted_on"],
    }


def main() -> None:
    from sinchai_data import live

    if not live.HISTORY.exists():
        live.download("2025-01-01", "2026-11-30").to_parquet(live.HISTORY)
    out = fit(pd.read_parquet(live.HISTORY))
    MODEL.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
