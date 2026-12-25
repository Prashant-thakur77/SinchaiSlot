"""Metrics for one simulated year. Every published number is computed here."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sinchai_planner import fao56
from sinchai_schemas import constants as C

from .engine import SLOT_HOURS, Config, State


def gini(x: np.ndarray) -> float:
    x = np.sort(np.asarray(x, dtype=float))
    if len(x) == 0 or x.sum() == 0:
        return 0.0
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()))


FULL = 0.95  # a field counts as finished when the sun gave this much of what it needed


def owner_cash(policy: str, water_rs: float, machines_rs: float, pump_h: float, hired: bool = False) -> float:
    """What is left for the owner in a year, before counting water on the owner's own land.

    One rule for every way of selling: the field paper's upkeep, and the people at the pump. The owner runs the pump and pays
    for a helper and spares at the machines; or somebody is `hired` for a share of all sales, which covers the machines too.
    Only SinchaiSlot (D) pays our fee. Owner-only (A): nothing is sold and, to our own disadvantage, upkeep is taken as nil.
    """
    if policy.startswith("A"):
        return 0.0
    upkeep = C.get("om_fixed_rs_per_year") + C.get("om_rs_per_hour") * pump_h
    people = (water_rs + machines_rs) * C.get("saur_mitra_revenue_share") if hired else machines_rs * C.get("machine_cost_share")
    fee = 12 * C.get("platform_fee_rs_per_month") if policy.startswith("D") else 0.0
    return water_rs + machines_rs - upkeep - people - fee


def told_against_real(st: State) -> dict:
    """How far the start the farmer was told in the morning was from the real one, in minutes. A farmer who was told today and
    got nothing today walked for nothing."""
    real: dict[tuple, float] = {}
    for x in st.slot_log:
        real.setdefault((x["day"], x["req"]), SLOT_HOURS[x["slot"]] + 0.5 + x["at"])
    off = np.array([abs(real[(day, rid)] - hour) * 60 for day, rid, hour in st.told if (day, rid) in real])
    if not len(off):
        return {}
    return {"told_off_min_p50": round(float(np.percentile(off, 50)), 1), "told_off_min_p90": round(float(np.percentile(off, 90)), 1),
            "told_within_hour": round(float(np.mean(off <= 60)), 4),
            "told_for_nothing": round(1 - len(off) / len(st.told), 4)}


def farmers_diesel_l(buyers_m3: float, cfg: Config) -> float:
    """Diesel not burned: only on fields that buy water. The owner's own field had the sun before, so it never counts,
    here as on the receipts."""
    return buyers_m3 / cfg.diesel_flow_m3h * cfg.diesel_l_per_h


def year_metrics(st: State, policy_name: str) -> dict:
    cfg = st.cfg
    d = pd.DataFrame(st.daily)
    done = st.done
    kwp = cfg.pv_kwp
    useful = float(d["useful_kwh"].sum())
    pv = float(d["pv_kwh"].sum())
    solar_m3 = sum(p.solar_m3 for p in done)
    pumped_m3 = sum(p.pumped_m3 for p in done)
    diesel_m3 = sum(p.diesel_m3 for p in done)
    need_m3 = sum(p.req.gross_m3 for p in done)

    buyers = [p for p in done if not p.req.owner]
    buyer_m3 = sum(p.solar_m3 + p.diesel_m3 for p in buyers)
    buyer_paid = sum(p.paid_rs for p in buyers)
    solar_buyers = [p for p in buyers if p.solar_m3 > 0]
    solar_paid = sum(p.paid_rs - p.diesel_m3 * cfg.diesel_rs_per_m3 for p in solar_buyers)
    solar_buyer_m3 = sum(p.solar_m3 for p in solar_buyers)
    diesel_l_avoided = farmers_diesel_l(solar_buyer_m3, cfg)
    co2 = diesel_l_avoided * cfg.co2_per_l

    tenants = [p for p in done if p.req.tenant]
    tenant_need = sum(p.req.gross_m3 for p in tenants)
    tenant_solar = sum(p.solar_m3 for p in tenants)

    hh_need: dict[str, float] = {}
    hh_solar: dict[str, float] = {}
    for p in done:
        hh_need[p.req.household] = hh_need.get(p.req.household, 0) + p.req.gross_m3
        hh_solar[p.req.household] = hh_solar.get(p.req.household, 0) + p.solar_m3
    share = np.array([hh_solar[h] / hh_need[h] for h in hh_need if hh_need[h] > 0])

    # Water productivity on cereals: m3 applied per kg grain.
    plot_area = {p.id: p.area_ha for p in st.village.plots}
    cereal_m3 = sum(p.pumped_m3 + p.diesel_m3 for p in done if p.req.crop in ("wheat", "maize", "paddy"))
    cereal_area_yield = {}
    for p in done:
        if p.req.crop in ("wheat", "maize", "paddy"):
            key = (p.req.plot, p.req.crop)
            cereal_area_yield[key] = plot_area[p.req.plot] * fao56.CROPS[p.req.crop].yield_t_per_ha * 1000
    grain_kg = sum(cereal_area_yield.values())
    area_acres = st.village.area_ha / 0.404686

    # Money. Every price is a field of cfg, so the sweep can change it without running the year again (see money()).
    water_rev = sum(p.paid_rs - p.diesel_m3 * cfg.diesel_rs_per_m3 for p in buyers)
    total = lambda k: float(d.get(k, pd.Series([0.0])).fillna(0).sum())  # noqa: E731
    mill_rev = total("mill_kg") * cfg.mill_rs_per_kg
    chaff_rev = total("chaff_h") * cfg.chaff_rs_per_h
    batt_rev = total("battery_kwh") / cfg.pack_kwh * cfg.pack_rs
    revenue = water_rev + mill_rev + chaff_rev + batt_rev
    pump_h = total("pump_h")
    own = [p for p in done if p.req.owner]
    owner_own_m3 = sum(p.solar_m3 for p in own)
    owner_saving = owner_own_m3 * cfg.diesel_rs_per_m3
    machines_rev = mill_rev + chaff_rev + batt_rev
    cash = owner_cash(policy_name, water_rev, machines_rev, pump_h)
    done_in_time = lambda ps: round(float(np.mean([p.solar_m3 >= FULL * p.req.gross_m3 for p in ps])), 4) if ps else None  # noqa: E731
    full = [p.solar_m3 >= FULL * p.req.gross_m3 for p in buyers]
    none = [p.solar_m3 <= 1e-6 for p in buyers]
    days_to_finish = np.array([(p.finished - p.req.day).days for p in buyers if p.finished is not None])
    kept = [p for p in buyers if p.req.id in st.promised]
    others = [p for p in buyers if not p.req.tenant]
    size = np.array([plot_area[p.req.plot] for p in buyers])
    big = [p for p, a in zip(buyers, size, strict=True) if a >= np.quantile(size, 0.75)]
    small = [p for p, a in zip(buyers, size, strict=True) if a <= np.quantile(size, 0.25)]
    others_share = sum(p.solar_m3 for p in others) / max(sum(p.req.gross_m3 for p in others), 1e-9)
    area = st.village.area_ha

    from sinchai_jal.budget import WaterBudget
    ref_budget = WaterBudget.for_cluster(command_area_ha=area)

    return {
        "policy": policy_name,
        "utilisation_kwh_per_kwp": round(useful / kwp, 1),
        "solar_share_used": round(useful / pv, 4) if pv else 0.0,
        "pv_available_kwh": round(pv, 1),
        "useful_kwh": round(useful, 1),
        "pump_kwh": round(float(d["pump_kwh"].sum()), 1),
        "mill_kwh": round(float(d.get("mill_kwh", pd.Series([0])).sum()), 1),
        "chaff_kwh": round(float(d.get("chaff_kwh", pd.Series([0])).sum()), 1),
        "battery_kwh": round(float(d.get("battery_kwh", pd.Series([0])).sum()), 1),
        "mill_days_share": round(float((d.get("mill_kg", pd.Series([0.0])).fillna(0) > 0).mean()), 4),
        "mill_kg": round(float(d.get("mill_kg", pd.Series([0])).sum()), 1),
        "solar_m3": round(solar_m3, 1),
        "pumped_m3": round(pumped_m3, 1),
        "diesel_m3": round(diesel_m3, 1),
        "need_m3": round(need_m3, 1),
        "solar_share_of_need": round(solar_m3 / need_m3, 4) if need_m3 else 0.0,
        "diesel_l_avoided": round(diesel_l_avoided, 1),
        "co2_kg_avoided": round(co2, 1),
        "farmer_rs_per_m3_all_sources": round(buyer_paid / buyer_m3, 3) if buyer_m3 else None,
        "farmer_rs_per_m3_solar": round(solar_paid / solar_buyer_m3, 3) if solar_buyer_m3 else None,
        "diesel_rs_per_m3": round(cfg.diesel_rs_per_m3, 3),
        "farmer_rs_per_irrigation": round(buyer_paid / len(buyers), 1) if buyers else None,
        "farmer_rs_per_irrigation_diesel_only": round(
            sum(p.req.gross_m3 for p in buyers) * cfg.diesel_rs_per_m3 / len(buyers), 1) if buyers else None,
        "tenant_share_served_by_solar": round(tenant_solar / tenant_need, 4) if tenant_need else 0.0,
        "gini_solar_share_by_household": round(gini(share), 4),
        "m3_per_acre": round((pumped_m3 + diesel_m3) / area_acres, 1),
        "m3_per_kg_cereal": round(cereal_m3 / grain_kg, 3) if grain_kg else None,
        "budget_cap_m3": round(st.budget.annual_m3 if st.budget is not None else ref_budget.annual_m3, 1),
        "budget_enforced": st.budget is not None,
        "budget_bound_days": st.budget_bound_days,
        "abstraction_mm": round((pumped_m3 + diesel_m3) / area / 10, 1),
        "solar_abstraction_mm": round(pumped_m3 / area / 10, 1),
        "full_service_share": round(float(np.mean(full)), 4) if full else 0.0,
        "finished_ha": round(float(size[full].sum()), 2) if full else 0.0,  # a field counts once for every watering
        "finished_area_share": round(float(size[full].sum() / size.sum()), 4) if full else 0.0,  # the same, a big field counting for more
        "bought_water_share": round(sum(p.solar_m3 for p in buyers) / max(sum(p.req.gross_m3 for p in buyers), 1e-9), 4),
        "finished_wheat_ha": round(sum(a for a, f, p in zip(size, full, buyers, strict=True) if f and p.req.crop == "wheat"), 2),
        "no_solar_share": round(float(np.mean(none)), 4) if none else 0.0,
        "half_watered_share": round(1 - float(np.mean(full)) - float(np.mean(none)), 4) if full else 0.0,
        "tenant_parity": round(tenant_solar / tenant_need / others_share, 4) if tenant_need and others_share else None,
        "tenants_full_share": done_in_time([p for p in buyers if p.req.tenant]),
        "others_full_share": done_in_time(others),
        "smallest_quarter_full_share": done_in_time(small),
        "biggest_quarter_full_share": done_in_time(big),
        "biggest_quarter_no_solar_share": round(float(np.mean([p.solar_m3 <= 1e-6 for p in big])), 4) if big else None,
        "owner_need_met": round(owner_own_m3 / sum(p.req.gross_m3 for p in own), 4) if own else None,
        "days_to_finish_p50": float(np.percentile(days_to_finish, 50)) if len(days_to_finish) else None,
        "days_to_finish_p95": float(np.percentile(days_to_finish, 95)) if len(days_to_finish) else None,
        "promised_share": round(len(kept) / len(buyers), 4) if kept else None,
        "promises_kept": round(float(np.mean([p.solar_m3 >= FULL * p.req.gross_m3 for p in kept])), 4) if kept else None,
        "area_ha": round(area, 2),
        "buyer_households": len({p.req.household for p in buyers}),
        "pump_h": round(pump_h, 1),
        "pump_h_per_ha": round(pump_h / area, 1),
        "run_h": round(pump_h + total("mill_h") + total("chaff_h"), 1),
        "owner_m3": round(owner_own_m3, 1),
        "buyers_solar_m3": round(sum(p.solar_m3 for p in buyers), 1),
        "buyers_need_m3": round(sum(p.req.gross_m3 for p in buyers), 1),
        "chaff_h": round(total("chaff_h"), 1),
        "farmers_save_rs": round(sum(p.solar_m3 for p in buyers) * cfg.diesel_rs_per_m3 - water_rev, 0),
        "farmers_save_rs_per_ha": round((sum(p.solar_m3 for p in buyers) * cfg.diesel_rs_per_m3 - water_rev) / area, 0),
        "farmers_save_rs_per_household": round((sum(p.solar_m3 for p in buyers) * cfg.diesel_rs_per_m3 - water_rev)
                                               / max(len({p.req.household for p in buyers}), 1), 0),
        "revenue_rs": round(revenue, 0),
        "revenue_water_rs": round(water_rev, 0),
        "revenue_mill_rs": round(mill_rev, 0),
        "revenue_chaff_rs": round(chaff_rev, 0),
        "revenue_battery_rs": round(batt_rev, 0),
        "owner_own_water_value_rs": round(owner_saving, 0),
        "owner_cash_rs": round(cash, 0),
        "owner_income_rs": round(cash + owner_saving, 0),
        "hired_operator_cash_rs": round(owner_cash(policy_name, water_rev, machines_rev, pump_h, hired=True), 0),
        "saur_mitra_rs_per_month": round(revenue * C.get("saur_mitra_revenue_share") / 12, 0),
        **told_against_real(st),
        "replans": st.replans,
        "solve_s_p50": round(float(np.median(st.solve_times)), 4) if st.solve_times else None,
        "solve_s_p95": round(float(np.percentile(st.solve_times, 95)), 4) if st.solve_times else None,
        "lost_mill_kg": round(st.lost_mill_kg, 1),
        "requests": len(done),
    }


def weekly_series(st: State) -> pd.DataFrame:
    d = pd.DataFrame(st.daily)
    d["day"] = pd.to_datetime(d["day"])
    w = d.set_index("day").resample("W")[["pv_kwh", "useful_kwh", "pump_kwh", "water_m3"]].sum()
    return w
