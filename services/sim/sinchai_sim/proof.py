"""`make proof`: regenerate reports/proof.json and every figure from real data.

Steps
  1. Forecast backtest on held-out 2024-2025 (pinball loss vs persistence and climatology).
  2. Fourteen villages, two for each of the seven real pumps in sinchai_sim.field, x 2 held-out weather years x every
     way of running the pump (policies A-D and ablations).
  3. Sweeps: what happens when an assumption is wrong. Some need the year run again; prices are arithmetic on the runs.
  4. What did not work, written from the numbers.
  5. Demo-day extract (a real held-out day where cloud cut the afternoon) for the UI.
Every number in README, deck, video and UI is copied from the files this script writes.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import yaml
from sinchai_devices.physics import default_pump
from sinchai_planner import nowcast
from sinchai_planner.forecast import TRAIN_YEARS
from sinchai_schemas import constants as C

from . import data, field
from . import engine as E
from . import metrics as M
from . import policies as P
from .numbers import narrate

YEARS = (2024, 2025)
POLICY_KEYS = ["A", "B", "B+loads", "C", "C+loads", "N", "D", "D-water-only", "D-no-promise", "D-persistence", "D-oracle", "D-noisy"]
SMALL_PUMP = {"winter_ha": C.get("solar_didi_ha_per_pump"), "summer_ha": C.get("solar_didi_ha_per_pump"),
              "winter_buyers": C.get("solar_didi_farmers_per_pump"), "summer_buyers": C.get("solar_didi_farmers_per_pump")}


def make_policy(key: str, seed: int) -> E.Policy:
    return {
        "A": lambda: P.OwnerOnly(),
        "B": lambda: P.Chakhaji(),
        "B+loads": lambda: P.ChakhajiPlusLoads(),
        "C": lambda: P.MeteredQueue(),
        "C+loads": lambda: P.MeteredQueuePlusLoads(),
        "N": lambda: P.Notebook(),
        "D": lambda: P.SinchaiSlot(),
        "D-water-only": lambda: P.SinchaiSlot(loads=frozenset()),
        "D-no-promise": lambda: P.SinchaiSlot(sure=None),
        "D-persistence": lambda: P.SinchaiSlot("persistence"),
        "D-oracle": lambda: P.SinchaiSlot("oracle"),
        "D-noisy": lambda: P.SinchaiSlot("noisy", noise_sd=0.35, seed=seed),
    }[key]()


_YD: dict[int, E.YearData] = {}


def _year_data(year: int) -> E.YearData:
    if year not in _YD:
        fc = data.forecast_pv() if year in YEARS else data.tuning_forecast_pv()
        _YD[year] = E.build_year_data(data.pv_actual(), fc, date(year, 1, 1), date(year, 12, 31))
    return _YD[year]


def run_one(task: dict) -> dict:
    from sinchai_jal.budget import WaterBudget

    seed, year, key = task["seed"], task["year"], task["policy"]
    cfg = replace(E.Config(), **task.get("cfg", {}))
    vil = field.field_village(seed, (year - 1, year), SMALL_PUMP if task.get("small_pump") else None)
    reqs = field.field_demand(vil, data.daily_weather(), date(year, 1, 1), date(year, 12, 31),
                              share=task.get("share"), lost=task.get("lost", 0.0), window=task.get("window"))
    pol = make_policy(key, seed)
    if "noise_sd" in task:
        pol = P.SinchaiSlot("noisy", noise_sd=task["noise_sd"], seed=seed)
    if "rules" in task:
        pol = P.SinchaiSlot(**task["rules"])
    budget = None
    if key.startswith(("D", "N")) and not task.get("no_limit"):
        # What the same plots drew in the year before we came. The figure stays: a limit that follows last year would climb.
        joined = min(YEARS if year in YEARS else TRAIN_YEARS)
        before = field.field_village(seed, (joined - 2, joined - 1), SMALL_PUMP if task.get("small_pump") else None)
        budget = WaterBudget.for_cluster(vil.area_ha, task.get("block"), drawn_before=field.drawn_by_season(
            before, data.daily_weather(), joined - 1, task.get("share")))
    t0 = time.perf_counter()
    state = E.run_year(pol, vil, reqs, _year_data(year), cfg, budget=budget)
    m = M.year_metrics(state, pol.name)
    m.update({"seed": seed, "year": year, "key": key, "runtime_s": round(time.perf_counter() - t0, 1)})
    if task.get("season"):
        from .pilot import season
        m["season"] = season(state, year)
    if task.get("weekly"):
        w = M.weekly_series(state)
        m["weekly"] = {"week": [d.strftime("%Y-%m-%d") for d in w.index],
                       **{k: w[k].round(1).tolist() for k in ("pv_kwh", "useful_kwh", "pump_kwh", "water_m3")}}
    return m


def _pool_map(tasks: list[dict], workers: int) -> list[dict]:
    if workers <= 1:
        return [run_one(t) for t in tasks]
    # Heaviest tasks first for better packing.
    order = sorted(range(len(tasks)), key=lambda i: 0 if tasks[i]["policy"].startswith("D") else 1)
    out: list[dict] = [None] * len(tasks)  # type: ignore[list-item]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for n, (i, r) in enumerate(zip(order, ex.map(run_one, [tasks[i] for i in order], chunksize=1), strict=True), 1):
            out[i] = r
            if n % 40 == 0:
                print(f"  {n} of {len(tasks)} years done", flush=True)
    return out


SKIP = {"seed", "year", "runtime_s"}


def per_hectare(rows: list[dict]) -> None:
    """Villages differ in size, so diesel is also given per hectare of each run before the middle run is taken."""
    cfg = E.Config()
    for r in rows:
        litres = M.farmers_diesel_l(r["buyers_solar_m3"], cfg)
        r["diesel_l_avoided"], r["co2_kg_avoided"] = round(litres, 1), round(litres * cfg.co2_per_l, 1)
        r["diesel_l_avoided_per_ha"] = round(r["diesel_l_avoided"] / r["area_ha"], 2)


def bands(rows: list[dict]) -> dict:
    """P10, P50 and P90 of every number a year of simulation gives."""
    out = {}
    for k in rows[0]:
        v = [r[k] for r in rows if isinstance(r.get(k), (int, float)) and not isinstance(r[k], bool)]
        if v and k not in SKIP:
            lo, mid, hi = np.percentile(np.array(v, dtype=float), [10, 50, 90])
            out[k] = {"p10": round(float(lo), 4), "p50": round(float(mid), 4), "p90": round(float(hi), 4), "n": len(v)}
    return out


def paired(rows: list[dict], a: str, b: str, key: str, relative: bool = True) -> dict:
    """Policy a against b on the same village and year: the change in `key`, as a share of b or as a difference."""
    idx = {(r["seed"], r["year"], r["key"]): r for r in rows}
    g = []
    for (s, y, k), r in idx.items():
        o = idx.get((s, y, b))
        if k == a and o is not None and (o[key] or not relative):
            g.append(r[key] / o[key] - 1 if relative else r[key] - o[key])
    lo, mid, hi = np.percentile(np.array(g), [10, 50, 90])
    return {"p10": round(float(lo), 4), "p50": round(float(mid), 4), "p90": round(float(hi), 4), "n": len(g),
            "better_in": sum(1 for x in g if x > 0)}


# ---------------------------------------------------------------------------
# Money: prices do not change what the pump does, so they are applied to the finished runs
# ---------------------------------------------------------------------------

def bill_of_materials() -> dict:
    """What an owner buys. `first`: step one, beside the controller that is on the wall already; `stays_rs` of it is used again in the
    full kit, so step two costs that much less."""
    folder = data.ROOT / "docs" / "schneider"
    bom, start = (yaml.safe_load((folder / f"{name}.yaml").read_text()) for name in ("bom", "first_kit"))
    total = lambda b, *kind: sum(p["qty"] * p["rs"] for p in b["parts"] if p["kind"] in kind)  # noqa: E731
    net, tax = total(bom, "listed", "allowance"), 1 + bom["gst"]
    beside = {x["item"]: round(x["rs"] * (tax if x["gst"] else 1)) for x in bom["beside_the_kit"]}
    kit, machines = round(net * tax), beside["mill"] + beside["cutter"]
    first, stays = round(total(start, "listed", "allowance") * tax), round(sum(p["qty"] * p["rs"] for p in start["parts"] if p["stays"]) * tax)
    return {"parts": bom["parts"], "gst": bom["gst"], "listed_rs": round(total(bom, "listed")),
            "allowance_rs": round(total(bom, "allowance")), "total_rs": kit, "beside_the_kit": bom["beside_the_kit"],
            "machines_rs": machines, "pipe_rs": beside["pipe"], "everything_rs": kit + machines + beside["pipe"],
            "first": {"parts": start["parts"], "total_rs": first, "stays_rs": stays, "listed_rs": round(total(start, "listed")),
                      "allowance_rs": round(total(start, "allowance")),
                      "notebook_rs": round(sum(p["qty"] * p["rs"] for p in start["notebook"]) * tax)},
            "step_two_rs": kit - stays + machines}


def loan_a_year(rs: float) -> float:
    """What a loan for this sum takes from the owner each year."""
    rate, years = C.get("loan_rate"), C.get("loan_years")
    return rs * rate / (1 - (1 + rate) ** -years)


def cash_at(r: dict, tariff: float | None = None, mill_rs: float | None = None, machines: bool = True, hired: bool = False, way: str = "D") -> float:
    """The owner's cash in one simulated year at other prices. `way`: only ours pays our fee."""
    cfg = E.Config()
    water = r["buyers_solar_m3"] * (tariff if tariff is not None else cfg.tariff_d)
    mach = r["mill_kg"] * (mill_rs if mill_rs is not None else cfg.mill_rs_per_kg) + r["revenue_chaff_rs"] if machines else 0.0
    return M.owner_cash(way, water, mach, r["pump_h"], hired)


