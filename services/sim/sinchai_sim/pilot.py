"""What the first pump should show in its first season, written down before anybody goes there.

From the same simulated village-years as the proof: 1 March to 31 May, the busiest months for a seller of solar water. For
each number the low and high tenth of all village-years become the band. A reading outside its band means
that the simulation is wrong about this village, and the plan says in advance what we do then.

The second question is how many pumps it takes to show that planning helps, rather than a good village or a sunny spring.
Two designs are tried on the simulated pumps, each with an exact permutation test on the share of waterings finished in time:
half of the pumps planned and half selling by the hour, or every pump changing between the two each fortnight, so that it is
compared with itself.

    python -m sinchai_sim.pilot      # writes reports/pilot.json, a few minutes
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from itertools import combinations, product

import numpy as np

from . import data
from .metrics import FULL

OUT = data.REPORTS / "pilot.json"

START, END = (3, 1), (5, 31)  # month, day
LABEL = "1 March to 31 May"
SETTLE_DAYS = 3  # after a pump changes sides, waterings asked for in these days are left out: old habits, half-finished fields
SHOWN = {
    "pump_h": "Hours the pump runs", "m3": "Water pumped, m³", "requests": "Waterings asked for by farmers", "finished": "Of these, finished in time with solar water",
    "promises_kept": "Promises kept", "mill_kg": "Flour ground, kg", "chaff_h": "Hours of the chaff cutter", "paid_rs": "Farmers pay for water",
}


def season(st, year: int) -> dict:
    """One simulated year, cut to the pilot months."""
    a, b = date(year, *START), date(year, *END)
    days = [d for d in st.daily if a <= d["day"] <= b]
    asked = [p for p in st.done if a <= p.req.day <= b and not p.req.owner]
    kept = [p for p in asked if p.req.id in st.promised]
    full = lambda ps: float(np.mean([p.solar_m3 >= FULL * p.req.gross_m3 for p in ps])) if ps else None  # noqa: E731
    fortnights: dict[int, list[int]] = {}
    for p in asked:
        fortnight, day = divmod((p.req.day - a).days, 14)
        if day < SETTLE_DAYS:
            continue
        n = fortnights.setdefault(fortnight, [0, 0])
        n[0] += p.solar_m3 >= FULL * p.req.gross_m3
        n[1] += 1
    total = lambda k, m=None: float(sum(d.get(k, 0.0) for d in days if m in (None, d["day"].month)))  # noqa: E731
    return {"pump_h": total("pump_h"), "m3": total("water_m3"), "requests": len(asked), "finished": full(asked), "fortnights": fortnights, "promises_kept": full(kept),
            "mill_kg": total("mill_kg"), "chaff_h": total("chaff_h"),
            "paid_rs": sum(p.paid_rs - p.diesel_m3 * st.cfg.diesel_rs_per_m3 for p in asked),
            **{f"pump_h_{m}": total("pump_h", m) for m in range(START[0], END[0] + 1)}}


def band(values: list[float]) -> dict:
    lo, mid, hi = np.percentile(np.array(values, dtype=float), [10, 50, 90])
    return {"low": round(float(lo), 3), "middle": round(float(mid), 3), "high": round(float(hi), 3)}


def chance_to_see(ours: np.ndarray, theirs: np.ndarray, each: int, draws: int = 600, seed: int = 7) -> float:
    """How often a trial of `each` planned pumps against `each` hourly ones shows the difference at the 5% level."""
    rng = np.random.default_rng(seed)
    groups = np.array(list(combinations(range(2 * each), each)))
    if len(groups) > 4000:
        groups = groups[rng.choice(len(groups), 4000, replace=False)]
    seen = 0
    for _ in range(draws):
        x = np.concatenate([rng.choice(ours, each), rng.choice(theirs, each)])
        first = x[groups].mean(axis=1)
        diff = first - (x.sum() - x[groups].sum(axis=1)) / each
        real = x[:each].mean() - x[each:].mean()
        seen += float(np.mean(diff >= real - 1e-12)) <= 0.05
    return seen / draws


def chance_with_itself(pairs: list[tuple[dict, dict]], pumps: int, draws: int = 600, seed: int = 7) -> float:
    """The same question when every pump changes sides each fortnight and a coin decides which side it begins on.
    `pairs`: for each village-year the fortnights [finished, asked] when planned and when sold by the hour."""
    rng = np.random.default_rng(seed)
    signs = np.array(list(product((1, -1), repeat=pumps)))

    def share(counts: dict, side: int) -> float | None:
        mine = [v for k, v in counts.items() if int(k) % 2 == side]
        asked = sum(n for _, n in mine)
        return sum(done for done, _ in mine) / asked if asked else None

    seen = 0
    for _ in range(draws):
        diffs = []
        for i in rng.integers(len(pairs), size=pumps):
            side = int(rng.integers(2))
            ours, theirs = share(pairs[i][0], side), share(pairs[i][1], 1 - side)
            diffs.append(0.0 if ours is None or theirs is None else ours - theirs)
        d = np.array(diffs)
        seen += float(np.mean((signs * d).mean(axis=1) >= d.mean() - 1e-12)) <= 0.05
    return seen / draws


def report(rows: list[dict]) -> dict:
    """`rows` are the main runs of the proof, each with its `season`."""
    of = lambda key: [r["season"] for r in rows if r["key"] == key and "season" in r]  # noqa: E731
    ours, hourly = of("D"), of("B")
    keys = [*SHOWN, *(f"pump_h_{m}" for m in range(START[0], END[0] + 1))]
    bands = lambda runs: {k: band([r[k] for r in runs if r[k] is not None]) for k in keys if any(r[k] is not None for r in runs)}  # noqa: E731
    f = lambda runs: np.array([r["finished"] for r in runs])  # noqa: E731
    by = {(r["key"], r["seed"], r["year"]): r["season"]["fortnights"] for r in rows if "season" in r}
    pairs = [(by["D", s, y], by["B", s, y]) for k, s, y in by if k == "D" and ("B", s, y) in by]
    return {
        "generated_by": "make pilot (services/sim/sinchai_sim/pilot.py)", "season": LABEL, "village_years": len(ours),
        "expected": bands(ours), "sold_by_the_hour": bands(hourly),
        "chance_to_see_the_difference": {str(2 * n): round(chance_to_see(f(ours), f(hourly), n), 2) for n in (3, 4, 5, 6, 8, 10)},
        "chance_when_each_pump_changes_sides": {str(n): round(chance_with_itself(pairs, n), 2) for n in (5, 6, 8, 10, 12)},
        "days_left_out_after_a_change": SETTLE_DAYS,
        "test": "one-sided exact permutation test at 5%, on the share of waterings finished in time",
    }


def main() -> None:
    from . import proof as R

    ap = argparse.ArgumentParser()
    ap.add_argument("--villages", type=int, default=14)
    ap.add_argument("--workers", type=int, default=max((os.cpu_count() or 2) - 4, 1))
    a = ap.parse_args()
    tasks = [{"seed": s, "year": y, "policy": k, "season": True} for s in range(a.villages) for y in R.YEARS for k in ("B", "D")]
    rows = R._pool_map(tasks, a.workers)
    saved = {(r["key"], r["seed"], r["year"]): r for r in json.loads((data.REPORTS / "runs.json").read_text())["rows"][: 14 * len(R.YEARS) * len(R.POLICY_KEYS)]}
    for r in rows:  # the pilot must speak about the very years the proof is made of
        same = saved[(r["key"], r["seed"], r["year"])]
        if abs(same["solar_m3"] - r["solar_m3"]) > 0.5:
            raise SystemExit(f"{r['key']} {r['seed']} {r['year']} differs from reports/runs.json: run `make proof` first")
    out = report(rows)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
