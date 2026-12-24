"""One canonical numbers file: reports/numbers.json.

Every number the app, the README, the deck and the form notes quote is copied from here. Each entry is read from
a file in reports/ or from constants.yaml, or is one line of arithmetic on those
values, and names where it came from. Nothing is typed in by hand.

`compare` is the one table every page shows: the pump that waters only its owner's land, the pump whose owner sells
water by the hour, and the same pump on SinchaiSlot."""

from __future__ import annotations

import json
from pathlib import Path

from sinchai_schemas import constants as C
from sinchai_schemas.money import inr

ROOT = Path(__file__).resolve().parents[3]
PROOF, CONST = "reports/proof.json", "constants.yaml"
WAYS = {"A": "Owner's own land only", "B": "Sold by the hour", "D": "SinchaiSlot"}


def _e(label: str, value, unit: str, text: str, source: str, how: str = "", **extra) -> dict:
    return {"label": label, "value": value, "unit": unit, "text": text, "source": source, "how": how, **extra}


def near(x: float, step: int = 1000) -> str:
    """₹44,668 is a precision the simulation does not have: say about ₹45,000."""
    return inr(round(x / step) * step)


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def narrate(proof: dict) -> list[str]:
    """The limits, written from the numbers so that no sentence can go stale."""
    pol, g, cash = proof["policies"], proof["gains"], proof["money"]
    p50 = lambda k, m: pol[k][m]["p50"]  # noqa: E731
    out = []
    if "C+loads" in pol:
        d, f = g["solar_m3_D_vs_Cloads"]["p50"], g["full_service_D_vs_C"]
        out.append(f"The planner does not pump more water. A metered pump with the same machines and a simple queue pumps "
                   f"{abs(d) * 100:.1f}% {'more' if d < 0 else 'less'}. What planning changes is who can rely on it: "
                   f"{pct(p50('D', 'full_service_share'))} of fields finished in time against {pct(p50('C+loads', 'full_service_share'))}, more in "
                   f"{f['better_in']} of {f['n']} village-years, and {pct(p50('D', 'half_watered_share'))} left half watered against "
                   f"{pct(p50('C+loads', 'half_watered_share'))}.")
    ours = next(t for t in cash["tariffs"] if t["tariff"] == C.get("sinchaislot_tariff_rs_per_m3"))
    out.append(f"An owner who already sells water by the hour does not get rich on this. At ₹{ours['tariff']:.2f} per m³ they keep "
               f"about {inr(round(ours['owner_cash_rs'], -3))} a year against {inr(round(cash['hourly_seller_cash_rs'], -3))} today, before the cost of the kit; the two are "
               f"equal at ₹{cash['tariff_that_equals_hourly_selling']:.2f}. The gain goes to the farmers, and to owners whose pump waters only "
               f"their own land today.")
    out.append(f"Peak weeks stay short: {p50('D', 'no_solar_share') * 100:.0f}% of requests get no solar water and go to a diesel pump "
               f"({p50('B', 'no_solar_share') * 100:.0f}% when water is sold by the hour).")
    if "D-persistence" in pol:
        f, more = g["full_service_D_vs_Dpersistence"]["p50"], g["full_service_Doracle_vs_D"]["p50"]
        fields = "it finishes no more fields" if abs(f) < 0.005 else f"it changes finished fields by {f * 100:+.1f} points"
        out.append(f"The solar forecast is worth little over planning on yesterday's sun: {fields} and the mill grinds "
                   f"{g['mill_D_vs_Dpersistence']['p50'] * 100:.0f}% more flour. Even a perfect forecast would add only "
                   f"{more * 100:.1f} points of finished fields.")
    half = next((r for r in proof["what_if"] if r["point"] == "50% of buyers gone"), None)
    if half:
        out.append(f"Cheap farm power is the biggest risk. If half of the buyers get their own connection the owner keeps about "
                   f"{inr(round(half['owner_cash_rs'], -3))} a year. We would start where there is no farm line yet.")
    return out


