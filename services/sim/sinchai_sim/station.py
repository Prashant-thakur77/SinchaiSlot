"""Does the comparison survive the weather of a real station?

Our weather comes from a satellite product. The university observatory at Pusa, in the block where we would start, measured less thirst
in the air: 3.50 mm a day over 2017-18, by the same Penman-Monteith formula. One year of one station is a test and no correction, so the
published results stay as they are. Here every month is brought to the level of Pusa, the share of waterings bought at the pump is
fitted again to the seven logged pumps, and the ways to share a pump are run again.

    python -m sinchai_sim.station        # writes reports/station.json
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import data, field, proof

SOURCE = "https://doi.org/10.21921/jas.v8i2.7299"  # Table 2, last column; the monthly means of 2017-18
PUSA_MM_A_DAY = {1: 1.26, 2: 2.34, 3: 3.65, 4: 4.65, 5: 5.49, 6: 5.45, 7: 3.58, 8: 4.90, 9: 3.09, 10: 3.49, 11: 2.47, 12: 1.61}
SAME_YEAR = slice("2017-06", "2018-05")
WAYS = ("B+loads", "C+loads", "N", "D")  # by the hour, the queue, the notebook, ours
SHOWN = ("full_service_share", "no_solar_share", "buyers_solar_m3", "diesel_l_avoided", "owner_cash_rs")
_OURS = data.daily_weather


def at_pusa():
    """Our weather with the monthly level of the station: the days keep their pattern."""
    d = _OURS().copy()
    same = d.loc[SAME_YEAR, "et0"]
    own = same.groupby(same.index.month).mean()
    d["et0"] = d["et0"] * np.array([PUSA_MM_A_DAY[m] / own[m] for m in d.index.month])
    return d


def _use(weather) -> None:
    data.daily_weather = lambda: weather
    field._SEASONS.clear()


def _start(pusa: bool) -> None:
    """Each worker process begins with the weather of its run."""
    if pusa:
        _use(at_pusa())


def _one(task: dict) -> dict:
    m = proof.run_one(task)
    return {"policy": task["policy"], **{k: m[k] for k in SHOWN}}


def run(villages: int = 7, workers: int = 6) -> dict:
    out: dict = {}
    for name, pusa in (("published", False), ("pusa", True)):
        if pusa:
            _use(at_pusa())
        fit = field.check(draws=2)
        share = fit["fitted"]["share_of_irrigations_bought_here"]
        tasks = [{"seed": s, "year": y, "policy": k, "share": share} for s in range(villages) for y in proof.YEARS for k in WAYS]
        with ProcessPoolExecutor(max_workers=workers, initializer=_start, initargs=(pusa,)) as pool:
            rows = list(pool.map(_one, tasks))
        d = data.daily_weather()
        years = d.loc[str(proof.YEARS[0]) : str(proof.YEARS[-1]), "et0"]
        out[name] = {"et0_mm_a_year": round(float(years.sum()) / len(proof.YEARS)), "share_bought_here": share,
                     "correlation_of_hours": fit["predicted"]["correlation_of_hours_across_pumps"],
                     "ways": {k: {m: round(float(np.median([r[m] for r in rows if r["policy"] == k])), 4) for m in SHOWN} for k in WAYS}}
    return {"generated_by": "python -m sinchai_sim.station", "station": "Observatory of the agricultural university at Pusa, Samastipur, 2017-18", "source": SOURCE,
            "station_mm_a_day": round(float(np.mean(list(PUSA_MM_A_DAY.values()))), 2), "runs_per_way": villages * len(proof.YEARS), **out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--villages", type=int, default=7)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    r = run(a.villages, a.workers)
    (data.REPORTS / "station.json").write_text(json.dumps(r, indent=1) + "\n")
    print(json.dumps({k: r[k] for k in ("published", "pusa")}, indent=1))


if __name__ == "__main__":
    main()
