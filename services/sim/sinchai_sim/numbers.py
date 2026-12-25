"""One canonical numbers file: reports/numbers.json.

Every number the app, the README, the deck and the form notes quote is copied from here. Each entry is read from
a file in reports/ or from constants.yaml, or is one line of arithmetic on those
values, and names where it came from. Nothing is typed in by hand.

`compare` is the one table every page shows: the pump that waters only its owner's land, the pump whose owner sells
water by the hour, and the same pump on SinchaiSlot."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import correlation

from sinchai_schemas import constants as C
from sinchai_schemas.money import inr

ROOT = Path(__file__).resolve().parents[3]
PROOF, CONST = "reports/proof.json", "constants.yaml"
WAYS = {"A": "Owner's own land only", "B": "Sold by the hour", "D": "SinchaiSlot"}
SAME_MACHINES = {"B+loads": "Sold by the hour", "C+loads": "Sold per m³, whoever asks first", "N": "Our three rules, in a notebook", "D": "SinchaiSlot"}


def _e(label: str, value, unit: str, text: str, source: str, how: str = "", **extra) -> dict:
    return {"label": label, "value": value, "unit": unit, "text": text, "source": source, "how": how, **extra}


def near(x: float, step: int = 1000) -> str:
    """₹44,668 is a precision the simulation does not have: say about ₹45,000."""
    return inr(round(x / step) * step)


def pct(x: float, d: int = 0) -> str:
    return f"{x * 100:.{d}f}%"


def helps_from(sizes: list[dict]) -> float | None:
    """The land in hectares from which on our rules finish more fields than a plain queue, at this pump and at every bigger one."""
    out = None
    for x in sorted(sizes, key=lambda x: -x["ha"]):
        if x["finished"]["D"] - x["finished"]["C+loads"] < 0.01:
            break
        out = x["ha"]
    return out


def narrate(proof: dict) -> list[str]:
    """The limits, written from the numbers so that no sentence can go stale. First what can stop us, then what we found out
    about our own rules."""
    pol, g, cash = proof["policies"], proof["gains"], proof["money"]
    p50 = lambda k, m: pol[k][m]["p50"]  # noqa: E731
    back = {r["key"]: r for r in cash["payback"]}
    point = lambda text: next((r for r in proof["what_if"] if r["point"] == text), None)  # noqa: E731
    out: dict[str, str] = {"village": "It has not run in a village. The farmers, the drive and the phone line in the demo are simulated."}
    half = point("50% of buyers gone")
    if half:
        out["power"] = (f"Cheap farm power is the biggest risk. The state counts {C.get('bihar_farm_connections') / 1e5:.2f} lakh farm connections at "
                        f"₹{C.get('bihar_farm_tariff_rs_per_kwh')} a unit, and {C.get('bihar_farm_feeders_done'):,} of {C.get('bihar_farm_feeders_planned'):,} planned farm lines are built "
                        "(its own page, without a date). If half of the buyers get their own connection the owner keeps about "
                        f"{inr(round(half['owner_cash_rs'], -3))} a year. We would start only where no farm line is in reach.")
    small = next((x for x in proof["by_size"] if x["pump"] == "small group"), None)
    if small:
        first = back["first_small"]["cash_rs"]
        out["size"] = (f"A small group needs no planner. With {small['ha']:g} ha and {small['families']} families a plain queue finishes {pct(small['finished']['C+loads'])} of fields and we "
                       f"{pct(small['finished']['D'])}, and water alone {'does not cover the upkeep' if first < 0 else f'leaves the owner {near(first)} a year'}. Our rules finish more fields from about "
                       f"{helps_from(proof['by_size']):.0f} ha on.")
    out["evening"] = ("Two complaints of today's buyers stay. Vegetables want water in the evening, and without a tank no solar pump gives any. And the loose pipe from the outlet to the field "
                      "loses water that the farmer has paid for, because the meter stands at the pump (field paper, p. 13). The pilot counts both.")
    acre = C.get("bihar_diesel_subsidy_rs_per_acre_irrigation")
    out["subsidy"] = (f"In the rains diesel can be cheaper than we are. In 2026 the state gave ₹{acre} an acre back for a watering with diesel in that season, up to {C.get('bihar_diesel_subsidy_max_irrigations')} times. "
                      "Little of our water falls into that season.")
    out["rivals"] = ("Pumps compete. In the village of the field paper seven solar pumps sell water and most buyers changed the seller from one year to the next. Our simulation gives every "
                     "pump its own buyers and sends whoever we refuse to a diesel pump.")
    if "N" in pol and "C+loads" in pol:
        out["rules"] = (f"The rules do the work, and a notebook can keep them: {pct(p50('N', 'full_service_share'))} of fields finished against our {pct(p50('D', 'full_service_share'))}, and no fee. "
                        "We are the person who keeps it. A village that has one should take the notebook.")
        if "bought_water_share" in pol["D"]:
            queue, ours = p50("C+loads", "bought_water_share"), p50("D", "bought_water_share")
            out["water"] = (f"A plain queue delivers {'more' if queue > ours else 'less'} water: {pct(queue, 1)} of what was asked for, ours {pct(ours, 1)}. Our rules finish more fields, the small ones above all. Counted by "
                            f"area we finish {pct(p50('D', 'finished_area_share'))} and the queue {pct(p50('C+loads', 'finished_area_share'))}.")
        out["big"] = (f"The biggest fields lose. Of the biggest quarter {pct(p50('D', 'biggest_quarter_no_solar_share'))} get no solar water, against "
                      f"{pct(p50('C+loads', 'biggest_quarter_no_solar_share'))} in a queue, because a big field seldom fits between the others in three days. Of the "
                      f"smallest quarter {pct(p50('D', 'smallest_quarter_full_share'))} are finished, against {pct(p50('C+loads', 'smallest_quarter_full_share'))}.")
        out["peak"] = (f"Saying no costs something. {pct(p50('D', 'no_solar_share'))} of requests get no solar water, in the busiest weeks; without the yes or no it would be "
                       f"{pct(p50('D-no-promise', 'no_solar_share'))}. In return {pct(p50('D', 'half_watered_share'))} are left half watered and not {pct(p50('D-no-promise', 'half_watered_share'))}, "
                       "and whoever hears a no hears it in time to hire another pump.")
        out["money"] = (f"An owner who only wants money should sell by the hour and add the mill: that brings about {near(p50('B+loads', 'owner_cash_rs'))} a year, a price per m³ and a plain queue "
                        f"{near(p50('C+loads', 'owner_cash_rs'))}, ours {near(p50('D', 'owner_cash_rs'))}, after a fee of {inr(12 * C.get('platform_fee_rs_per_month'))}. The rest of the difference to the "
                        f"hourly seller stays with the farmers, who pay less, and {pct(p50('D', 'full_service_share'))} of fields are finished instead of {pct(p50('B+loads', 'full_service_share'))}.")
    any_flow = next((r for r in proof["sweeps"].get("any_flow", [])), None)
    if any_flow:
        base = next(r for r in proof["sweeps"]["base"] if r["policy"] == "B")
        ours = next(r for r in proof["sweeps"]["base"] if r["policy"] == "D")
        out["any_flow"] = (f"We let an hourly seller stop when the sun gives less than {pct(C.get('hourly_min_flow_share'))} of the full flow. One who sells at any flow "
                           f"finishes {pct(any_flow['full_service_share'])} of fields instead of {pct(base['full_service_share'])}, and keeps {near(any_flow['owner_cash_rs'])} a year without any machine. In the same seven "
                           f"villages and one year ours finishes {pct(ours['full_service_share'])} and leaves the owner {near(ours['owner_cash_rs'])}. The farmer pays such a seller the full hour for a trickle.")
    noon, hour = C.get("sinchaislot_tariff_rs_per_m3") * C.get("pump_rated_flow_m3h"), C.get("solar_water_rs_per_hour")
    out["noon"] = (f"At noon our water is not cheaper. An hour in full sun costs ₹{noon:.0f} with us and ₹{hour:.0f} from a seller by the hour; under cloud ours costs less, and over the year "
                   f"{pct(1 - p50('D', 'farmer_rs_per_m3_solar') / p50('B', 'farmer_rs_per_m3_solar'))} less. Whoever can choose will buy the noon hours there.")
    lost = point("25% of buyers gone")
    if lost:
        out["payment"] = (f"We ask for the money before the water, or after the harvest for a small fee. Most sellers in the field paper take about "
                          f"{pct(C.get('paid_at_watering_share'))} at the watering and the rest later, and one who insists on it at once was among those who lost most buyers. If our rule "
                          f"sends every fourth buyer away, the owner keeps about {near(lost['owner_cash_rs'])}.")
    two, grain = back["step_two"], point("85 kg a day at the mill")
    out["machine"] = (f"The mill does not pay for the big kit by itself. Step two brings about {near(two['cash_rs'])} a year more for {near(two['rs'])}: {two['years']:.0f} years"
                      + (f", or {two['rs'] / (grain['owner_cash_rs'] - cash['no_machine_owner_cash_rs']):.0f} where {grain['point'].split(' a day')[0]} of grain come a day and not {C.get('mill_demand_kg_per_day')}" if grain else "")
                      + f". And few owners run a second machine from a solar pump: {C.get('uspc_owners_running_other_machines')} of {C.get('uspc_owners_surveyed')} in a survey of 2023.")
    if "D-persistence" in pol:
        f, more = g["full_service_D_vs_Dpersistence"]["p50"], g["full_service_Doracle_vs_D"]["p50"]
        fields = "it finishes no more fields" if abs(f) < 0.005 else f"it changes finished fields by {f * 100:+.1f} points"
        perfect = "finish no more either" if more < 0.005 else f"add only {more * 100:.1f} points of finished fields"
        out["forecast"] = (f"The solar forecast is worth little over planning on yesterday's sun: {fields} and the mill grinds "
                           f"{g['mill_D_vs_Dpersistence']['p50'] * 100:.0f}% more flour. Even a perfect forecast would {perfect}.")
    start = {r["buyers"]: r for r in cash.get("slow_start", [])}
    if start:
        full, half = start["every buyer"], start["half of the buyers"]
        years = lambda y: "never" if y is None or y > 30 else f"in {y:.1f} years"  # noqa: E731
        out["buyers"] = (f"Step one lives on its buyers. With every buyer from the first day it is paid back {years(full['owner_years'])}; with half of them {years(half['owner_years'])}, and if an operator takes a quarter of "
                         f"the sales as well, {years(half['hired_years'])}. Against the notebook it is never paid back.")
    order = ("village", "buyers", "power", "evening", "size", "rules", "machine", "big", "water", "peak", "subsidy", "rivals", "payment", "noon", "money", "any_flow", "forecast")
    return [out[k] for k in order if k in out]


def compare(p: dict) -> list[dict]:
    pol = p["policies"]
    m = lambda k, key: pol[k][key]["p50"]  # noqa: E731
    diesel, cash = p["headline"]["diesel_rs_per_m3"], p["money"]
    same_price = next((c for c in cash["choices"] if c["key"] == "step_one_at_hourly_price"), None)

    def row(label: str, note: str, values: tuple[float | None, float, float], fmt) -> dict:
        return {"label": label, "note": note, **{k: {"value": None, "text": "–"} if v is None else {"value": round(v, 3), "text": fmt(v)} for k, v in zip("ABD", values, strict=True)}}

    share = lambda key: (m("A", key), m("B", key), m("D", key))  # noqa: E731
    return [
        row("Hours the pump runs in a year", "water only", share("pump_h"), lambda v: f"{round(v, -1):,.0f}"),
        row("Sun put to work", "of what the panels can give in a year, by water alone", (m("A", "solar_share_used"), m("B", "solar_share_used"), m("D-water-only", "solar_share_used")), pct),
        row("What a farmer pays", f"per m³; hired diesel pump ₹{diesel:.2f} where the solar pump is not shared",
            (diesel, m("B", "farmer_rs_per_m3_solar"), m("D", "farmer_rs_per_m3_solar")), lambda v: f"₹{v:.2f}"),
        row("Farmers' fields finished in time", "at least 95% of the water the field needed, from the sun",
            (0.0, m("B", "full_service_share"), m("D", "full_service_share")), pct),
        row("Diesel not burned", "litres per hectare a year, only on fields that buy water", share("diesel_l_avoided_per_ha"), lambda v: f"{v:,.0f} L"),
        row("Farmers save", "per hectare a year, against hired diesel water",
            (0.0, m("B", "farmers_save_rs_per_ha"), m("D", "farmers_save_rs_per_ha")), lambda v: near(v, 100)),
        row("The owner keeps, from water alone", "cash a year after upkeep and our fee; water on their own land not counted"
            + (f". At the hourly seller's average price ours would leave {near(same_price['owner_cash_rs'])}" if same_price else ""),
            (m("A", "owner_cash_rs"), m("B", "owner_cash_rs"), m("D-water-only", "owner_cash_rs")), near),
        row("The owner keeps, with a mill and a cutter as well", f"for about {near(cash['kit_rs'] + p['bom']['machines_rs'])} of equipment, a helper paid",
            (None, m("B+loads", "owner_cash_rs"), m("D", "owner_cash_rs")), near),
    ]


def same_machines(p: dict) -> list[dict]:
    """The three ways of selling with the same pump, mill and cutter: what is left is the way of selling."""
    pol = p["policies"]

    def row(label: str, note: str, key: str, fmt) -> dict:
        return {"label": label, "note": note, **{w: {"value": round(pol[w][key]["p50"], 3), "text": fmt(pol[w][key]["p50"])} for w in SAME_MACHINES}}

    return [
        row("Farmers' fields finished in time", "at least 95% of the water the field needed, from the sun", "full_service_share", pct),
        *([row("The same, by area", "a big field counts for more than a small one", "finished_area_share", pct),
           row("Water delivered", "of all the water that was asked for", "bought_water_share", pct)] if "bought_water_share" in pol["D"] else []),
        row("Fields left half watered", "these farmers still have to hire a diesel pump", "half_watered_share", pct),
        row("Requests that get no solar water", "they were told no, or the sun was not enough", "no_solar_share", pct),
        row("What a farmer pays", "per m³ of solar water", "farmer_rs_per_m3_solar", lambda v: f"₹{v:.2f}"),
        row("A farming family saves", "a year, against hired diesel water", "farmers_save_rs_per_household", lambda v: near(v, 10)),
        row("Diesel not burned", "litres a year per pump", "diesel_l_avoided", lambda v: f"{round(v, -1):,.0f} L"),
        row("The owner keeps, running the pump", "cash a year after upkeep and a helper; with us also after our fee", "owner_cash_rs", near),
        row("A group keeps, with an operator paid a quarter of the sales", "the same upkeep, and our fee with us", "hired_operator_cash_rs", near),
    ]


def by_land_alone() -> dict:
    """The plainest guess: every hectare needs the same hours. How close does that come to the seven logs?"""
    pumps = C.get("field_pumps")
    ha, logged = [x["winter_ha"] + x["summer_ha"] for x in pumps], [x["hours"] for x in pumps]
    guess = [a * sum(logged) / sum(ha) for a in ha]
    return {"error": sum(abs(g / h - 1) for g, h in zip(guess, logged, strict=True)) / len(pumps), "correlation": correlation(ha, logged)}


def _group_choices(cash: dict) -> dict:
    """What the group of the field paper can do with its pump, side by side: hand it out on contract, sell by the hour, keep our rules in a
    notebook, or take step one. The per-m3 ways also at the price the hourly seller gets, so that only the way of selling differs."""
    by = {c["key"]: c for c in cash["choices"]}
    rent, hours, an_hour = C.get("group_pump_contract_rs_per_year"), C.get("group_pump_hours_contract"), C.get("solar_water_rs_per_hour")
    per_hour, fixed = C.get("field_paper_running_rs_per_hour"), C.get("field_paper_running_rs_per_year")
    earned, needs = hours * (an_hour - per_hour) - fixed, (rent + fixed) / (an_hour - per_hour)
    fee = 12 * C.get("platform_fee_rs_per_month")
    hourly, paper, paper_same, box, box_same = (by[k] for k in ("hourly", "notebook", "notebook_at_hourly_price", "step_one", "step_one_at_hourly_price"))
    rows = [{"key": "contract", "what": "Hand the pump out on contract", "kit_rs": 0, "price": "by the hour", "finished": None, "group_cash_rs": rent, "farmers_save_rs": None,
             "group_text": f"{inr(rent)}, as agreed in 2017-18"}]
    rows += [{**c, "price": f"₹{c['price_rs_per_m3']:.2f}/m³" + (" on average" if c is hourly else ""), "group_text": near(c["group_cash_rs"])} for c in (hourly, paper_same, box_same, paper, box)]
    return _e("What a group can do with its pump", [r["group_cash_rs"] for r in rows], "₹/yr",
              f"with an operator paid a quarter of the sales a group keeps about {near(hourly['group_cash_rs'])} a year by the hour, {near(paper_same['group_cash_rs'])} with our rules in a notebook at the same price and "
              f"{near(box_same['group_cash_rs'])} with step one, which finishes {pct(box_same['finished'])} of fields instead of {pct(hourly['finished'])}; at our ₹{box['price_rs_per_m3']:.2f} it keeps {near(box['group_cash_rs'])} and the farmers save "
              f"{near(box['farmers_save_rs'])} instead of {near(hourly['farmers_save_rs'])}", f"{PROOF}; {CONST}",
              f"The farmer who took the group's pump on contract sold {hours} hours. At ₹{an_hour} an hour and the paper's running costs that left about {near(earned)}, less than the {inr(rent)} agreed; "
              f"it takes some {round(needs, -1):.0f} hours to earn that", rows=rows, contract_rs=rent, contractor_earned_rs=round(earned), contract_needs_h=round(needs),
              gives_up_rs=round(hourly["group_cash_rs"] - box_same["group_cash_rs"]), fee_rs=fee)


def canonical(p: dict, ev: dict, fw: dict | None = None, consent: dict | None = None, asked: dict | None = None) -> dict:
    pol, g, cash, fc = p["policies"], p["gains"], p["money"], p["field_check"]
    A, B, Q, N, D = pol["A"], pol["B"], pol["C+loads"], pol["N"], pol["D"]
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
                          CONST, f"Our tariff, the top of the ₹3 to ₹4 a per-m³ operator charges; {flow:.0f} m³ is an hour in full sun")
    n["price_diesel"] = _e("Diesel water price", diesel_m3, "₹/m³", f"about ₹{diesel_m3:.0f}/m³ (our estimate from the ₹{diesel_h:.0f} an hour paid in Chakhaji, Samastipur)",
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
    years = p["by_year"]
    n["finished_by_year"] = _e("Finished in time, year by year", {y: v["D"]["full_service_share"] for y, v in years.items()}, "fraction",
                               " and ".join(f"{pct(v['D']['full_service_share'])} in {y}" for y, v in years.items()), PROOF,
                               f"From {pct(pol['D']['full_service_share']['p10'])} in the poorest tenth of village-years to {pct(pol['D']['full_service_share']['p90'])} in the best",
                               by_the_hour_text=" and ".join(pct(v["B"]["full_service_share"]) for v in years.values()))
    n["notebook"] = _e("The same rules in a notebook", m(N, "full_service_share"), "fraction",
                       f"{pct(m(N, 'full_service_share'))} of fields finished when the same rules are kept on paper, with last week's water in place of a forecast",
                       PROOF, "No forecast, no optimiser, no new plan during the day; the same pump, mill, cutter and cap", ours=m(D, "full_service_share"))
    W = pol["D-no-promise"]
    n["without_yes"] = _e("The same planner without a yes or no", m(W, "full_service_share"), "fraction",
                          f"without the yes or no the same planner finishes {pct(m(W, 'full_service_share'))} of fields, leaves {pct(m(W, 'half_watered_share'))} half watered and "
                          f"{pct(m(W, 'no_solar_share'))} without solar water; with it {pct(m(D, 'full_service_share'))}, {pct(m(D, 'half_watered_share'))} and {pct(m(D, 'no_solar_share'))}", PROOF,
                          "The promise is there for the answer, and not for more finished fields", half_watered=m(W, "half_watered_share"), no_solar=m(W, "no_solar_share"))
    n["told_time"] = _e("The time told in the morning", m(D, "told_within_hour"), "fraction",
                        f"{pct(m(D, 'told_within_hour'))} of fields get their water within an hour of the time told that morning; {m(D, 'told_for_nothing') * 100:.0f}% "
                        "do not get it that day", PROOF, "Before any second call", notebook=m(N, "told_within_hour"))
    wait = {w["days"]: w for w in p["waits"]}
    n["waits"] = _e("If farmers can wait longer", [w["over_queue"] for w in p["waits"]], "points",
                    "our lead over a plain queue is " + ", ".join(f"{w['over_queue'] * 100:.0f} points {'if they wait' if i == 0 else 'at'} {d} days" for i, (d, w) in enumerate(wait.items())), PROOF,
                    f"{C.get('request_window_days')} days is our assumption", over_hourly=[w["over_hourly"] for w in p["waits"]])
    n["no_solar"] = _e("Requests that get no solar water", m(D, "no_solar_share"), "fraction",
                       f"{pct(m(D, 'no_solar_share'))} of requests get no solar water in the busiest weeks and go to a diesel pump", PROOF,
                       baseline=m(B, "no_solar_share"))
    n["size"] = _e("From which size the rules help", helps_from(p["by_size"]), "ha",
                   f"our rules finish more fields than a plain queue from about {helps_from(p['by_size']):.0f} ha within reach of the pump", PROOF, "Each real pump by the land it waters",
                   rows=p["by_size"])
    three = {r["policy"]: r for r in p["sweeps"]["small_pump"] if "3 HP" in r["point"]}
    n["three_hp"] = _e("A pump of 3 HP", three["D"]["full_service_share"], "fraction",
                       f"on a pump of 3 HP the same 17 farmers get {pct(three['D']['full_service_share'])} of their fields finished, {pct(three['C+loads']['full_service_share'])} with a plain queue, "
                       f"and the owner loses about {near(-three['D']['owner_cash_rs'])} a year, with the mill and the cutter" if three["D"]["owner_cash_rs"] < 0 else "", PROOF,
                       "Seven villages, weather of one year. The pumps given out one to a farmer have 2 to 3 kW, about this size", owner=three["D"]["owner_cash_rs"])
    slow = {(r["point"].split()[0], r["policy"]): r["full_service_share"] for r in p["sweeps"]["moving"]}
    before = {r["policy"]: r["full_service_share"] for r in p["sweeps"]["base"]}
    n["moving"] = _e("If the pipe has to be carried to the next field", [slow["20", k] for k in ("B", "C+loads", "D")], "fraction",
                     f"20 minutes lost between two fields take us from {pct(before['D'])} to {pct(slow['20', 'D'])}, a plain queue from {pct(before['C+loads'])} to {pct(slow['20', 'C+loads'])} "
                     f"and the hourly seller from {pct(before['B'])} to {pct(slow['20', 'B'])} (seven villages, one year)",
                     PROOF, "The same minutes for every seller; one year of weather and seven villages")
    # ---- What the machines do, what the planner does ----
    n["gain_from_loads"] = _e("Gain from the mill and the cutter", round(m(D, "solar_share_used") - m(pol["D-water-only"], "solar_share_used"), 3),
                              "fraction of the sun", f"the flour mill and the chaff cutter lift the sun used from "
                              f"{pct(m(pol['D-water-only'], 'solar_share_used'))} to {pct(m(D, 'solar_share_used'))}", PROOF)
    n["planner_vs_queue"] = _e("Planner against a plain queue", g["solar_m3_D_vs_Cloads"]["p50"], "fraction",
                               f"the planner pumps {abs(g['solar_m3_D_vs_Cloads']['p50']) * 100:.1f}% {'more' if g['solar_m3_D_vs_Cloads']['p50'] > 0 else 'less'} water "
                               "than a plain queue with the same machines",
                               PROOF, "Same pump, same machines, first come first served")
    f = g["full_service_D_vs_C"]
    n["planner_fields"] = _e("What the planner adds for farmers", round(f["p50"], 3), "fraction of fields",
                             f"{pct(m(D, 'full_service_share'))} of fields finished in time, against {pct(m(Q, 'full_service_share'))} with the same "
                             "machines and a plain queue", PROOF, better_in=f"{f['better_in']} of {f['n']} village-years")
    n["replans"] = _e("Re-plans a year", m(D, "replans"), "count", f"about {m(D, 'replans'):.0f} re-plans a year when the sun misses the forecast", PROOF)
    # ---- Diesel, carbon, water ----
    dl, dl_ha = m(D, "diesel_l_avoided"), m(D, "diesel_l_avoided_per_ha")
    n["diesel_avoided"] = _e("Diesel not burned, per pump", dl, "L/yr", f"about {round(dl, -2):,.0f} L a year per pump", PROOF,
                             f"solar water sold ÷ {C.get('diesel_pump_flow_m3h')} m³/h × {C.get('diesel_l_per_hour_5hp')} L/h. The owner's own field had the sun before, so it does not count",
                             range_text=f"{min(litres):,} to {max(litres):,} L for diesel pumps of 30 down to 15 m³/h", baseline=m(B, "diesel_l_avoided"))
    n["diesel_per_ha"] = _e("Diesel not burned, per hectare", dl_ha, "L/ha/yr",
                            f"{dl_ha:,.0f} L per hectare a year, against {m(B, 'diesel_l_avoided_per_ha'):,.0f} L when the water is sold by the hour",
                            PROOF)
    n["co2_avoided"] = _e("CO₂ not emitted, per pump", m(D, "co2_kg_avoided"), "kg/yr", f"about {m(D, 'co2_kg_avoided') / 1000:.1f} tonnes of CO₂ a year per pump",
                          PROOF, f"{C.get('co2_kg_per_l_diesel')} kg per litre of diesel (India GHG Program)")
    kg = C.get("co2_kg_per_l_diesel")
    more_b = g["diesel_l_D_vs_B"]["p50"]
    n["diesel_net"] = _e("Diesel saved beyond what is saved today", round(more_b), "L/yr",
                         f"{more_b:,.0f} L a year more than a pump that already sells by the hour ({more_b * kg / 1000:.1f} t of CO₂); "
                         "a pump that waters only its owner's land saves its neighbours nothing", PROOF, "The middle of the differences, village by village")
    n["groundwater"] = _e("Groundwater drawn", m(D, "solar_abstraction_mm"), "mm/yr",
                          f"{m(D, 'solar_abstraction_mm'):.0f} mm a year from the solar pump; the ground can give all pumps together {C.get('seasonal_budget_mm')} mm, and irrigation in the "
                          f"district already draws about {C.get('seasonal_draw_mm')} of them", f"{PROOF}; {CONST}",
                          f"The {C.get('seasonal_budget_mm')} and {C.get('seasonal_draw_mm')} mm are our calculation from CGWB's district figures. So this water has to replace diesel water and not come on top",
                          drawn_mm=C.get("seasonal_draw_mm"))
    strict, plain = (next(r for r in p["sweeps"][k] if r["policy"] == "D") for k in ("stressed_block", "base"))
    n["strict_limit"] = _e("The stricter rule, from the first day", strict["full_service_share"], "fraction",
                           f"in the pilot we hold every pump to what its fields drew the year before, as if the block were semi-critical: that costs {(plain['full_service_share'] - strict['full_service_share']) * 100:.0f} points of "
                           f"finished fields and the owner about {near(plain['owner_cash_rs'] - strict['owner_cash_rs'], 100)} a year", PROOF,
                           f"The district uses {C.get('samastipur_gw_stage_2025') * 100:.1f}% of what the ground gives; from 70% on it counts as semi-critical. Since the report before, "
                           f"{C.get('samastipur_blocks_changed')['worse']} of its 20 blocks went over that line and {C.get('samastipur_blocks_changed')['better']} came back")
    tight = {r["point"].split()[0]: r["budget_bound_days"] for r in p["sweeps"]["stressed_block"]}
    n["limit_days"] = _e("Days on which the limit stops the pump", [m(D, "budget_bound_days"), tight["semi-critical"], tight["critical"]], "days a year",
                         f"in a safe block the limit stops the pump on {m(D, 'budget_bound_days'):.0f} days a year, in a semi-critical one on {tight['semi-critical']:.0f}, in a critical one on {tight['critical']:.0f}",
                         PROOF, "The limit is held to the year before the pump joined, so it cannot climb")
    every = p["every_watering_mm"]["p50"]
    n["whole_village"] = _e("All the waterings of the village", every, "mm/yr",
                            f"all the waterings these fields need come to about {round(every, -1):.0f} mm a year, about {every / C.get('seasonal_budget_mm'):.0f} times what the ground "
                            f"can give, and other pumps draw most of it", PROOF,
                            f"Our simulation expects {pct(1 - fc['fitted']['share_of_irrigations_bought_here'])} of the waterings to be skipped or bought elsewhere: that is the one "
                            f"number fitted to the seven logs ({fc['fitted']['share_of_irrigations_bought_here']})")
    n["diesel_if_half_is_new"] = _e("Diesel not burned if half of the water is new", round(dl / 2), "L/yr",
                                    f"about {round(dl / 2, -1):,.0f} L and {m(D, 'co2_kg_avoided') / 2000:.1f} tonnes of CO₂ if half of the water would not have been pumped at all", PROOF,
                                    "In the field paper the summer area grew by 127% after the solar pumps came, so part of the water was new")
    t_ha, rs_q = C.get("wheat_t_per_ha_for_one_more_watering"), C.get("wheat_rs_per_quintal_2018")
    worth, water = t_ha * 10 * rs_q / C.get("katha_per_ha"), C.get("buyer_depth_mm") * 10 * tariff / C.get("katha_per_ha")
    n["watering_worth"] = _e("What one more watering is worth in wheat", round(worth), "₹/kattha",
                             f"one more watering of wheat brings {t_ha} t more a hectare, about ₹{worth:.0f} a kattha, for about ₹{water:.0f} of our water", CONST,
                             f"{t_ha} t/ha and ₹{rs_q:,} a quintal, 7,649 growers in Bihar and eastern Uttar Pradesh in 2017-18; at the 2026-27 support price it would be "
                             f"₹{t_ha * 10 * C.get('wheat_msp_rs_per_quintal') / C.get('katha_per_ha'):.0f}", water_rs=round(water))
    # ---- Money ----
    n["farmers_save"] = _e("Farmers save, per hectare", m(D, "farmers_save_rs_per_ha"), "₹/ha/yr",
                           f"about {near(m(D, 'farmers_save_rs_per_ha'), 100)} per hectare a year against hired diesel water", PROOF,
                           baseline=m(B, "farmers_save_rs_per_ha"),
                           baseline_text=f"{near(m(B, 'farmers_save_rs_per_ha'), 100)} when the water is sold by the hour")
    save, homes = m(D, "farmers_save_rs_per_household"), setup["households"]
    n["family_saves"] = _e("A farming family saves", save, "₹/yr", f"about {near(save, 10)} a year for a family that buys water, {homes} families to a pump", PROOF,
                           baseline=m(B, "farmers_save_rs_per_household"),
                           baseline_text=f"about {near(m(B, 'farmers_save_rs_per_household'), 10)} when the water is sold by the hour")
    n["owner_income"] = _e("The owner keeps", owner, "₹/yr", f"about {near(owner)} a year in cash", PROOF,
                           "Sales less upkeep, a helper for the machines and our fee; water on the owner's own land not counted",
                           baseline=m(B, "owner_cash_rs"), baseline_text=f"about {near(m(B, 'owner_cash_rs'))} when the owner sells by the hour; "
                           "nothing when the pump waters only the owner's land")
    n["kit"] = _e("The full kit on an existing pump", kit, "₹", f"about {near(kit)} with 18% GST", "docs/schneider/bom.yaml",
                  f"Listed parts {inr(p['bom']['listed_rs'])} and allowances {inr(p['bom']['allowance_rs'])}, before tax; no vendor quote yet")
    beside, first = p["bom"], p["bom"]["first"]
    back = {r["key"]: r for r in cash["payback"]}
    note, one, paid, laid, piped, two = (back[k] for k in ("notebook", "first", "first_hired", "laid", "piped", "step_two"))
    n["first_kit"] = _e("Step one, beside the controller on the wall", first["total_rs"], "₹", f"about {near(first['total_rs'])} with 18% GST", "docs/schneider/first_kit.yaml",
                        f"Listed parts {inr(first['listed_rs'])} and allowances {inr(first['allowance_rs'])}, before tax; no vendor quote yet. {near(first['stays_rs'])} of it is used again in step two",
                        notebook=first["notebook_rs"])
    n["step_two"] = _e("Step two: the Altivar Solar drive, a mill and a cutter", two["rs"], "₹", f"about {near(two['rs'])} more", "docs/schneider/bom.yaml",
                       "The full kit, less the parts of step one that stay, with a flour mill and a chaff cutter")
    theirs = lambda parts: sum(x["qty"] * x["rs"] for x in parts if x.get("make") == "Schneider Electric" and x["kind"] == "listed")  # noqa: E731
    n["schneider_parts"] = _e("Schneider Electric parts on one pump", round(theirs(p["bom"]["parts"])), "₹",
                              f"about {near(theirs(p['bom']['parts']))} of listed Schneider Electric parts in the full kit, and {near(theirs(first['parts']), 100)} in step one", "docs/schneider/bom.yaml, docs/schneider/first_kit.yaml",
                              "Listed prices before tax", step_one=round(theirs(first["parts"])))
    n["machines"] = _e("A flour mill and a chaff cutter", beside["machines_rs"], "₹", f"about {near(beside['machines_rs'])} with tax", "docs/schneider/bom.yaml",
                       "Three-phase motors; the middle of the prices on sale")
    n["pipe"] = _e("300 m of buried pipe", beside["pipe_rs"], "₹", f"about {near(beside['pipe_rs'])} at the price of 2016, where none is laid yet", "docs/schneider/bom.yaml (field paper)",
                   "What the seven pumps of the field paper paid in 2016")
    n["everything"] = _e("Kit, mill, cutter and pipe", beside["everything_rs"], "₹", f"about {near(beside['everything_rs'])} for the kit, a mill, a cutter and the pipe",
                         "docs/schneider/bom.yaml")
    n["payback"] = _e("Payback of step one", one["years"], "years", f"{one['years']:.1f} years for step one where the pipe is laid and the owner runs the pump, {paid['years']:.1f} when a group "
                      "pays an operator", PROOF, "What is bought ÷ the cash the owner keeps in a year, with every buyer there from the first day", rows=cash["payback"],
                      notebook_text=f"a water meter, a phone and a notebook, about {near(note['rs'])}, finish as many fields and are paid back in {max(round(note['years'] * 12), 1)} months",
                      full_text=f"{laid['years']:.1f} years for both steps at once, {piped['years']:.1f} with the pipe, {back['hired']['years']:.1f} when a group pays an operator as well",
                      two_text=f"{two['years']:.0f} years for step two on what it adds itself",
                      small_text=("a small group of 3 ha and 17 farmers does not cover the upkeep with water alone" if back["first_small"]["cash_rs"] < 0
                                  else f"{back['first_small']['years']:.1f} years for a small group of 3 ha and 17 farmers"))
    extra = cash["extra_over_hourly_rs"]
    n["extra_over_hourly"] = _e("More than selling by the hour without a mill", extra, "₹/yr",
                                f"an owner who already sells by the hour gains about {near(extra, 500)} a year from all of this, too little to pay for it", PROOF,
                                f"Such an owner earns back a pipe in {cash['hourly_with_pipe_years']} years without us")
    n["queue_owner"] = _e("The owner of a plain queue keeps", cash["queue_cash_rs"], "₹/yr",
                          f"about {near(cash['queue_cash_rs'])} a year with the same mill, a price per m³ and no promise", PROOF)
    even, helped = cash["water_only_tariff_that_equals_hourly_selling"], cash["tariff_that_equals_hourly_selling"]
    n["break_even"] = _e("Price that equals selling by the hour", even, "₹/m³",
                         f"at ₹{even:.2f}/m³ an owner earns from water alone, after our fee, what selling hours brings", PROOF,
                         f"With our mill and cutter, against a seller who has none, it is ₹{helped:.2f}", with_machines=helped)
    n["group_choices"] = _group_choices(cash)
    n["without_machines"] = _e("The owner keeps, with no mill or cutter", cash["no_machine_owner_cash_rs"], "₹/yr",
                               f"about {near(cash['no_machine_owner_cash_rs'])} a year from water alone", PROOF)
    n["platform_fee"] = _e("Our fee", C.get("platform_fee_rs_per_month"), "₹/month", f"₹{C.get('platform_fee_rs_per_month')} a month, flat, per pump", CONST)
    asked_for, again = m(D, "requests"), m(D, "replans")
    clerk = (asked_for * C.get("notebook_min_per_request") + again * C.get("notebook_min_per_replan")) / 60
    fee = 12 * C.get("platform_fee_rs_per_month")
    n["fee_buys"] = _e("What the fee buys", round(clerk), "h/yr",
                       f"a year brings about {round(asked_for, -1):.0f} requests and {round(again, -1):.0f} new plans because of the sky; for a person that would be some {round(clerk, -1):.0f} hours, and our fee of {inr(fee)} comes to "
                       f"₹{fee / clerk:.0f} for each of them", PROOF, f"{C.get('notebook_min_per_request')} minutes a request and {C.get('notebook_min_per_replan')} a new plan are our guess. "
                       "The pilot will count them", rs_an_hour=round(fee / clerk))
    if "finished_wheat_ha_D_vs_B" in g:
        rs_ha = t_ha * 10 * rs_q
        more = {w: g[f"finished_wheat_ha_D_vs_{w}"]["p50"] * rs_ha for w in ("B", "C+loads", "N")}
        queue = f"{near(more['C+loads'])}" if more["C+loads"] >= 500 else "nothing"
        n["wheat_worth"] = _e("What the wheat that is watered in time is worth", round(more["B"]), "₹/yr",
                              f"the extra wheat is worth at most {near(more['B'])} a year around one pump against selling by the hour, and {queue} against a plain queue", f"{PROOF}; {CONST}",
                              f"Hectares of wheat finished in time that were not before, counted once for every watering, times {t_ha} t and ₹{rs_q:,} a quintal. An upper limit, because "
                              "some of these farmers would have hired a diesel pump", over_queue=round(more["C+loads"]), over_notebook=round(more["N"]))
    n["village_saves"] = _e("The families around one pump save", m(D, "farmers_save_rs"), "₹/yr",
                            f"the {homes} families around one pump pay about {near(m(D, 'farmers_save_rs'))} a year less than for hired diesel water", PROOF,
                            "If all of this water had come from a hired diesel pump", baseline=m(B, "farmers_save_rs"),
                            baseline_text=f"{near(m(B, 'farmers_save_rs'))} when it is sold by the hour")
    base_seller = next(r for r in p["sweeps"]["any_flow"])
    n["any_flow"] = _e("A seller by the hour who sells at any flow", base_seller["owner_cash_rs"], "₹/yr",
                       f"an owner who sells by the hour even under a weak sun keeps {near(base_seller['owner_cash_rs'])} and finishes {pct(base_seller['full_service_share'])} of fields (seven villages, one year)", PROOF,
                       "In the comparison an hourly seller stops below 40% of the full flow", fields=pct(base_seller["full_service_share"]), ours=plain["owner_cash_rs"], our_fields=pct(plain["full_service_share"]))
    litres_all, tonnes_all = m(D, "diesel_l_avoided") * 1000, m(D, "co2_kg_avoided")
    n["at_scale"] = _e("A thousand pumps", 1000, "pumps",
                       f"a thousand such pumps would serve about {round(homes / 100, 1):g} lakh families and every year leave {litres_all / 1e5:.0f} lakh litres of diesel unburned, which is {round(tonnes_all, -2):,.0f} tonnes of CO₂", PROOF,
                       "Our middle figures times a thousand, for pumps that stand still today", families=homes * 1000, litres=round(litres_all), tonnes=round(tonnes_all))
    n["slow_start"] = _e("Step one while the buyers are still coming", [r["owner_years"] for r in cash["slow_start"]], "years",
                         "; ".join(f"{r['buyers']}: " + ("never" if r["owner_years"] is None or r["owner_years"] > 30 else f"{r['owner_years']:.1f} years") for r in cash["slow_start"]), PROOF,
                         "Where the pipe is laid and the owner runs the pump", rows=cash["slow_start"])
    hours = m(D, "run_h")
    pay = m(D, "saur_mitra_rs_per_month")
    n["hired_operator"] = _e("With a hired operator", pay, "₹/month",
                             f"{pct(C.get('saur_mitra_revenue_share'))} of sales is about {near(pay, 100)} a month for some {hours / 12:.0f} hours, about "
                             f"₹{pay * 12 / hours:.0f} an hour", PROOF, "Less than a day in the fields pays, so it is no job: it suits somebody who lives there and works beside the pump anyway. The "
                             f"group keeps about {near(m(D, 'hired_operator_cash_rs'))} a year after paying the share", group_keeps=m(D, "hired_operator_cash_rs"))
    beside_it = sorted(C.get("owner_run_pump_hours_2016_17"))
    n["group_pump"] = _e("Why a group pump needs one person who earns from it", [C.get("group_pump_hours_employee"), C.get("group_pump_hours_contract")], "h/yr",
                         f"the 5 HP solar pump of a farmers' group in Samastipur ran {C.get('group_pump_hours_employee')} hours in 2016-17, while the {len(beside_it)} pumps of the same size around it, each "
                         f"run by an owner who earns from it, ran {beside_it[0]} to {beside_it[-1]}; the year after, one farmer took the group's pump on contract and it ran {C.get('group_pump_hours_contract')}",
                         f"{CONST} (field paper, p. 7 and Table 6)", "One village, one group, two years: an example and no proof", beside=beside_it)
    known = C.get("bihar_seller_pumps")
    n["pumps_that_fit"] = _e("Pumps we know of in Bihar that are big enough", known, "pumps",
                             f"more than {known} solar pumps of 5 to 6 HP are known in Bihar, and most of them sell water by the hour already. The {C.get('solar_didi_pumps')} that women run in "
                             f"Muzaffarpur may be a part of these. The {C.get('bihar_subsidised_solar_pumps_2023'):,} pumps of the state's own "
                             "scheme have 2 to 3 kW, too small to share", f"{CONST} (India Forum, YourStory)",
                             f"India has more than {C.get('kusum_standalone_pumps') / 1e5:.0f} lakh solar pumps that were given out "
                             "one to a farmer; how many of these have neighbours who would buy, nobody has counted")
    n["extra_income"] = _e("What more water can be worth", C.get("field_paper_extra_income_rs"), "₹/yr",
                           f"farmers who could now grow a winter and a summer crop with water from those seven pumps earned about {inr(C.get('field_paper_extra_income_rs'))} a year more", f"{CONST} (field paper, p. 9)",
                           "The paper's own estimate. We do not count it, and the second crop also draws more water")
    # ---- Method ----
    pr = fc["predicted"]
    n["field_check"] = _e("Check against real pumps", pr["correlation_of_hours_across_pumps"], "correlation",
                          f"hours sold by {len(fc['pumps'])} real pumps in 2017-18: correlation {pr['correlation_of_hours_across_pumps']:.2f}, "
                          f"average error {pct(pr['mean_error_per_pump'])}, worst {pct(pr['worst_error_per_pump'])}", "reports/field_check.json",
                          "One number is fitted, to the total only")
    n["per_kattha"] = _e("Hours for a kattha", pr["hours_per_kattha"], "h",
                         f"a buyer needed {pr['hours_per_kattha_field']} hours of water a kattha over a crop's life in the village; the simulation says {pr['hours_per_kattha']:.1f}", "reports/field_check.json",
                         "Not used for the fit (field paper, p. 6)")
    st = json.loads((ROOT / "reports" / "station.json").read_text())
    ours, there = st["published"], st["pusa"]
    done = lambda x, k: pct(x["ways"][k]["full_service_share"], 1)  # noqa: E731
    less = 1 - there["ways"]["D"]["diesel_l_avoided"] / ours["ways"]["D"]["diesel_l_avoided"]
    n["station"] = _e("Check against a weather station", there["ways"]["D"]["full_service_share"], "fraction",
                      f"the observatory at Pusa measured less thirst in the air than our weather data, {st['station_mm_a_day']:.1f} mm a day over 2017-18; at its level we finish {done(there, 'D')} of fields instead of "
                      f"{done(ours, 'D')}, the queue {done(there, 'C+loads')} instead of {done(ours, 'C+loads')}, and {pct(less)} less diesel is saved",
                      "reports/station.json", "One station and one year: a test, no correction. The published results stay as they are", paper=st["source"],
                      ours=done(there, "D"), queue=done(there, "C+loads"))
    land = by_land_alone()
    n["land_rule"] = _e("Land alone against the logs", round(land["error"], 3), "fraction",
                        f"the plain rule \"so many hours for a hectare\" does as well for the year's hours: average error {pct(land['error'])}, correlation "
                        f"{land['correlation']:.2f}", "constants.yaml (field_pumps)", "A rule for the year's hours cannot say who gets water on which day; that is what the "
                        "simulation is for", correlation=round(land["correlation"], 2))
    lo, hi = C.get("bihar_owner_pump_hours_low"), C.get("bihar_owner_pump_hours_high")
    logged = sum(x["logged_h"] for x in fc["pumps"]) / len(fc["pumps"])
    n["hours_today"] = _e("Hours a subsidised solar pump runs in Bihar", [lo, hi], "h/yr", f"{lo} to {hi} hours a year", f"{CONST} (India Forum)",
                          "Pumps given out one to a farmer, who waters mostly their own land")
    n["hours_check"] = _e("Hours, simulated against published", round(m(A, "pump_h")), "h/yr",
                          f"{m(A, 'pump_h'):.0f} hours for an owner with {C.get('owner_plot_ha')} ha of their own (published: {lo} to {hi}) and {m(B, 'pump_h'):,.0f} when sold by the "
                          f"hour (sellers' logs: {logged:.0f} on average)", f"{PROOF}; {CONST}; reports/field_check.json",
                          "The first of these follows from the land we assume for the owner. The published hours belong to small pumps of 2 to 3 kW")
    n["sim_scale"] = _e("Simulation", setup["runs_per_policy"], "years for each way",
                        f"{setup['runs_per_policy']} years for each way of running the pump: {setup['villages']} villages built from {setup['real_pumps']} real pumps, "
                        f"on the real weather of {' and '.join(map(str, setup['years']))}", PROOF)
    miss, plain = (p["forecast"][k]["mae_p50_w_m2"] for k in ("sinchaislot_meta", "persistence"))
    n["forecast_skill"] = _e("Solar forecast against yesterday's sun", round(1 - miss / plain, 3), "fraction",
                             f"off by {miss:.0f} W/m² on average, {pct(1 - miss / plain)} less than using yesterday's sun ({plain:.0f})", PROOF,
                             f"mean absolute error of the middle forecast over {p['forecast']['n_test_hours']:,} held-out hours")
    if ev.get("agent"):
        a = ev["agent"]
        n["nlu_latency"] = _e("Reply time of the assistant", a["latency_ms_p50"], "ms",
                              f"{a['latency_ms_p50']:.0f} ms in the middle case, with no internet, on {a['cases']} test conversations", "reports/evals.json")
    week = _read("week_live.json")
    if week:
        due, kept = week["due_in_the_week"], week["kept"]
        n["week"] = _e("Seven days in a row, live", kept, "promises",
                       f"{kept} of the {due} promises due in seven days in a row were kept by the day the farmer was told, {week['told_no']} farmers were told no, "
                       "and every receipt still checks out after the server was restarted in the middle of a pumping day", "reports/week_live.json",
                       "The running app on seven real days of sun, with SIMULATED farmers and one of our three pumps under the phone; `make week` repeats it")
    if consent:
        said_no, wrong = sum(c["must_not_book"] for c in consent.values()), sum(c["wrong_bookings"] for c in consent.values())
        n["consent"] = _e("Bookings without a clear yes", wrong, "bookings", f"{wrong} of {said_no} sentences that were not a yes led to a booking, "
                          "in four languages, on first contact with the sentences", "reports/consent_first_runs.json",
                          "Written by someone who had not seen the code; when unsure it asks again")
    if asked:
        q = list(asked.values())[-1]  # the newest set: the rules had never met its sentences, but had been widened on the ones before
        n["questions"] = _e("Farmers' own questions, first contact", q["answered"], "questions",
                            f"{q['answered']} of {q['questions']} questions in the farmers' own words got the right answer the first time the phone met them, "
                            f"{q['another_answer']} got the answer to another question and {q['booked']} led to a booking", "reports/questions_first_runs.json",
                            f"Written by someone who had not seen the code. On the set before it was {list(asked.values())[0]['answered']} of {list(asked.values())[0]['questions']}; "
                            "both sets have since been used to widen the rules. A question it does not know goes to the operator")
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
        "same_machines": {"ways": SAME_MACHINES, "rows": same_machines(p)},
        "numbers": n,
        "limits": narrate(p),
    }


def _read(name: str) -> dict:
    f = ROOT / "reports" / name
    return json.loads(f.read_text()) if f.exists() else {}


def write(p: dict, ev: dict) -> dict:
    out = canonical(p, ev, _read("firmware.json"), _read("consent_first_runs.json"), _read("questions_first_runs.json"))
    (ROOT / "reports" / "numbers.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    return out


if __name__ == "__main__":
    write(_read("proof.json"), _read("evals.json"))
    print("wrote reports/numbers.json")