def money(rows: list[dict], bom: dict, small: list[dict]) -> dict:
    """What farmer and owner get, against the two ways a pump is run today, at the prices that matter. `small`: our runs of
    the small group (SMALL_PUMP)."""
    med = lambda f, k="D": float(np.median([f(r) for r in rows if r["key"] == k]))  # noqa: E731
    hourly = med(lambda r: r["owner_cash_rs"], "B")
    hourly_m3 = med(lambda r: r["farmer_rs_per_m3_solar"], "B")
    per_h, lph = C.get("diesel_water_rs_per_hour"), C.get("diesel_l_per_hour_5hp")
    kit, all_of_it = bom["total_rs"], bom["everything_rs"]
    tariffs = []
    for t in (3.0, 3.5, 4.0):
        cash = med(lambda r, t=t: cash_at(r, t))
        tariffs.append({"tariff": t, "cheaper_than_diesel": round(1 - t / (per_h / C.get("diesel_pump_flow_m3h")), 3),
                        "cheaper_than_hourly_solar": round(1 - t / hourly_m3, 3), "owner_cash_rs": round(cash),
                        "vs_hourly_seller_rs": round(cash - hourly), "everything_paid_back_years": round(all_of_it / cash, 1)})
    same = [t for t in np.arange(2.5, 5.01, 0.05) if med(lambda r, t=t: cash_at(r, t)) >= hourly]
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    diesel = [{"flow_m3h": q, "rs_per_hour": h, "rs_per_m3": round(h / q, 2), "cheaper": round(1 - tariff / (h / q), 3),
               "litres_avoided": round(med(lambda r, q=q: r["buyers_solar_m3"] / q * lph))}
              for q in (15, 20, 25, 30) for h in (per_h, C.get("diesel_water_rs_per_hour_2021"))]
    mill = [{"rs_per_kg": m, "owner_cash_rs": round(med(lambda r, m=m: cash_at(r, mill_rs=m)))} for m in (1.0, 2.0, 2.7)]
    water_only = med(lambda r: cash_at(r, machines=False))
    now = next(t["owner_cash_rs"] for t in tariffs if t["tariff"] == tariff)
    save = med(lambda r: r["farmers_save_rs"])
    row = lambda key, what, rs, cash: {"key": key, "what": what, "rs": rs, "cash_rs": round(cash),  # noqa: E731
                                       "years": round(rs / cash, 1) if cash > 0 else None,
                                       "after_loan_rs": round(cash - loan_a_year(rs))}
    hired = med(lambda r: cash_at(r, hired=True))
    first, laid = bom["first"]["total_rs"], kit + bom["machines_rs"]
    group = f"{SMALL_PUMP['summer_ha']:g} ha and {SMALL_PUMP['summer_buyers']} farmers"
    of_small = lambda **how: float(np.median([cash_at(r, **how) for r in small]))  # noqa: E731
    buy = [row("first", "Step one where the pipe is laid, water only", first, water_only),
           row("first_hired", "The same, for a group that pays an operator a quarter of the sales", first,
               med(lambda r: cash_at(r, machines=False, hired=True))),
           row("first_piped", "Step one and 300 m of buried pipe", first + bom["pipe_rs"], water_only)]
    if small:
        buy.append(row("first_small", f"Step one for a small group, {group}, pipe laid", first, of_small(machines=False)))
    if any(r["key"] == "N" for r in rows):
        buy.insert(0, row("notebook", "Before any kit: a water meter, a phone and a notebook, pipe laid", bom["first"]["notebook_rs"],
                          med(lambda r: cash_at(r, machines=False, way="N"), "N")))
    buy += [row("laid", "Both steps at once: full kit, mill and cutter, pipe laid", laid, now),
            row("piped", "The same, and 300 m of buried pipe", all_of_it, now),
            row("hired", "The same with the pipe, for a group that pays an operator", all_of_it, hired),
            row("together", "The same group, counting also what its farmers save on water", all_of_it, hired + save),
            row("step_two", "Step two alone: what it costs and brings on top of step one", bom["step_two_rs"], now - water_only)]
    if small:
        buy.append(row("small", f"Both steps for a small group, {group}, pipe laid", laid, of_small()))
    # What an owner or a group can do with a pump that has its pipe, water only. The per-m3 ways also at the price the hourly seller gets on average.
    at_hourly = round(hourly_m3, 2)
    choice = lambda key, what, k, rs, t, way: {"key": key, "what": what, "price_rs_per_m3": t, "kit_rs": rs, "finished": round(med(lambda r: r["full_service_share"], k), 4),  # noqa: E731
                                               "owner_cash_rs": round(med(lambda r: cash_at(r, t, machines=False, way=way), k)),
                                               "group_cash_rs": round(med(lambda r: cash_at(r, t, machines=False, hired=True, way=way), k)),
                                               "farmers_save_rs": round(med(lambda r: r["farmers_save_rs"] - (t - tariff) * r["buyers_solar_m3"], k))}
    choices = [{"key": "hourly", "what": "Sell by the hour", "price_rs_per_m3": at_hourly, "kit_rs": 0, "finished": round(med(lambda r: r["full_service_share"], "B"), 4),
                "owner_cash_rs": round(hourly), "group_cash_rs": round(med(lambda r: r["hired_operator_cash_rs"], "B")), "farmers_save_rs": round(med(lambda r: r["farmers_save_rs"], "B"))}]
    for k, way, key, what, rs in (("N", "N", "notebook", "Our three rules, in a notebook", bom["first"]["notebook_rs"]), ("D", "D", "step_one", "Step one: the rules, the phone and our box", first)):
        if any(r["key"] == k for r in rows):
            choices += [choice(key, what, k, rs, tariff, way), choice(f"{key}_at_hourly_price", what, k, rs, at_hourly, way)]
    same_water = [t for t in np.arange(2.5, 7.01, 0.05) if med(lambda r, t=t: cash_at(r, t, machines=False)) >= hourly]
    return {"kit_rs": kit, "payback": buy, "extra_over_hourly_rs": round(now - hourly), "hourly_with_pipe_years": round(bom["pipe_rs"] / hourly, 1),
            "queue_cash_rs": round(med(lambda r: r["owner_cash_rs"], "C+loads")) if any(r["key"] == "C+loads" for r in rows) else None, "tariffs": tariffs, "tariff_that_equals_hourly_selling": round(float(same[0]), 2) if same else None,
            "water_only_tariff_that_equals_hourly_selling": round(float(same_water[0]), 2) if same_water else None, "choices": choices,
            "hourly_seller_cash_rs": round(hourly), "diesel": diesel, "mill_price": mill,
            "no_machine_owner_cash_rs": round(water_only), "loan": {"rate": C.get("loan_rate"), "years": C.get("loan_years")}}


