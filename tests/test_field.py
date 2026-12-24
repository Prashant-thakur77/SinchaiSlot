"""The villages are seven real pumps, and the rule for promising water."""

import json
from datetime import date

import numpy as np
import pytest
from sinchai_planner.promise import Field, promises
from sinchai_schemas import constants as C
from sinchai_sim import engine as E
from sinchai_sim import field, metrics
from sinchai_sim import policies as P
from sinchai_sim.village import IrrRequest

DAY = date(2024, 3, 1)


def sunny(kw: float) -> E.DayInputs:
    pv = np.array([0, 0, *[kw] * 8, 0, 0], dtype=float)
    return E.DayInputs(DAY, pv, pv, pv, pv, pv)


def ask(i: int, m3: float, days: int = 0, owner: bool = False) -> IrrRequest:
    return IrrRequest(id=f"Q{i}", plot=f"H{i:03d}P0", household="H000" if owner else f"H{i:03d}", tenant=False, owner=owner,
                      crop="wheat", stage="mid", day=DAY, deadline=date.fromordinal(DAY.toordinal() + days), net_mm=40, gross_m3=m3)


# ---- who gets a yes ----

def test_a_field_that_cannot_be_finished_is_not_promised():
    assert promises([Field("a", 60, 0), Field("b", 50, 0)], [100]) == {"b"}


def test_the_most_fields_are_finished_by_leaving_out_the_biggest():
    fields = [Field("big", 90, 0), Field("s1", 30, 0), Field("s2", 30, 0), Field("s3", 30, 0)]
    assert promises(fields, [100]) == {"s1", "s2", "s3"}


def test_a_promise_is_never_taken_back_for_somebody_else():
    fields = [Field("big", 90, 0, promised=True), Field("s1", 30, 0), Field("s2", 5, 0)]
    assert promises(fields, [100]) == {"big", "s2"}


def test_who_was_left_out_last_time_goes_first():
    fields = [Field("big", 60, 0, left_out_before=True), Field("small", 50, 0)]
    assert promises(fields, [100]) == {"big"}


def test_tomorrow_counts_for_those_who_can_wait():
    assert promises([Field("a", 80, 0), Field("b", 80, 1)], [100, 100]) == {"a", "b"}
    assert promises([Field("a", 80, 0), Field("b", 80, 1)], [100, 20]) == {"a"}


@pytest.mark.parametrize("fields,water", [([], [10]), ([Field("a", 5, 0)], []), ([Field("a", 5, 9)], [0, 0]), ([Field("a", 0, 0)], [0])])
def test_odd_inputs_do_not_break_it(fields, water):
    assert promises(fields, water) <= {f.id for f in fields}


# ---- the real pumps ----

def test_the_seven_pumps_match_the_published_totals():
    pumps = field.pumps()
    assert len(pumps) == 7
    assert sum(p["hours"] for p in pumps) == pytest.approx(6763, abs=1)


def test_a_village_has_the_land_and_buyers_of_its_pump():
    for seed in range(7):
        spec, v = field.pumps()[seed], field.field_village(seed, (2023, 2024))
        assert v.area_ha == pytest.approx(max(spec["winter_ha"], spec["summer_ha"]), rel=0.01)
        assert len(v.households) == max(spec["winter_buyers"], spec["summer_buyers"]) + 1
        sown = sum(p.area_ha for p in v.plots if p.crops[2024]["rabi"] != "fallow")
        assert sown == pytest.approx(spec["winter_ha"], rel=0.12)


def test_the_field_check_is_the_one_in_the_repo():
    """The published check must be what the code gives today: change a constant and this fails until it is run again."""
    saved = json.loads(field.CHECK.read_text())
    share = saved["fitted"]["share_of_irrigations_bought_here"]
    logged = [p["hours"] for p in field.pumps()]
    rows = [np.mean([field._hourly_seller(i + 7 * d, share)["hours_sold"] for d in range(4)]) for i in range(7)]
    assert np.round(rows, 1).tolist() == [p["simulated_h"] for p in saved["pumps"]]
    assert saved["fitted"]["logged_total_h"] == pytest.approx(sum(logged), abs=0.1)
    assert abs(sum(rows) / sum(logged) - 1) < 0.01


