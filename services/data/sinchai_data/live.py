"""Today's real sky over the pilot site, and how the forecasts of the days before turned out.

All three come from Open-Meteo, without a key:
  * forecast API: today's forecast from ECMWF, GFS and ICON;
  * previous-runs API: what the same three said one day ahead;
  * satellite API: the sunlight that then reached the ground.

`uv run python -m sinchai_data.live` downloads the history that `sinchai_planner.today` is fitted on.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import httpx
import pandas as pd
from sinchai_schemas import constants as C

HISTORY = Path(__file__).resolve().parents[1] / "snapshots" / "day_ahead_history.parquet"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
PREVIOUS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
SATELLITE_URL = "https://satellite-api.open-meteo.com/v1/archive"
MODELS = ("ecmwf_ifs025", "gfs_seamless", "icon_seamless")
TZ = "Asia/Kolkata"
AHEAD = "_previous_day1"  # the run of the day before


def _hours(cl: httpx.Client, url: str, **params: object) -> pd.DataFrame:
    r = cl.get(url, params={"latitude": C.get("site_lat"), "longitude": C.get("site_lon"), "timezone": TZ, **params})
    r.raise_for_status()
    df = pd.DataFrame(r.json()["hourly"])
    df.index = pd.to_datetime(df.pop("time")).dt.tz_localize(TZ)
    return df.apply(pd.to_numeric, errors="coerce")


def client(timeout: float = 120.0) -> httpx.Client:
    return httpx.Client(timeout=timeout, headers={"User-Agent": "sinchaislot-data/0.1"})


def forecast_today(cl: httpx.Client) -> pd.DataFrame:
    """Columns sun_<model> (W/m2) and temp_c, one row per hour of today."""
    df = _hours(cl, FORECAST_URL, hourly="shortwave_radiation,temperature_2m", models=",".join(MODELS), forecast_days=1)
    return _tidy(df, "")


def day_ahead(cl: httpx.Client, start: str, end: str) -> pd.DataFrame:
    df = _hours(cl, PREVIOUS_URL, hourly=f"shortwave_radiation{AHEAD},temperature_2m{AHEAD}", models=",".join(MODELS),
                start_date=start, end_date=end)
    return _tidy(df, AHEAD)


def seen(cl: httpx.Client, start: str, end: str) -> pd.Series:
    """Sunlight measured by satellite, W/m2 per hour."""
    return _hours(cl, SATELLITE_URL, hourly="shortwave_radiation", models="satellite_radiation_seamless",
                  start_date=start, end_date=end)["shortwave_radiation"].rename("seen")


def _tidy(df: pd.DataFrame, suffix: str) -> pd.DataFrame:
    out = pd.DataFrame({f"sun_{m}": df[f"shortwave_radiation{suffix}_{m}"] for m in MODELS})
    out["temp_c"] = df[[f"temperature_2m{suffix}_{m}" for m in MODELS]].mean(axis=1)
    return out


def download(start: str, end: str) -> pd.DataFrame:
    parts = []
    with client() as cl:
        for m in pd.date_range(start, end, freq="MS"):
            a, b = m.strftime("%Y-%m-%d"), min(m + pd.offsets.MonthEnd(0), pd.Timestamp(end)).strftime("%Y-%m-%d")
            for attempt in range(4):
                try:
                    parts.append(day_ahead(cl, a, b).join(seen(cl, a, b)))
                    break
                except httpx.HTTPError:
                    if attempt == 3:
                        raise
                    time.sleep(5 * (attempt + 1))
            print(f"{m:%Y-%m}: {len(parts[-1])} hours", flush=True)
    return pd.concat(parts).sort_index()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-11-30")
    a = ap.parse_args()
    download(a.start, a.end).to_parquet(HISTORY)


if __name__ == "__main__":
    main()