# ---------------------------------------------------------------------------
# Sweeps that need the year run again
# ---------------------------------------------------------------------------

SWEEPS: dict[str, tuple[list[str], list[tuple[str, dict]]]] = {
    "grain": (["D"], [(f"{v} kg a day at the mill", {"cfg": {"mill_kg_per_day": v}}) for v in (15, 85)]),
    "packs": (["D"], [("6 battery packs a day, charger and packs not counted", {"cfg": {"packs_per_day": 6}})]),
    "days_out_of_service": (["B", "D"], [(f"works {a:.0%} of days", {"cfg": {"availability": a}}) for a in (0.9, 0.8)]),
    "buyers_lost_to_the_grid": (["B", "D"], [(f"{x:.0%} of buyers gone", {"lost": x}) for x in (0.25, 0.5, 0.75)]),
    "more_demand": (["B", "C+loads", "N", "D"], [("half of all waterings asked for at our pump", {"share": 0.5}),
                                                 ("every watering asked for at our pump", {"share": 1.0})]),
    "wait": (["B", "C+loads", "D"], [(f"farmers can wait {d} days", {"window": d}) for d in (5, 7)]),
    "any_flow": (["B"], [("water sold by the hour at any flow", {"cfg": {"hourly_min_flow": 0.0}})]),
    "small_pump": (["A", "B", "C+loads", "N", "D"], [("3 ha and 17 farmers", {"small_pump": True}),
                                                     ("3 ha and 17 farmers on a 3 HP pump", {"small_pump": True, "cfg": {"pump_share": 0.6}})]),
    "small_pump_no_limit": (["D"], [("3 ha and 17 farmers, without the limit on groundwater", {"small_pump": True, "no_limit": True})]),
    "moving": (["B", "C+loads", "N", "D"], [(f"{m} minutes to carry the pipe to the next field", {"cfg": {"moving_min": m}}) for m in (10, 20)]),
    "stressed_block": (["D"], [("semi-critical block, no more than last year", {"block": "Semi-critical"}),
                               ("critical block, where we do not start", {"block": "Critical"})]),
    "slow_start": (["D"], [("70% of the buyers", {"lost": 0.3}), ("half of the buyers", {"lost": 0.5})]),
    "worse_forecast": (["D"], [(f"forecast error {v}", {"noise_sd": v}) for v in (0.2, 0.6)]),
}
SWEEP_KEYS = ["solar_share_used", "solar_m3", "full_service_share", "no_solar_share", "owner_cash_rs", "diesel_l_avoided",
              "abstraction_mm", "solar_abstraction_mm", "budget_bound_days", "promises_kept", "revenue_mill_rs",
              "revenue_battery_rs", "farmer_rs_per_m3_solar"]