def test_buyers_who_leave_for_the_grid_leave_for_good():
    from sinchai_sim import data
    v = field.field_village(1, (2023, 2024))
    span = (date(2024, 1, 1), date(2024, 12, 31))
    everyone = field.field_demand(v, data.daily_weather(), *span, share=0.3)
    fewer = field.field_demand(v, data.daily_weather(), *span, share=0.3, lost=0.5)
    stayed = {r.household for r in fewer if not r.owner}
    assert len(fewer) < len(everyone)
    assert {r.id.split("-")[0] for r in fewer} == {r.id.split("-")[0] for r in everyone}
    assert sum(1 for r in everyone if r.household in stayed and not r.owner) == sum(1 for r in fewer if not r.owner)


# ---- running a day ----

def _run(pol, reqs, kw=4.6, **cfg):
    v = field.field_village(0, (2023, 2024))
    return E.run_year(pol, v, reqs, E.YearData([sunny(kw)]), E.replace(E.Config(), **cfg))


def test_water_sold_by_the_hour_is_billed_by_the_minute():
    st = _run(P.Chakhaji(), [ask(1, 15.0)])
    p = st.done[0]
    assert p.solar_m3 == pytest.approx(15.0)
    assert 0 < p.hours_billed < 1
    assert p.paid_rs == pytest.approx(100 * p.hours_billed)


def test_a_dead_pump_sells_nothing_under_any_policy():
    for pol in (P.Chakhaji(), P.MeteredQueue(), P.SinchaiSlot()):
        st = E.State(cfg=E.Config(), pump=E.default_pump(), village=field.field_village(0, (2023, 2024)), budget=None)
        E.run_day(st, pol, sunny(4.6), [ask(1, 20.0)], down=True)
        assert sum(p.solar_m3 for p in st.done) == 0
        assert st.done[0].diesel_m3 == pytest.approx(20.0)


def test_the_same_days_are_lost_under_every_policy():
    days = E.YearData([E.replace(sunny(4.6), day=date.fromordinal(DAY.toordinal() + i)) for i in range(60)])
    v, cfg = field.field_village(0, (2023, 2024)), E.replace(E.Config(), availability=0.7)
    dead = [[d["day"] for d in E.run_year(p, v, [ask(1, 9e5, 59)], days, cfg).daily if not d.get("pump_kwh")]
            for p in (P.Chakhaji(), P.MeteredQueue(), P.SinchaiSlot())]
    assert dead[0] == dead[1] == dead[2]
    assert 0 < len(dead[0]) < 60


def test_the_mill_waits_while_a_field_is_unfinished():
    st = _run(P.SinchaiSlot(), [ask(1, 9000.0)])
    assert sum(d.get("mill_kg", 0) for d in st.daily) == 0
    idle = _run(P.SinchaiSlot(), [ask(1, 20.0)])
    assert sum(d.get("mill_kg", 0) for d in idle.daily) > 0


def test_promised_fields_are_finished_when_the_forecast_holds():
    st = _run(P.SinchaiSlot(), [ask(i, 40.0) for i in range(1, 9)])
    kept = [p for p in st.done if p.req.id in st.promised]
    assert kept and all(p.solar_m3 >= 0.95 * p.req.gross_m3 for p in kept)


def test_the_owner_always_gets_a_yes():
    st = _run(P.SinchaiSlot(), [ask(0, 500.0, owner=True), ask(1, 10.0)])
    assert "Q0" in st.promised


# ---- the money ----