def compare(p: dict) -> list[dict]:
    pol = p["policies"]
    m = lambda k, key: pol[k][key]["p50"]  # noqa: E731
    diesel = p["headline"]["diesel_rs_per_m3"]

    def row(label: str, note: str, values: tuple[float, float, float], fmt) -> dict:
        return {"label": label, "note": note, **{k: {"value": round(v, 3), "text": fmt(v)} for k, v in zip("ABD", values, strict=True)}}

    share = lambda key: (m("A", key), m("B", key), m("D", key))  # noqa: E731
    return [
        row("Hours the pump runs in a year", "water only", share("pump_h"), lambda v: f"{round(v, -1):,.0f}"),
        row("Sun put to work", "of what the panels can give in a year", share("solar_share_used"), pct),
        row("What a farmer pays", f"per m³; hired diesel pump ₹{diesel:.2f} where the solar pump is not shared",
            (diesel, m("B", "farmer_rs_per_m3_solar"), m("D", "farmer_rs_per_m3_solar")), lambda v: f"₹{v:.2f}"),
        row("Farmers' fields finished in time", "at least 95% of the water the field needed, from the sun",
            (0.0, m("B", "full_service_share"), m("D", "full_service_share")), pct),
        row("Diesel not burned", "litres per hectare a year", share("diesel_l_avoided_per_ha"), lambda v: f"{v:,.0f} L"),
        row("Farmers save", "per hectare a year, against hired diesel water",
            (0.0, m("B", "farmers_save_rs_per_ha"), m("D", "farmers_save_rs_per_ha")), lambda v: near(v, 100)),
        row("The owner keeps", "cash a year after upkeep, helper and our fee; water on their own land not counted",
            share("owner_cash_rs"), near),
    ]