def sweep_tasks(villages: int) -> list[dict]:
    out = []
    base = {"base": (["A", "B", "C+loads", "D"], [("as published", {})])}
    for name, (keys, points) in {**base, **SWEEPS}.items():
        for label, setting in points:
            out += [{"seed": s, "year": YEARS[0], "policy": k, "sweep": name, "point": label, **setting}
                    for s in range(villages) for k in keys]
    return out


def sweep_table(tasks: list[dict], rows: list[dict]) -> dict:
    out: dict[str, list[dict]] = {}
    seen = []
    for t in tasks:
        key = (t["sweep"], t["point"], t["policy"])
        if key in seen:
            continue
        seen.append(key)
        got = [r for u, r in zip(tasks, rows, strict=True) if (u["sweep"], u["point"], u["policy"]) == key]
        med = {k: round(float(np.median([r[k] for r in got if r.get(k) is not None])), 4)
               for k in SWEEP_KEYS if any(r.get(k) is not None for r in got)}
        out.setdefault(t["sweep"], []).append({"point": t["point"], "policy": t["policy"], **med})
    return out


GROUPS = {"grain": "Grain", "packs": "Battery charging", "days_out_of_service": "Breakdowns", "buyers_lost_to_the_grid": "Farm power arrives",
          "wait": "More patience", "more_demand": "More demand", "stressed_block": "Groundwater under stress",
          "moving": "Moving the pipe", "worse_forecast": "Worse forecast"}