def test_owner_cash_charges_everyone_the_same_running_cost():
    hourly, ours = metrics.owner_cash("B", 80_000, 0, 1000), metrics.owner_cash("D", 80_000, 0, 1000)
    assert hourly == 80_000 - 10_000 - 20 * 1000
    assert hourly - ours == 12 * C.get("platform_fee_rs_per_month")
    assert metrics.owner_cash("A", 0, 0, 300) == 0
    assert metrics.owner_cash("C", 80_000, 0, 1000) == hourly


@pytest.mark.parametrize("hired", [False, True])
def test_the_people_at_the_pump_cost_the_same_whoever_sells(hired):
    """The comparison is about the way of selling, so a helper or a hired operator may not be cheaper for one side."""
    keeps = {k: metrics.owner_cash(k, 80_000, 40_000, 1000, hired) for k in ("B", "C", "N", "D")}
    assert keeps["B"] == keeps["C"] == keeps["N"] == keeps["D"] + 12 * C.get("platform_fee_rs_per_month")
    people = 0.25 * 120_000 if hired else 0.25 * 40_000
    assert keeps["B"] == 120_000 - 30_000 - people


# ---- the same rule kept in a notebook ----

def test_a_notebook_keeps_the_same_promises_without_a_forecast_or_an_optimiser(monkeypatch):
    monkeypatch.setattr(P, "solve", lambda *a, **k: pytest.fail("a notebook has no optimiser"))
    days = [E.replace(sunny(4.6), day=date.fromordinal(DAY.toordinal() + i), q50=np.zeros(12)) for i in range(3)]
    st = E.run_year(P.Notebook(), field.field_village(0, (2023, 2024)), [ask(i, 40.0, 2) for i in range(1, 9)], E.YearData(days))
    kept = [p for p in st.done if p.req.id in st.promised]
    assert kept and all(p.solar_m3 >= 0.95 * p.req.gross_m3 for p in kept)
    assert sum(d.get("mill_kg", 0) for d in st.daily) > 0


@pytest.mark.parametrize("pol", [P.SinchaiSlot, P.Notebook])
def test_the_field_that_dries_out_first_gets_the_water_first(pol):
    days = [E.replace(sunny(4.6), day=date.fromordinal(DAY.toordinal() + i)) for i in range(3)]
    st = E.run_year(pol(), field.field_village(0, (2023, 2024)), [ask(1, 60.0, 2), ask(2, 60.0, 1), ask(3, 60.0, 0)], E.YearData(days))
    assert [x["req"] for x in st.slot_log][0] == "Q3"
    first = {x["req"]: (x["day"], x["slot"], x["at"]) for x in reversed(st.slot_log)}
    assert first["Q3"] < first["Q2"] < first["Q1"]


def test_the_time_told_in_the_morning_is_right_when_the_sun_is_as_expected():
    st = _run(P.SinchaiSlot(), [ask(i, 40.0) for i in range(1, 4)])
    m = metrics.told_against_real(st)
    assert m["told_off_min_p90"] < 1 and m["told_for_nothing"] == 0
    cloudy = E.replace(sunny(4.6), pv=sunny(4.6).pv * 0.6)
    late = E.run_year(P.SinchaiSlot(), field.field_village(0, (2023, 2024)), [ask(i, 40.0) for i in range(1, 4)], E.YearData([cloudy]))
    assert metrics.told_against_real(late)["told_off_min_p90"] > 10


def test_an_hourly_seller_stops_for_a_trickle_unless_told_otherwise():
    weak = 1.0  # kW: the pump turns, but gives less than 40% of its full flow
    assert 0 < float(E.default_pump().flow_for_power(weak)) < 0.4 * E.default_pump().q_rated_m3h
    assert not _run(P.Chakhaji(), [ask(1, 15.0)], kw=weak).slot_log
    assert _run(P.Chakhaji(), [ask(1, 15.0)], kw=weak, hourly_min_flow=0.0).slot_log