def canonical(p: dict, ev: dict, fw: dict | None = None, consent: dict | None = None) -> dict:
    pol, g, cash, fc = p["policies"], p["gains"], p["money"], p["field_check"]
    A, B, Q, D = pol["A"], pol["B"], pol["C+loads"], pol["D"]
    m = lambda way, k: way[k]["p50"]  # noqa: E731
    flow = C.get("pump_rated_flow_m3h")
    tariff = C.get("sinchaislot_tariff_rs_per_m3")
    diesel_h, diesel_m3 = C.get("diesel_water_rs_per_hour"), p["headline"]["diesel_rs_per_m3"]
    hourly_m3 = m(B, "farmer_rs_per_m3_solar")
    ours = next(t for t in cash["tariffs"] if t["tariff"] == tariff)
    litres = [d["litres_avoided"] for d in cash["diesel"]]
    cheaper = [d["cheaper"] for d in cash["diesel"]]
    kit, owner = p["bom"]["total_rs"], m(D, "owner_cash_rs")
    setup = p["setup"]

    n: dict[str, dict] = {}
    # ---- Price: one price everywhere ----
    n["price_solar"] = _e("Farmer price for solar water", tariff, "₹/m³", f"₹{tariff:.2f}/m³ (₹{tariff * flow:.0f} for an hour in full sun)",
                          CONST, f"Our tariff, the middle of the ₹3 to ₹4 a per-m³ operator charges; {flow:.0f} m³ is an hour in full sun")
    n["price_diesel"] = _e("Diesel water price", diesel_m3, "₹/m³", f"₹{diesel_m3:.2f}/m³ (₹{diesel_h:.0f} an hour in Chakhaji, Samastipur)",
                           f"{CONST} (field paper)", f"₹{diesel_h:.0f}/h ÷ {C.get('diesel_pump_flow_m3h')} m³/h, the flow being our estimate")
    n["price_cheaper"] = _e("Cheaper than diesel", ours["cheaper_than_diesel"], "fraction",
                            f"{pct(ours['cheaper_than_diesel'])} cheaper than diesel per m³", CONST, "1 − solar ÷ diesel",
                            range_text=f"{pct(min(cheaper))} to {pct(max(cheaper))} across diesel pumps of 15 to 30 m³/h and the two published prices")
    n["price_hourly_seller"] = _e("Solar water sold by the hour today", round(hourly_m3, 2), "₹/m³",
                                  f"₹{hourly_m3:.2f}/m³ over the year (₹{C.get('solar_water_rs_per_hour')} an hour)", f"{PROOF} policy B; {CONST}",
                                  "An hour costs the same under cloud, when it gives less water")
    n["price_vs_hourly"] = _e("Cheaper than hourly solar water", ours["cheaper_than_hourly_solar"], "fraction",
                              f"{pct(ours['cheaper_than_hourly_solar'])} less than the same solar water sold by the hour", PROOF)
    # ---- Who can rely on the sun ----
    n["solar_used"] = _e("Solar energy put to work", m(D, "solar_share_used"), "fraction",
                         f"{pct(m(D, 'solar_share_used'))} of the sun the panels can give", PROOF,
                         f"useful kWh ÷ PV kWh available, middle of {setup['runs_per_policy']} simulated years",
                         baseline=m(B, "solar_share_used"),
                         baseline_text=f"{pct(m(B, 'solar_share_used'))} when the owner sells by the hour; {pct(m(A, 'solar_share_used'))} when the pump "
                         "waters only the owner's land")
    n["ceew_baseline"] = _e("Published use of solar pumps", C.get("ceew_solar_pump_utilisation"), "fraction",
                            f"{pct(C.get('ceew_solar_pump_utilisation'))} (CEEW, 1,131 pumps in Chhattisgarh)", f"{CONST} (CEEW)",
                            "Context, not a Bihar baseline")
    n["utilisation"] = _e("Useful solar energy per kWp", m(D, "utilisation_kwh_per_kwp"), "kWh/kWp/yr",
                          f"{m(D, 'utilisation_kwh_per_kwp'):,.0f} kWh per kWp a year against {m(B, 'utilisation_kwh_per_kwp'):,.0f} by the hour", PROOF)
    n["finished"] = _e("Farmers' fields finished in time with solar water", m(D, "full_service_share"), "fraction",
                       f"{pct(m(D, 'full_service_share'))} of farmers' fields finished in time, against {pct(m(B, 'full_service_share'))} by the hour",
                       PROOF, "at least 95% of the water the field needed", baseline=m(B, "full_service_share"),
                       better_in=f"{g['full_service_D_vs_B']['better_in']} of {g['full_service_D_vs_B']['n']} village-years")
    n["half_watered"] = _e("Fields left half watered", m(D, "half_watered_share"), "fraction",
                           f"{pct(m(D, 'half_watered_share'))} of fields left half watered, against {pct(m(Q, 'half_watered_share'))} with the same "
                           f"machines and a plain queue", PROOF)
    n["promises_kept"] = _e("Promises kept", m(D, "promises_kept"), "fraction",
                            f"{pct(m(D, 'promises_kept'))} of the fields it promised were finished in time", PROOF,
                            "A field is promised only if the coming days' sun, taken at 80%, can finish it")
    n["no_solar"] = _e("Requests that get no solar water", m(D, "no_solar_share"), "fraction",
                       f"{pct(m(D, 'no_solar_share'))} of requests get no solar water in the busiest weeks and go to a diesel pump", PROOF,
                       baseline=m(B, "no_solar_share"))
    n["tenants"] = _e("Tenants against owner-farmers", m(D, "tenant_parity"), "ratio",
                      f"a tenant's field gets {m(D, 'tenant_parity'):.2f} times the share of its need that an owner-farmer's gets", PROOF)
    # ---- What the machines do, what the planner does ----
    n["gain_from_loads"] = _e("Gain from the mill and the cutter", round(m(D, "solar_share_used") - m(pol["D-water-only"], "solar_share_used"), 3),
                              "fraction of the sun", f"the flour mill and the chaff cutter lift the sun used from "
                              f"{pct(m(pol['D-water-only'], 'solar_share_used'))} to {pct(m(D, 'solar_share_used'))}", PROOF)
    n["planner_vs_queue"] = _e("Planner against a plain queue", g["solar_m3_D_vs_Cloads"]["p50"], "fraction",
                               f"{g['solar_m3_D_vs_Cloads']['p50'] * 100:+.1f}% water pumped against the same machines and a plain queue",
                               PROOF, "Same pump, same machines, first come first served")
    f = g["full_service_D_vs_C"]
    n["planner_fields"] = _e("What the planner adds for farmers", round(f["p50"], 3), "fraction of fields",
                             f"{pct(m(D, 'full_service_share'))} of fields finished in time, against {pct(m(Q, 'full_service_share'))} with the same "
                             "machines and a plain queue", PROOF, better_in=f"{f['better_in']} of {f['n']} village-years")
    n["replans"] = _e("Re-plans a year", m(D, "replans"), "count", f"about {m(D, 'replans'):.0f} re-plans a year when the sun misses the forecast", PROOF)
    # ---- Diesel, carbon, water ----
    dl, dl_ha = m(D, "diesel_l_avoided"), m(D, "diesel_l_avoided_per_ha")
    n["diesel_avoided"] = _e("Diesel not burned, per pump", dl, "L/yr", f"about {round(dl, -2):,.0f} L a year per pump", PROOF,
                             f"solar water ÷ {C.get('diesel_pump_flow_m3h')} m³/h × {C.get('diesel_l_per_hour_5hp')} L/h",
                             range_text=f"{min(litres):,} to {max(litres):,} L for diesel pumps of 30 down to 15 m³/h", baseline=m(B, "diesel_l_avoided"))
    n["diesel_per_ha"] = _e("Diesel not burned, per hectare", dl_ha, "L/ha/yr",
                            f"{dl_ha:,.0f} L per hectare a year, against {m(A, 'diesel_l_avoided_per_ha'):,.0f} L when the pump waters only its owner's land",
                            PROOF)
    n["co2_avoided"] = _e("CO₂ not emitted, per pump", m(D, "co2_kg_avoided"), "kg/yr", f"about {m(D, 'co2_kg_avoided') / 1000:.1f} tonnes of CO₂ a year per pump",
                          PROOF, f"{C.get('co2_kg_per_l_diesel')} kg per litre of diesel (India GHG Program)")
    n["groundwater"] = _e("Groundwater drawn", m(D, "solar_abstraction_mm"), "mm/yr",
                          f"{m(D, 'solar_abstraction_mm'):.0f} mm a year from the solar pump, inside the {C.get('seasonal_budget_mm')} mm the cap allows in a safe block",
                          f"{PROOF}; {CONST}", "The cap is our calculation from CGWB's district figures, stricter in stressed blocks")
    # ---- Money ----
    n["farmers_save"] = _e("Farmers save, per hectare", m(D, "farmers_save_rs_per_ha"), "₹/ha/yr",
                           f"about {near(m(D, 'farmers_save_rs_per_ha'), 100)} per hectare a year against hired diesel water", PROOF,
                           baseline=m(B, "farmers_save_rs_per_ha"),
                           baseline_text=f"{near(m(B, 'farmers_save_rs_per_ha'), 100)} when the water is sold by the hour")
    n["owner_income"] = _e("The owner keeps", owner, "₹/yr", f"about {near(owner)} a year in cash", PROOF,
                           "Sales less upkeep, a helper for the machines and our fee; water on the owner's own land not counted",
                           baseline=m(B, "owner_cash_rs"), baseline_text=f"about {near(m(B, 'owner_cash_rs'))} when the owner sells by the hour; "
                           "nothing when the pump waters only the owner's land")
    n["kit"] = _e("The kit on an existing pump", kit, "₹", f"about {near(kit)} with 18% GST", "docs/schneider/bom.yaml",
                  f"Listed parts {inr(p['bom']['listed_rs'])} and allowances {inr(p['bom']['allowance_rs'])}, before tax; no vendor quote yet")
    n["payback"] = _e("Payback of the kit", ours["kit_paid_back_years"], "years",
                      f"{ours['kit_paid_back_years']:.1f} years for an owner whose pump waters only their own land today", PROOF, "kit ÷ cash a year")
    n["break_even"] = _e("Price that equals selling by the hour", cash["tariff_that_equals_hourly_selling"], "₹/m³",
                         f"at ₹{cash['tariff_that_equals_hourly_selling']:.2f}/m³ an owner earns the same as by selling hours", PROOF)
    n["without_machines"] = _e("The owner keeps, with no mill or cutter", cash["no_machine_owner_cash_rs"], "₹/yr",
                               f"about {near(cash['no_machine_owner_cash_rs'])} a year from water alone", PROOF)
    n["platform_fee"] = _e("Our fee", C.get("platform_fee_rs_per_month"), "₹/month", f"₹{C.get('platform_fee_rs_per_month')} a month, flat, per pump", CONST)
    n["hired_operator"] = _e("With a hired operator", m(D, "saur_mitra_rs_per_month"), "₹/month",
                             f"a hired Saur Mitra earns about {near(m(D, 'saur_mitra_rs_per_month'), 100)} a month and the group keeps about "
                             f"{near(m(D, 'hired_operator_cash_rs'))} a year", PROOF, f"{pct(C.get('saur_mitra_revenue_share'))} of sales")
    # ---- Method ----
    pr = fc["predicted"]
    n["field_check"] = _e("Check against real pumps", pr["correlation_of_hours_across_pumps"], "correlation",
                          f"hours sold by {len(fc['pumps'])} real pumps in 2017-18: correlation {pr['correlation_of_hours_across_pumps']:.2f}, "
                          f"average error {pct(pr['mean_error_per_pump'])}, worst {pct(pr['worst_error_per_pump'])}", "reports/field_check.json",
                          "One number is fitted, to the total only")
    lo, hi = C.get("bihar_owner_pump_hours_low"), C.get("bihar_owner_pump_hours_high")
    logged = sum(x["logged_h"] for x in fc["pumps"]) / len(fc["pumps"])
    n["hours_today"] = _e("Hours a subsidised solar pump runs in Bihar", [lo, hi], "h/yr", f"{lo} to {hi} hours a year", f"{CONST} (India Forum)",
                          "Pumps given out one to a farmer, who waters mostly their own land")
    n["hours_check"] = _e("Hours, simulated against published", round(m(A, "pump_h")), "h/yr",
                          f"{m(A, 'pump_h'):.0f} hours for the owner's land only (published: {lo} to {hi}) and {m(B, 'pump_h'):,.0f} when sold by the "
                          f"hour (sellers' logs: {logged:.0f} on average)", f"{PROOF}; {CONST}; reports/field_check.json",
                          "The first of these was not fitted to anything")
    n["sim_scale"] = _e("Simulation", setup["runs_per_policy"], "years for each way",
                        f"{setup['runs_per_policy']} years for each way of running the pump: {setup['villages']} villages built from {setup['real_pumps']} real pumps, "
                        f"on the real weather of {' and '.join(map(str, setup['years']))}", PROOF)
    n["forecast_skill"] = _e("Solar forecast against yesterday's sun", p["forecast"]["skill_vs_persistence"], "fraction",
                             f"{pct(p['forecast']['skill_vs_persistence'])} lower error than using yesterday's sun", PROOF,
                             f"pinball loss over {p['forecast']['n_test_hours']:,} held-out hours")
    if ev.get("agent"):
        a = ev["agent"]
        n["nlu_latency"] = _e("Reply time of the assistant", a["latency_ms_p50"], "ms",
                              f"{a['latency_ms_p50']:.0f} ms in the middle case, with no internet, on {a['cases']} test conversations", "reports/evals.json")
    if consent:
        said_no, wrong = sum(c["must_not_book"] for c in consent.values()), sum(c["wrong_bookings"] for c in consent.values())
        n["consent"] = _e("Bookings without a clear yes", wrong, "bookings", f"{wrong} of {said_no} sentences that were not a yes led to a booking, "
                          "in four languages, on first contact with the sentences", "reports/consent_first_runs.json",
                          "Written by someone who had not seen the code; when unsure it asks again")
    if fw:
        ok = sum(r["passed"] for r in fw["results"])
        n["firmware"] = _e("Controller rules tested", ok, "rules", f"{ok} of {len(fw['results'])} controller rules hold on the real firmware in an emulator",
                           "reports/firmware.json", fw["not_shown"])
    return {
        "about": "Canonical numbers. Generated by `make publish` from reports/proof.json, reports/evals.json, reports/firmware.json and "
                 "constants.yaml; the app, README, deck and form notes quote these.",
        "proof_generated_at": p["generated_at"],
        "ways": WAYS,
        "compare": compare(p),
        "numbers": n,
        "limits": narrate(p),
    }


def _read(name: str) -> dict:
    f = ROOT / "reports" / name
    return json.loads(f.read_text()) if f.exists() else {}


def write(p: dict, ev: dict) -> dict:
    out = canonical(p, ev, _read("firmware.json"), _read("consent_first_runs.json"))
    (ROOT / "reports" / "numbers.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    return out


if __name__ == "__main__":
    write(_read("proof.json"), _read("evals.json"))
    print("wrote reports/numbers.json")