def what_if(tasks: list[dict], rows: list[dict], policies: dict, cash: dict) -> list[dict]:
    """One assumption changed at a time. The change is measured village by village and applied to the published figures,
    so this table and the headline always start from the same place. Rupees and sun are applied as a difference; finished
    fields as the change in what is left unfinished, so that no row can pass 100%. The small group is another place and not
    another assumption: it stands in `by_size`."""
    head = {k: policies["D"][k]["p50"] for k in ("owner_cash_rs", "full_service_share", "solar_share_used")}
    ours = [(t, r) for t, r in zip(tasks, rows, strict=True) if t["policy"] == "D"]
    base = {t["seed"]: r for t, r in ours if t["sweep"] == "base"}
    points = dict.fromkeys((t["sweep"], t["point"]) for t, _ in ours if t["sweep"] != "base" and not t["sweep"].startswith(("small_pump", "slow_start")))
    out = []
    for sweep, point in points:
        got = [(r, base[t["seed"]]) for t, r in ours if (t["sweep"], t["point"]) == (sweep, point)]
        now = {k: v + float(np.median([r[k] - b[k] for r, b in got])) for k, v in head.items()}
        left = float(np.median([(1 - r["full_service_share"]) / max(1 - b["full_service_share"], 0.01) for r, b in got]))
        now["full_service_share"] = max(1 - (1 - head["full_service_share"]) * left, 0.0)
        out.append({"group": GROUPS[sweep], "point": point, "owner_cash_rs": round(now["owner_cash_rs"]),
                    "full_service_share": round(now["full_service_share"], 3), "solar_share_used": round(now["solar_share_used"], 3)})
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    same = next(t["owner_cash_rs"] for t in cash["tariffs"] if t["tariff"] == tariff)
    price = [("Water price", f"₹{t['tariff']:.2f} per m³", t["owner_cash_rs"]) for t in cash["tariffs"] if t["tariff"] != tariff]
    price += [("Mill price", f"₹{m['rs_per_kg']:.2f} a kg", m["owner_cash_rs"]) for m in cash["mill_price"] if m["rs_per_kg"] != C.get("mill_rs_per_kg")]
    price += [("No machines", "water only", cash["no_machine_owner_cash_rs"])]
    return out + [{"group": g, "point": p, "owner_cash_rs": round(head["owner_cash_rs"] + v - same)} for g, p, v in price]


def slow_start(tasks: list[dict], rows: list[dict], cash: dict, first_rs: float) -> list[dict]:
    """What step one brings while only a part of the buyers has come. As in what_if: the change village by village, applied to the published figure."""
    got = {(t["sweep"], t["point"], t["seed"]): r for t, r in zip(tasks, rows, strict=True) if t["policy"] == "D" and t["sweep"] in ("base", "slow_start")}
    whole = {hired: next(r["cash_rs"] for r in cash["payback"] if r["key"] == key) for hired, key in ((False, "first"), (True, "first_hired"))}
    out = []
    for point in ("every buyer", *(p for p, _ in SWEEPS["slow_start"][1])):
        line = {"buyers": point}
        for hired, key in ((False, "owner"), (True, "hired")):
            change = [cash_at(r, machines=False, hired=hired) - cash_at(got["base", "as published", s], machines=False, hired=hired)
                      for (_, p, s), r in got.items() if p == point]
            rs = whole[hired] + (float(np.median(change)) if change else 0.0)
            line |= {f"{key}_cash_rs": round(rs), f"{key}_years": round(first_rs / rs, 1) if rs > 0 else None}
        out.append(line)
    return out


def waits(tasks: list[dict], rows: list[dict]) -> list[dict]:
    """How much sooner than a plain queue, and than selling by the hour, when farmers can wait longer. Village by village."""
    done = {(t["sweep"], t.get("window", 0), t["policy"], t["seed"]): r["full_service_share"] for t, r in zip(tasks, rows, strict=True)
            if t["sweep"] in ("base", "wait")}
    out = []
    for days, sweep, key in ((int(C.get("request_window_days")), "base", 0), (5, "wait", 5), (7, "wait", 7)):
        seeds = sorted({s for (w, d, _, s) in done if w == sweep and d == key})
        of = lambda p, sweep=sweep, key=key, seeds=seeds: np.array([done[sweep, key, p, s] for s in seeds])  # noqa: E731
        ours = of("D")
        out.append({"days": days, "finished": round(float(np.median(ours)), 4), "over_queue": round(float(np.median(ours - of("C+loads"))), 4),
                    "over_hourly": round(float(np.median(ours - of("B"))), 4), "villages": len(seeds)})
    return out


def by_year(rows: list[dict]) -> dict:
    """The middle of a good and a poor year hides both."""
    keep = ("full_service_share", "promises_kept")
    return {str(y): {k: {m: round(float(np.median([r[m] for r in rows if r["key"] == k and r["year"] == y])), 4) for m in keep
                         if any(r["key"] == k and r.get(m) is not None for r in rows)} for k in ("B", "C+loads", "N", "D") if any(r["key"] == k for r in rows)}
            for y in sorted({r["year"] for r in rows})}


def by_size(rows: list[dict], small: list[dict]) -> list[dict]:
    """From which size on does it matter who gets the water? Each real pump by the land it waters, and the small group first."""
    ways = ("B", "C+loads", "N", "D")

    def line(name: str, got: list[dict]) -> dict:
        mid = lambda k, m: round(float(np.median([r[m] for r in got if r["key"] == k])), 4)  # noqa: E731
        return {"pump": name, "ha": round(mid("D", "area_ha"), 1), "families": SMALL_PUMP["summer_buyers"] if got is small else round(mid("D", "buyer_households")),
                "asked_m3": round(mid("D", "buyers_need_m3")), "finished": {k: mid(k, "full_service_share") for k in ways},
                "half_watered": {k: mid(k, "half_watered_share") for k in ways}, "years_each": sum(1 for r in got if r["key"] == "D"),
                "step_one_cash_rs": round(float(np.median([cash_at(r, machines=False) for r in got if r["key"] == "D"]))),
                "both_steps_cash_rs": round(mid("D", "owner_cash_rs"))}

    n = len(field.pumps())
    out = [line("small group", small)] if small else []
    return out + sorted((line(f"Pump {i + 1}", [r for r in rows if r["seed"] % n == i]) for i in range(n) if any(r["seed"] % n == i for r in rows)),
                        key=lambda x: x["ha"])


