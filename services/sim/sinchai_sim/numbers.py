"""One canonical numbers file: reports/numbers.json.

Every number the app, the README and the form notes quote about price, impact, fairness and the
business model is copied from here. Each entry is read from reports/proof.json, reports/evals.json
or constants.yaml, or is one line of arithmetic on those values, and names where it came from.
Nothing is typed in by hand."""

from __future__ import annotations

import json
from pathlib import Path

from sinchai_schemas import constants as C

ROOT = Path(__file__).resolve().parents[3]


def _e(label: str, value, unit: str, text: str, source: str, how: str = "", **extra) -> dict:
    return {"label": label, "value": value, "unit": unit, "text": text, "source": source, "how": how, **extra}


def canonical(p: dict, ev: dict) -> dict:
    from sinchai_jal.budget import WaterBudget

    from .village import make_village

    pol, g = p["policies"], p["gains"]
    A, B, Cl, D = pol["A"], pol["B"], pol["C+loads"], pol["D"]
    m = lambda pol_, k: pol_[k]["p50"]  # noqa: E731

    area_exact = make_village(0).area_ha  # the plot layout is the same for every seed
    area_ha = round(area_exact, 2)
    cap_m3 = round(WaterBudget.for_cluster(command_area_ha=area_exact).annual_m3)
    flow = C.get("pump_rated_flow_m3h")
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    diesel_h, solar_h = C.get("diesel_water_rs_per_hour"), C.get("solar_water_rs_per_hour")
    diesel_m3 = p["headline"]["diesel_rs_per_m3"]
    mitra_share, platform_share = C.get("saur_mitra_revenue_share"), C.get("platform_revenue_share")
    runs = p["setup"]["runs_per_policy"]
    nr = p["negative_results"]
    proof = "reports/proof.json"
    const = "constants.yaml"

    n: dict[str, dict] = {}
    # ---- Price: one price everywhere ----
    n["price_solar"] = _e("Farmer price for solar water", tariff, "₹/m³",
                          f"₹{tariff:.2f}/m³ (₹{tariff * flow:.0f} an hour at {flow:.0f} m³/h)", const,
                          "SinchaiSlot tariff; hourly figure at the pump's rated flow")
    n["price_diesel"] = _e("Diesel water price", diesel_m3, "₹/m³",
                           f"₹{diesel_m3:.2f}/m³ (₹{diesel_h:.0f} an hour in Chakhaji, Samastipur)", f"{const} (Chakhaji study)",
                           f"₹{diesel_h:.0f}/h ÷ {flow:.0f} m³/h")
    n["price_cheaper"] = _e("Cheaper than diesel", round(1 - tariff / diesel_m3, 3), "fraction",
                            f"{(1 - tariff / diesel_m3) * 100:.0f}% cheaper than diesel per m³", const, "1 − solar ÷ diesel")
    n["price_hourly_seller"] = _e("Solar sold by the hour today", solar_h, "₹/h",
                                  f"₹{solar_h:.0f} an hour (₹{solar_h / flow:.2f}/m³ only in full sun; ₹{m(B, 'farmer_rs_per_m3_solar'):.2f}/m³ "
                                  "over the year, because a weak-sun hour gives less water)", f"{const} (Chakhaji study); {proof} policy B",
                                  "Hourly selling charges the farmer for clouds")
    # ---- Solar energy used ----
    n["solar_used"] = _e("Solar energy put to work", m(D, "solar_share_used"), "fraction",
                         f"{m(D, 'solar_share_used') * 100:.0f}% of the sun the panels can give", proof,
                         f"useful kWh ÷ PV kWh available, median of {runs} sim-years",
                         baseline=m(B, "solar_share_used"), baseline_text=f"{m(B, 'solar_share_used') * 100:.0f}% when the owner sells by the hour; "
                         f"{m(A, 'solar_share_used') * 100:.0f}% when the owner waters only their own land")
    n["ceew_baseline"] = _e("Published utilisation of solar pumps", C.get("ceew_solar_pump_utilisation"), "fraction",
                            f"{C.get('ceew_solar_pump_utilisation') * 100:.0f}% (CEEW, 1,131 pumps)", f"{const} (CEEW)",
                            "Context, not a Bihar baseline")
    n["utilisation"] = _e("Useful solar energy per kWp", m(D, "utilisation_kwh_per_kwp"), "kWh/kWp/yr",
                          f"{m(D, 'utilisation_kwh_per_kwp'):,.0f} kWh/kWp a year vs {m(B, 'utilisation_kwh_per_kwp'):,.0f} by the hour "
                          f"({g['utilisation_D_vs_B']['p50'] * 100:+.0f}%)", proof)
    # ---- Where the gain comes from (the planner ablation, framed) ----
    n["gain_from_loads"] = _e("Gain from running the mill, cutter and batteries", g["utilisation_D_vs_B"]["p50"], "fraction",
                              f"{g['utilisation_D_vs_B']['p50'] * 100:+.0f}% solar energy used vs selling water by the hour", proof,
                              "The extra loads create the energy gain")
    n["planner_vs_greedy"] = _e("Planner vs greedy dispatch of the same loads", g["utilisation_D_vs_Cloads"]["p50"], "fraction",
                                f"{g['utilisation_D_vs_Cloads']['p50'] * 100:+.1f}% energy: the planner does not add sun, it decides who gets it",
                                proof, "Same loads, same cap rules removed in greedy")
    n["fairness"] = _e("Fairness of access (Gini, lower is fairer)", m(D, "gini_solar_share_by_household"), "Gini",
                       f"{m(D, 'gini_solar_share_by_household'):.2f} vs {m(Cl, 'gini_solar_share_by_household'):.2f} greedy and "
                       f"{m(B, 'gini_solar_share_by_household'):.2f} by the hour", proof)
    n["cap_held"] = _e("Groundwater cap held", 1 - D["runs_exceeding_budget_share"], "fraction of runs",
                       f"{(1 - D['runs_exceeding_budget_share']) * 100:.0f}% of runs vs {(1 - B['runs_exceeding_budget_share']) * 100:.0f}% "
                       "when selling by the hour", proof)
    n["tenant_need"] = _e("Tenants' water need met by solar", m(D, "tenant_share_served_by_solar"), "fraction",
                          f"{m(D, 'tenant_share_served_by_solar') * 100:.0f}% vs {m(B, 'tenant_share_served_by_solar') * 100:.0f}% by the hour",
                          proof)
    n["replans"] = _e("Re-plans a year", m(D, "replans"), "count",
                      f"about {m(D, 'replans'):.0f} re-plans a year when a cloud or a no-show changes the day", proof)
    # ---- Diesel and water ----
    dl = m(D, "diesel_l_avoided")
    n["diesel_avoided"] = _e("Diesel avoided per pump", dl, "L/yr",
                             f"{dl:,.0f} L a year per pump ({m(D, 'co2_kg_avoided'):,.0f} kg CO₂)", proof,
                             baseline=m(B, "diesel_l_avoided"),
                             baseline_text=f"{m(B, 'diesel_l_avoided'):,.0f} L when selling by the hour: the cap holds back "
                             f"{nr['budget_tradeoff']['solar_m3_lost_to_budget_p50']:,.0f} m³ of solar water a year")
    n["diesel_per_ha"] = _e("Diesel avoided per hectare", round(dl / area_exact, 1), "L/ha/yr",
                            f"{dl / area_exact:,.0f} L per hectare a year", f"{proof}; village model",
                            f"{dl:,.0f} L ÷ {area_ha} ha command area")
    n["wait_p95"] = _e("Wait for water (95th percentile)", m(D, "wait_days_p95"), "days",
                       f"{m(D, 'wait_days_p95'):.0f} days or less for 95% of requests", proof)
    n["water_per_acre"] = _e("Water applied per acre", m(D, "m3_per_acre"), "m³/acre/yr",
                             f"{m(D, 'm3_per_acre'):,.0f} m³ per acre vs {m(B, 'm3_per_acre'):,.0f} by the hour "
                             f"({(m(D, 'm3_per_acre') / m(B, 'm3_per_acre') - 1) * 100:+.1f}%)", proof,
                             "No large water saving is claimed: the planner books what the crop needs (FAO-56)")
    n["cap"] = _e("Cluster groundwater cap", cap_m3, "m³/yr",
                  f"{cap_m3:,.0f} m³ a year ({C.get('seasonal_budget_mm'):.0f} mm over {area_ha} ha)", f"{const}; village model",
                  "Assumed depth; confirm against the CGWB block report")
    # ---- Business model ----
    owner_share = 1 - mitra_share - platform_share
    n["split"] = _e("Revenue split", {"operator": mitra_share, "platform": platform_share, "owner": round(owner_share, 2)}, "fraction",
                    f"operator (Saur Mitra) {mitra_share * 100:.0f}%, platform {platform_share * 100:.0f}%, "
                    f"owner or FPO {owner_share * 100:.0f}% before upkeep", const)
    n["owner_income"] = _e("Owner or FPO income", m(D, "owner_fpo_income_rs"), "₹/yr",
                           f"₹{m(D, 'owner_fpo_income_rs'):,.0f} a year with a paid operator", proof)
    n["operator_income"] = _e("Operator income", m(D, "saur_mitra_rs_per_month"), "₹/month",
                              f"₹{m(D, 'saur_mitra_rs_per_month'):,.0f} a month", proof)
    n["payback"] = _e("Payback", m(D, "payback_years"), "years", f"{m(D, 'payback_years'):.1f} years", proof)
    # ---- Method ----
    n["sim_scale"] = _e("Simulation", runs, "sim-years per policy",
                        f"{runs} simulated years per policy ({p['setup']['seeds']} villages × held-out weather of "
                        f"{', '.join(map(str, p['setup']['years']))}), {p['setup']['households']} households, {area_ha} ha", proof)
    n["forecast_skill"] = _e("Solar forecast skill vs yesterday's sun", p["forecast"]["skill_vs_persistence"], "fraction",
                             f"{p['forecast']['skill_vs_persistence'] * 100:.0f}% lower pinball loss than persistence", proof)
    if ev.get("agent"):
        a = ev["agent"]
        n["nlu_latency"] = _e("Reply time of the rules-first assistant", a["latency_ms_p50"], "ms",
                              f"{a['latency_ms_p50']:.0f} ms median, offline, on {a['cases']} held-out cases "
                              f"({a['booking_success'] * 100:.0f}% bookings right, {a['wrong_booking_rate'] * 100:.0f}% wrong bookings)",
                              "reports/evals.json")
    return {
        "about": "Canonical numbers. Generated by `make publish` from reports/proof.json, reports/evals.json and "
                 "constants.yaml; the app, README and form notes quote these.",
        "proof_generated_at": p["generated_at"],
        "numbers": n,
    }


def write(p: dict, ev: dict) -> dict:
    out = canonical(p, ev)
    (ROOT / "reports" / "numbers.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    return out


if __name__ == "__main__":
    proof = json.loads((ROOT / "reports" / "proof.json").read_text())
    evp = ROOT / "reports" / "evals.json"
    write(proof, json.loads(evp.read_text()) if evp.exists() else {})
    print("wrote reports/numbers.json")
