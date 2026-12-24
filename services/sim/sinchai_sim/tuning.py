"""How the planner's two rules were chosen: on 2022 and 2023, with forecasts from a model that had not seen the year.

Water in the order of the promises finishes the most fields. The share is 80%: with 80, 90 and 100% the finished fields differ by less than
half a point, and we take the most careful of the three. Without a yes or no one field in a hundred more
is finished, and twice as many end half watered. The comparison everybody sees (sinchai_sim.proof) uses 2024 and
2025, which are not looked at here.

    python -m sinchai_sim.tuning      # writes reports/tuning.json, about ten minutes
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np
from sinchai_planner.forecast import TRAIN_YEARS

from . import data
from . import proof as R

OUT = data.REPORTS / "tuning.json"
SURE = (0.6, 0.7, 0.8, 0.9, 1.0)
CHOICES: list[tuple[str, str, dict | None]] = [
    ("Sold by the hour", "B", None),
    ("Plain queue, same machines", "C+loads", None),
    ("Our promise in a notebook: last week's water, no optimiser", "N", None),
    *((f"Promise {s:.0%} of the expected water, water in the order of the promises", "D", {"sure": s}) for s in SURE),
    ("Promise 80%, water as the plan says hour by hour", "D", {"sure": 0.8, "finish_first": False}),
    ("No yes or no: everybody in the order in which the fields dry out", "D", {"sure": None}),
    ("No yes or no, water as the plan says", "D", {"sure": None, "finish_first": False}),
]
SHOWN = ("full_service_share", "half_watered_share", "no_solar_share", "promises_kept", "solar_m3", "mill_kg")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--villages", type=int, default=7)
    a.add_argument("--workers", type=int, default=max((os.cpu_count() or 2) - 2, 1))
    arg = a.parse_args()
    for y in TRAIN_YEARS:
        R._year_data(y)  # before the workers start, so they share it
    runs = [(name, {"seed": s, "year": y, "policy": key, **({"rules": rules} if rules else {})})
            for name, key, rules in CHOICES for s in range(arg.villages) for y in TRAIN_YEARS]
    rows = R._pool_map([t for _, t in runs], arg.workers)
    (data.REPORTS / "cache" / "tuning_rows.json").write_text(json.dumps(rows, default=str))
    table = []
    for name, _, rules in CHOICES:
        mine = [r for (n, _), r in zip(runs, rows, strict=True) if n == name]
        table.append({"rule": name, "setting": rules, "runs": len(mine),
                      **{k: round(float(np.median([r[k] for r in mine])), 4) for k in SHOWN if mine[0].get(k) is not None}})
    OUT.write_text(json.dumps({"years": list(TRAIN_YEARS), "villages": arg.villages, "kept": {"sure": 0.8, "finish_first": True},
                               "table": table}, indent=1) + "\n")
    for t in table:
        print(f"{t['rule']:<62} finished {t['full_service_share']:.1%}  half {t['half_watered_share']:.1%}  kept {t.get('promises_kept', 0):.1%}")


if __name__ == "__main__":
    main()