def every_watering_mm(villages: int, years: tuple[int, ...]) -> dict:
    """What all waterings of the village's fields draw in a year, from every pump: the number to hold against the cap."""
    mm = []
    for s in range(villages):
        for y in years:
            vil = field.field_village(s, (y - 1, y))
            asked = field.field_demand(vil, data.daily_weather(), date(y, 1, 1), date(y, 12, 31), share=1.0)
            mm.append(sum(r.gross_m3 for r in asked) / vil.area_ha / 10)
    lo, mid, hi = np.percentile(mm, [10, 50, 90])
    return {"p10": round(float(lo), 1), "p50": round(float(mid), 1), "p90": round(float(hi), 1), "n": len(mm)}


def demo_day() -> dict:
    """The held-out day on which a cloud the forecast had missed cost the pump the most water, with no rain to make up
    for it. "Missed" is the planner's own rule for planning the day again, first met between eleven and two."""
    pv, fc, rain = data.pv_actual(), data.forecast_pv(), data.daily_weather()["rain_mm"]
    pump, slots = default_pump(), E.Config().operator_slots
    best, most = None, 0.0
    for d in pd.date_range(f"{YEARS[0]}-01-01", f"{YEARS[-1]}-12-31", freq="D"):
        idx = [pd.Timestamp(f"{d.date()} {h:02d}:30", tz="Asia/Kolkata") for h in E.SLOT_HOURS]
        a, f = pv.reindex(idx).fillna(0).to_numpy(), fc.reindex(idx).fillna(0)
        q = f["q50"].to_numpy()
        off = [t for t in slots if nowcast.left_forecast(a[t], q[t])]
        seen_h = E.SLOT_HOURS[off[0]] + 1.5 if off else 0.0  # the end of the first hour that was off
        if rain[d] > 0.05 or not 11 <= seen_h <= 14 or a[off[0]] > q[off[0]]:
            continue
        after = [t for t in slots if t > off[0]]
        lost = P.day_water_m3(pump, q, after) - P.day_water_m3(pump, a, after)
        if lost > most:
            best, most = (d, idx, a, f), lost
    assert best is not None
    d, idx, a, f = best
    before = [pv.reindex([i - pd.Timedelta(days=k) for i in idx]).fillna(0).to_numpy() for k in range(7, 0, -1)]
    return {
        "date": d.date().isoformat(),
        "label": f"Real sun of a day the forecast was never fitted on. No other dry day of {YEARS[0]} and {YEARS[-1]} lost more water to a "
                 "cloud the forecast had missed",
        "slots": [i.strftime("%H:%M") for i in idx],
        "pv_actual_kw": [round(float(x), 3) for x in a],
        "pv_q10_kw": [round(float(x), 3) for x in f["q10"]],
        "pv_q50_kw": [round(float(x), 3) for x in f["q50"]],
        "pv_q90_kw": [round(float(x), 3) for x in f["q90"]],
        "water_lost_m3": round(most, 1),
        "recent_days_m3": [round(P.day_water_m3(pump, x, slots), 1) for x in before],
    }