def test_a_farmer_who_can_wait_longer_has_a_later_deadline():
    from sinchai_sim import data
    v = field.field_village(0, (2023, 2024))
    span = (date(2024, 1, 1), date(2024, 3, 31))
    three, seven = (field.field_demand(v, data.daily_weather(), *span, share=1.0, window=d) for d in (None, 7))
    assert [r.id for r in three] == [r.id for r in seven] and three
    assert {(b.deadline - a.deadline).days for a, b in zip(three, seven, strict=True)} == {4}


def test_the_price_is_never_above_diesel_and_below_it_except_for_the_strongest_diesel_pump():
    tariff, hour = C.get("sinchaislot_tariff_rs_per_m3"), C.get("diesel_water_rs_per_hour")
    assert all(tariff < hour / flow for flow in (15, 20, 25))
    assert tariff <= hour / 30


# ---- what is the same for every seller ----

SELLERS = (P.Chakhaji, P.MeteredQueuePlusLoads, P.Notebook, P.SinchaiSlot)


@pytest.mark.parametrize("pol", SELLERS)
def test_carrying_the_pipe_to_the_next_field_costs_every_seller_the_same_minutes(pol):
    asks = [ask(i, 25.0) for i in range(1, 5)]
    plain, slow = _run(pol(), asks), _run(pol(), asks, moving_min=15)
    end = lambda st: max(x["slot"] + x["at"] + x["h"] for x in st.slot_log)  # noqa: E731
    assert sum(x["m3"] for x in slow.slot_log) == pytest.approx(sum(x["m3"] for x in plain.slot_log))
    assert end(slow) - end(plain) == pytest.approx(3 * 15 / 60, abs=0.02)  # four fields, three moves
    assert sum(d["pump_h"] for d in slow.daily) == pytest.approx(sum(d["pump_h"] for d in plain.daily))


def test_a_move_can_run_over_the_hour_and_no_minute_is_counted_twice():
    st = _run(P.Chakhaji(), [ask(i, 25.0) for i in range(1, 5)], moving_min=90)
    starts = [(x["slot"] + x["at"], x["slot"] + x["at"] + x["h"], x["req"]) for x in st.slot_log]
    for (_, end, a), (start, _, b) in zip(starts, starts[1:], strict=False):
        assert start >= end - 1e-9 + (1.5 if a != b else 0)


def test_a_smaller_pump_gives_less_water_from_less_sun():
    big, small = _run(P.Chakhaji(), [ask(1, 9000.0)]), _run(P.Chakhaji(), [ask(1, 9000.0)], pump_share=0.6)
    assert small.cfg.pv_kwp == pytest.approx(0.6 * big.cfg.pv_kwp)
    assert sum(d["water_m3"] for d in small.daily) == pytest.approx(0.6 * sum(d["water_m3"] for d in big.daily), rel=0.01)


def test_the_water_limit_does_not_climb_with_last_years_water(monkeypatch):
    """Both compared years are held to what the fields drew before the pump joined, not to the year just gone."""
    from sinchai_sim import proof
    asked = []
    monkeypatch.setattr(field, "drawn_by_season", lambda v, d, year, share=None: asked.append(year) or dict.fromkeys(("rabi", "zaid", "kharif"), 0.0))
    monkeypatch.setattr(E, "run_year", lambda *a, **k: (_ for _ in ()).throw(StopIteration))
    for year in proof.YEARS:
        with pytest.raises(StopIteration):
            proof.run_one({"seed": 0, "year": year, "policy": "D"})
    assert asked == [proof.YEARS[0] - 1] * 2


def test_the_model_waters_a_kattha_about_as_long_as_the_farmers_said():
    """1.3 hours of solar water for a kattha over a crop's life (field paper, section 5). Nothing is fitted to it."""
    hours = field.hours_per_kattha()
    assert 0.8 * C.get("solar_hours_per_kattha") < hours < 1.3 * C.get("solar_hours_per_kattha")