def figures(proof: dict, out_dir) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "svg.hashsalt": "sinchaislot"})
    files: list[str] = []
    pol = proof["policies"]
    names = {"A": "Owner's own land only", "B": "Sold by the hour", "C": "Per-m³ operator", "D": "SinchaiSlot"}
    colors = {"A": "#9AA59F", "B": "#C9A86A", "C": "#7FA3B8", "D": "#F5B83D"}

    def save(fig, name: str) -> None:
        fig.tight_layout()
        for ext in ("png", "svg"):
            fig.savefig(out_dir / f"{name}.{ext}", dpi=160, metadata={"Date": None} if ext == "svg" else None)
        plt.close(fig)
        files.append(name)

    def bar(metric: str, title: str, fname: str, fmt="{:.0f}", scale: float = 1.0, keys="ABCD"):
        fig, ax = plt.subplots(figsize=(7, 3.6))
        b = [pol[k][metric] for k in keys]
        mid = [x["p50"] * scale for x in b]
        err = [[(x["p50"] - x["p10"]) * scale for x in b], [(x["p90"] - x["p50"]) * scale for x in b]]
        ax.bar([names[k] for k in keys], mid, color=[colors[k] for k in keys], yerr=err, capsize=4, ecolor="#333")
        for i, v in enumerate(mid):
            ax.text(i + 0.06, v, fmt.format(v), ha="left", va="bottom", fontsize=10)
        ax.set_title(title, loc="left", fontsize=11)
        ax.tick_params(axis="x", labelsize=9)
        save(fig, fname)

    bar("solar_share_used", "Sun put to work, % of what the panels can give (middle run, bars P10 to P90)", "utilisation", "{:.0f}%", 100)
    bar("full_service_share", "Farmers' fields finished with solar water in time, %", "finished", "{:.0f}%", 100, "BCD")
    bar("farmer_rs_per_m3_solar", f"What farmers pay per m³ of solar water (diesel: ₹{proof['headline']['diesel_rs_per_m3']:.2f})",
        "rs_per_m3", "₹{:.2f}", 1, "BCD")
    bar("owner_cash_rs", "What the owner keeps in a year, ₹ thousand, after running costs", "owner", "{:.0f}", 1e-3)

    fc = proof["field_check"]
    fig, ax = plt.subplots(figsize=(7, 3.4))
    x = np.arange(len(fc["pumps"]))
    ax.bar(x - 0.2, [p["logged_h"] for p in fc["pumps"]], 0.38, color="#3F5B4B", label="Seller's log, 2017-18")
    ax.bar(x + 0.2, [p["simulated_h"] for p in fc["pumps"]], 0.38, color="#F5B83D", label="Our simulation, same sun and rain")
    ax.set_xticks(x, [f"Pump {p['pump']}" for p in fc["pumps"]])
    ax.set_ylabel("hours of water sold in a year")
    ax.legend(fontsize=8, frameon=False)
    ax.set_title("Check against seven real pumps in one Samastipur village", loc="left", fontsize=11)
    save(fig, "field_check")

    wk = proof.get("weekly_example", {})
    if wk:
        fig, ax = plt.subplots(figsize=(8, 3.4))
        weeks = pd.to_datetime(wk["D"]["week"])
        ax.fill_between(weeks, wk["D"]["pv_kwh"], color="#F5B83D", alpha=0.18, label="Sun available")
        for k in "BD":
            ax.plot(weeks, wk[k]["useful_kwh"], color=colors[k], lw=1.8, label=names[k])
        ax.set_ylabel("kWh a week")
        ax.legend(fontsize=8, ncol=3, frameon=False)
        ax.set_title("Sun used, week by week: one village, held-out year", loc="left", fontsize=11)
        save(fig, "weekly")

    dd = proof["demo_day"]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    x = np.arange(len(dd["slots"]))
    ax.fill_between(x, dd["pv_q10_kw"], dd["pv_q90_kw"], color="#F5B83D", alpha=0.25, label="P10-P90 forecast")
    ax.plot(x, dd["pv_q50_kw"], color="#E39B12", lw=1.6, label="P50 forecast")
    ax.plot(x, dd["pv_actual_kw"], color="#0E1512", lw=1.8, label="Actual")
    ax.set_xticks(x, dd["slots"], fontsize=8)
    ax.set_ylabel("PV kW")
    ax.legend(fontsize=8, frameon=False)
    ax.set_title(f"Demo day {dd['date']}: forecast band vs actual sun", loc="left", fontsize=11)
    save(fig, "demo_day")

    rows = sorted(proof["what_if"], key=lambda r: r["owner_cash_rs"])
    base = proof["headline"]["owner_cash_D"] / 1000
    fig, ax = plt.subplots(figsize=(7.4, 0.3 * len(rows) + 1.1))
    for i, r in enumerate(rows):
        v = r["owner_cash_rs"] / 1000
        ax.barh(i, v - base, left=base, color="#3BA7E5" if v >= base else "#C4553B", alpha=0.75)
    ax.axvline(base, color="#0E1512", lw=1.2)
    ax.set_yticks(range(len(rows)), [f"{r['group']}: {r['point']}" for r in rows], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("what the owner keeps in a year, ₹ thousand")
    ax.set_title("If one assumption is wrong", loc="left", fontsize=11)
    save(fig, "sensitivity")
    return files


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--villages", type=int, default=14, help="7 real pumps, drawn this many times in turn")
    ap.add_argument("--sweep-villages", type=int, default=7)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    ap.add_argument("--refit-forecast", action="store_true")
    ap.add_argument("--quick", action="store_true", help="2 villages, 1 year, no sweeps (CI smoke)")
    ap.add_argument("--rewrite", action="store_true", help="redo tables, sentences and figures from the saved runs")
    a = ap.parse_args()
    t0 = time.time()
    name = "proof_quick" if a.quick else "proof"
    years = YEARS[:1] if a.quick else YEARS
    villages = 2 if a.quick else a.villages
    keys = ["A", "B", "C", "D"] if a.quick else POLICY_KEYS
    tasks = [{"seed": s, "year": y, "policy": k, "weekly": s == 0} for s in range(villages) for y in years for k in keys]
    extra = [] if a.quick else sweep_tasks(a.sweep_villages)
    runs = data.REPORTS / "runs.json"
    if a.rewrite:
        saved = json.loads(runs.read_text())
        rows, fc_metrics, took = saved["rows"], saved["forecast"], saved["runtime_s"]
    else:
        field.bought_here()  # fails early, before an hour of work, when the field check has not been run
        _, fc_metrics = data.ensure_forecasts(refit=a.refit_forecast)
        print(f"{len(tasks)} years to compare and {len(extra)} for the sweeps, on {a.workers} workers")
        rows = _pool_map(tasks + extra, a.workers)
        took = round(time.time() - t0, 1)
        if not a.quick:
            runs.write_text(json.dumps({"rows": rows, "forecast": fc_metrics, "runtime_s": took}, default=str))
    per_hectare(rows)
    main_rows, extra_rows = rows[: len(tasks)], rows[len(tasks):]

    policies = {k: bands([r for r in main_rows if r["key"] == k]) for k in keys}
    gains = {
        "utilisation_D_vs_B": paired(main_rows, "D", "B", "utilisation_kwh_per_kwp"),
        "utilisation_D_vs_C": paired(main_rows, "D", "C", "utilisation_kwh_per_kwp"),
        "solar_m3_D_vs_B": paired(main_rows, "D", "B", "solar_m3"),
        "price_D_vs_B": paired(main_rows, "D", "B", "farmer_rs_per_m3_solar"),
        "full_service_D_vs_B": paired(main_rows, "D", "B", "full_service_share", relative=False),
        "full_service_D_vs_C": paired(main_rows, "D", "C", "full_service_share", relative=False),
        "farmer_paid_D_vs_B": paired(main_rows, "D", "B", "farmer_rs_per_m3_all_sources"),
        "owner_cash_D_vs_B": paired(main_rows, "D", "B", "owner_cash_rs", relative=False),
        "owner_cash_D_vs_A": paired(main_rows, "D", "A", "owner_cash_rs", relative=False),
        "diesel_l_D_vs_B": paired(main_rows, "D", "B", "diesel_l_avoided", relative=False),
    }
    if "D-persistence" in keys:
        gains |= {
            "solar_m3_D_vs_Cloads": paired(main_rows, "D", "C+loads", "solar_m3"),
            "full_service_D_vs_Dpersistence": paired(main_rows, "D", "D-persistence", "full_service_share", relative=False),
            "mill_D_vs_Dpersistence": paired(main_rows, "D", "D-persistence", "mill_kg"),
            "full_service_D_vs_Bloads": paired(main_rows, "D", "B+loads", "full_service_share", relative=False),
            "full_service_D_vs_Cloads": paired(main_rows, "D", "C+loads", "full_service_share", relative=False),
            "full_service_Doracle_vs_D": paired(main_rows, "D-oracle", "D", "full_service_share", relative=False),
            "full_service_D_vs_Dnopromise": paired(main_rows, "D", "D-no-promise", "full_service_share", relative=False),
        }
    if "N" in keys:
        for key in ("finished_ha", "finished_wheat_ha"):
            gains |= {f"{key}_D_vs_{w}": paired(main_rows, "D", w, key, relative=False) for w in ("B", "C+loads", "N")}
        gains |= {"full_service_D_vs_N": paired(main_rows, "D", "N", "full_service_share", relative=False),
                  "owner_cash_D_vs_Cloads": paired(main_rows, "D", "C+loads", "owner_cash_rs", relative=False)}
    bom = bill_of_materials()
    small = [r for t, r in zip(extra, extra_rows, strict=True) if t["point"] == "3 ha and 17 farmers"]
    n = villages * len(years)
    proof = {
        "generated_by": "make proof (services/sim/sinchai_sim/proof.py)",
        "generated_at": pd.Timestamp.now(tz="Asia/Kolkata").isoformat(timespec="seconds"),
        "runtime_s": took,
        "labels": {
            "weather": "REAL: NASA POWER hourly, Samastipur, 2016-2025",
            "forecasts": "REAL: Open-Meteo historical forecasts (ECMWF IFS, GFS, ICON), 2022-2025",
            "villages": "PUBLISHED: land and buyers of seven shared solar pumps in one Samastipur village, logged 2017-18. "
                        "SIMULATED: which plot grows what, and who asks when",
            "pump_and_drive": "SIMULATED: physics model of a 5 HP pump on an Altivar Solar drive",
            "prices_and_factors": "PUBLISHED and ASSUMPTION values from constants.yaml",
        },
        "setup": {"villages": villages, "real_pumps": len(field.pumps()), "years": list(years), "pv_kwp": 5,
                  "runs_per_policy": n, "policies": keys,
                  "area_ha": policies["D"]["area_ha"]["p50"], "households": round(policies["D"]["buyer_households"]["p50"])},
        "field_check": json.loads(field.CHECK.read_text()),
        "forecast": fc_metrics,
        "policies": policies,
        "gains": gains,
        "money": money(main_rows, bom, [r for r in small if r["key"] == "D"]),
        "bom": bom,
        "by_year": by_year(main_rows),
        "waits": waits(extra, extra_rows) if extra else [],
        "by_size": by_size(main_rows, small) if "N" in keys else [],
        "every_watering_mm": every_watering_mm(villages, years),
        "sweeps": sweep_table(extra, extra_rows),
        "demo_day": demo_day(),
        "weekly_example": {r["key"]: r["weekly"] for r in main_rows if "weekly" in r and r["year"] == years[0]},
    }
    p50 = lambda k, m: policies[k][m]["p50"]  # noqa: E731
    proof["headline"] = {
        "solar_used_D": p50("D", "solar_share_used"), "solar_used_B": p50("B", "solar_share_used"),
        "solar_used_A": p50("A", "solar_share_used"),
        "farmer_rs_per_m3_D": p50("D", "farmer_rs_per_m3_solar"), "farmer_rs_per_m3_B": p50("B", "farmer_rs_per_m3_solar"),
        "diesel_rs_per_m3": E.Config().diesel_rs_per_m3,
        "finished_D": p50("D", "full_service_share"), "finished_B": p50("B", "full_service_share"),
        "promises_kept": p50("D", "promises_kept"),
        "owner_cash_D": p50("D", "owner_cash_rs"), "owner_cash_B": p50("B", "owner_cash_rs"),
        "diesel_l_avoided_D": p50("D", "diesel_l_avoided"), "co2_kg_avoided_D": p50("D", "co2_kg_avoided"),
        "farmers_save_rs_per_ha": p50("D", "farmers_save_rs_per_ha"),
        "kit_rs": bom["total_rs"],
        "forecast_skill_vs_persistence": fc_metrics["skill_vs_persistence"],
    }
    proof["what_if"] = what_if(extra, extra_rows, policies, proof["money"])
    if extra:
        proof["money"]["slow_start"] = slow_start(extra, extra_rows, proof["money"], bom["first"]["total_rs"])
    proof["limits"] = narrate(proof)
    out = data.REPORTS / f"{name}.json"
    out.write_text(json.dumps(proof, indent=2, default=str))
    if not a.quick:
        figures(proof, data.REPORTS / "figures")
    print(json.dumps(proof["headline"], indent=2))
    print("\n".join(proof["limits"]))
    print(f"wrote {out} in {round(time.time() - t0, 1)} s")


if __name__ == "__main__":
    main()
