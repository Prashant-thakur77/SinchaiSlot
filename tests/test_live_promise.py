"""Yes only when the sun can finish the field in time; everybody else hears a clear no while a diesel pump can still be hired."""

import json
import random
from datetime import date

import numpy as np
import pytest
from sinchai_api import db, promise_live, state, tools
from sinchai_api.agents import i18n, runtime, saathi
from sinchai_api.tools import ToolContext
from sinchai_planner import nowcast
from sinchai_planner.promise import Field, promises, ready_in, room

SYSTEM, OPERATOR = ToolContext(role="system"), ToolContext(role="operator")


@pytest.fixture
def village(seeded):
    from sinchai_api.seed import restore_snapshot

    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()
    yield state.get_state()
    restore_snapshot()
    state.reset_state()


def ask(fid, **more):
    return tools.call("find_slots", {"farmer_id": fid, **more}, SYSTEM)


def bookings(**want):
    with db.session() as s:
        rows = s.query(db.Booking).filter_by(**want).all()
        s.expunge_all()
        return rows


def receipts(bid):
    with db.session() as s:
        rows = s.query(db.LedgerRow).filter(db.LedgerRow.booking_id == bid, db.LedgerRow.start >= state.get_state().day).all()
        s.expunge_all()
        return rows


# ---- the rule itself ----

def test_the_rule_never_promises_more_than_the_sun_or_the_groundwater_allows():
    rnd = random.Random(7)
    for _ in range(400):
        days = [rnd.uniform(0, 150) for _ in range(rnd.randint(1, 4))]
        cap = rnd.choice([rnd.uniform(0, 400), 1e9])
        fields = [Field(f"F{k}", rnd.uniform(5, 200), rnd.randint(0, 5), left_out_before=rnd.random() < 0.3) for k in range(rnd.randint(0, 9))]
        yes = [f for f in fields if f.id in promises(fields, days, cap)]
        assert sum(f.m3 for f in yes) <= cap + 1e-6
        for d in range(6):
            assert sum(f.m3 for f in yes if f.days_left <= d) <= room(d, days) + 1e-6
        for f in yes:
            assert ready_in(f, yes, days) is not None and ready_in(f, yes, days) <= f.days_left


def test_a_promise_already_given_is_never_taken_back():
    held = Field("old", 120, 0, promised=True)
    assert promises([held, Field("new", 5, 0)], [100]) == {"old"}, "the day is over-full: nobody new, and the old one stays"


def test_the_expected_sun_follows_what_was_measured_and_fades():
    day = np.full(12, 3.0)
    after = nowcast.scaled(day, 5, nowcast.ratio(1.0, 3.0), 0.5, 4.0)
    assert (after[:6] == 3.0).all() and after[6] < 1.8 and all(a < b for a, b in zip(after[6:], after[7:], strict=False)), after
    assert not nowcast.left_forecast(0.1, 0.4), "dawn says nothing"
    assert nowcast.left_forecast(1.0, 3.0) and nowcast.left_forecast(3.0, 1.5) and not nowcast.left_forecast(2.5, 3.0)


# ---- a farmer who is told no ----

def test_a_field_that_cannot_be_finished_hears_no_and_gets_a_diesel_seller(village):
    fid = next(p for p in _plots(village) if p.id in village.no_place).farmer_id
    r = ask(fid)
    assert not r["available"] and r["seller"]["price_rs"] > 0 and r["seller"]["hours"] >= 0.5, r
    said = saathi.handle("no1", fid, "", channel="test", opening=True)
    assert said["pending"]["tool"] == "book_seller" and r["seller"]["name"] in said["reply_en"], said["reply_en"]
    assert tools.call("book_slot", {"farmer_id": fid}, SYSTEM)["booked"] is False, "not by another way either"
    done = saathi.handle("no1", fid, "1", channel="test")
    assert any(c["tool"] == "book_seller" and c["confirmed"] and not c["error"] for c in done["tool_calls"]), done["tool_calls"]
    assert r["seller"]["name"] in done["reply_en"] and bookings(farmer_id=fid, day=village.day) == []


def test_a_smaller_part_of_the_field_may_still_fit(village):
    plot = max((p for p in _plots(village) if p.id in village.no_place), key=lambda p: p.need_m3)
    part = ask(plot.farmer_id, kattha=1)
    assert part["available"] and part["kattha"] == 1 and part["price_rs"] < 200, part


def test_who_was_told_no_is_called_when_a_place_becomes_free(village):
    paid = next(b for b in bookings(day=village.day, pump_id="P1") if b.paid)
    out = tools.call("cancel_slot", {"booking_id": paid.id}, OPERATOR)
    assert out["refund_to_balance_rs"] == pytest.approx(paid.price_rs, abs=1)
    place = [c for c in village.callbacks if c["change"]["kind"] == "place"]
    assert len(place) <= 1, "one call at a time: that farmer has the first right to it"
    with db.session() as s:
        for c in place:
            p = s.get(db.Plot, c["change"]["subject"])
            assert p.id not in village.no_place and promise_live.answer(village, s, p, p.need_m3).yes


def _plots(st):
    with db.session() as s:
        rows = s.query(db.Plot).filter(db.Plot.pump_id == st.pump_id, db.Plot.need_m3 > 0).all()
        s.expunge_all()
        return rows


# ---- money ----

def test_only_water_that_did_not_come_is_paid_back(village):
    paid = next(b for b in bookings(day=village.day, pump_id="P1") if b.paid)
    village.advance(150)
    got = village.edge.delivered_m3[paid.id]
    assert 1 < got < paid.m3_requested - 1
    out = tools.call("cancel_slot", {"booking_id": paid.id}, OPERATOR)
    assert out["refund_to_balance_rs"] == pytest.approx(paid.price_rs * (1 - got / paid.m3_requested), abs=1.5)
    village.advance(60)
    assert sum(r.m3 for r in receipts(paid.id)) == pytest.approx(got, abs=0.3), "and the receipt says what came"


def test_paying_twice_gives_the_same_code_and_nobody_pays_cash_by_phone(village):
    b = tools.call("book_slot", {"farmer_id": "H01", "offer_token": ask("H01")["offer_token"]}, SYSTEM)["booking_id"]
    with pytest.raises(tools.ToolError):
        tools.call("record_payment", {"booking_id": b, "method": "cash"}, ToolContext(role="farmer", user_ref="H01"))
    first, again = (tools.call("record_payment", {"booking_id": b}, OPERATOR) for _ in range(2))
    assert first["unlock_code"] == again["unlock_code"] and again["already_paid"] and not first["already_paid"]


def test_one_field_has_one_booking(village):
    b = tools.call("book_slot", {"farmer_id": "H01", "offer_token": ask("H01")["offer_token"]}, SYSTEM)
    r = ask("H01")
    assert not r["available"] and r["reason"] == "already_booked"
    assert not tools.call("book_slot", {"farmer_id": "H01"}, SYSTEM)["booked"]
    assert [x.id for x in bookings(farmer_id="H01", day=village.day)] == [b["booking_id"]]


# ---- the words ----

def test_parts_of_a_field_add_up_in_whole_kattha():
    for per in (3.0, 11.7, 23.3):
        for whole in range(1, 30):
            for part in range(whole + 1):
                got = promise_live.in_kattha(per, part * per, (whole - part) * per)
                assert sum(got) == whole and all((g > 0) == (x > 0) for g, x in zip(got, (part, whole - part), strict=True)), (per, whole, part, got)
    assert promise_live.in_kattha(10, 96, 4) == [9, 1], "a small rest is not called nothing"


@pytest.mark.parametrize("lang", ["hi", "mai", "bho"])
def test_times_are_said_as_people_say_them(lang):
    said = {t: i18n.clock(t, lang) for t in ("06:00", "11:30", "13:30", "14:30", "15:00")}
    assert not any(":" in x for x in said.values()), said
    assert "डेढ़" in str(said["13:30"]).replace("ढ\u093c", "ढ़")
    assert said["13:30"].en == "13:30"
    now = i18n.span("09:30", "13:00", lang, "09:48")
    assert now.startswith(i18n.NOW[lang]) and now.en == "09:48-13:00"


def test_the_day_is_named(village):
    today = date.fromisoformat(village.day).isoformat()
    for lang in ("hi", "mai", "bho", "en"):
        words = {str(i18n.day_word(promise_live.day_name(k, today), today, lang)) for k in range(4)}
        assert len(words) == 4 and not any(today[:4] in w for w in words), words


def _plan(actions: dict[int, str]):
    """A plan with these actions in these half hours after 6:00, idle in all others."""
    from sinchai_planner.optimizer import Plan, SlotPlan
    none = {"P10": 0.0, "P50": 0.0, "P90": 0.0}
    return Plan([SlotPlan(k, "", actions.get(k, "idle"), None, none, none, none, none, none)
                 for k in range(state.N_SLOTS)], {}, "Optimal", 0.0, 0.0, 0.0, 0, 0)


def test_after_a_cloud_the_running_field_gets_half_an_hour_from_the_machines_and_from_nobody_else(village):
    a, b = "req:A", "req:B"
    now = 11  # 11:30
    village.clock = village.clock.replace(hour=11, minute=30)
    village.plan = _plan({k: a for k in range(9, 14)})  # A was told: until 13:00
    longer = {k: a for k in range(now, 15)}
    assert village._half_hour_more(_plan(longer | {15: "chaff"})) == {k: a for k in range(now, 16)}
    assert village._half_hour_more(_plan(longer | {15: b})) == {}, "the next farmer keeps the time"
    assert village._half_hour_more(_plan({k: a for k in range(now, 13)} | {13: "mill"})) == {k: a for k in range(now, 14)}, "the time told stands"
    assert village._half_hour_more(_plan({k: a for k in range(now, 14)})) == {}
    late = {k: a for k in range(now, state.OPERATOR_SLOTS[-1] + 1)}
    assert village._half_hour_more(_plan(late)) == {}, "nobody opens a valve after the last half hour of the day"
    assert village._half_hour_more(_plan({now: "mill"})) == {}


def test_the_half_hour_after_a_cloud_is_the_one_that_was_measured():
    from sinchai_sim.cloud_margin import measure
    out = measure()["water_ran_past_the_time_told"]
    assert out == json.loads((state.ROOT / "reports" / "cloud_margin.json").read_text())["water_ran_past_the_time_told"]
    assert out["and half an hour more"] <= 0.2 < out["dim forecast"]


@pytest.mark.parametrize("own, said, heard", [
    ("hi", "हमरा खेत में पानी चाहीं", "bho"), ("mai", "हमरा खेत में पानी चाहीं", "bho"), ("hi", "हमरा खेतमे पानि चाही", "mai"),
    ("mai", "pani chahi hamra khet me", "mai"), ("bho", "pani chahi hamra khet me", "bho"),
    ("mai", "pani chahiye", "hi"), ("mai", "पानी चाहिए", "hi"), ("mai", "water please", "en"), ("bho", "...", "bho")])
def test_saathi_answers_in_the_language_it_hears(own, said, heard):
    from sinchai_api.agents.nlu import detect_language

    assert detect_language(said, own) == heard


def test_who_asks_for_the_solar_pump_scheme_hears_about_that_scheme(village):
    """A tenant farmer gets no pump from PM-KUSUM: Saathi says so, and does not answer with the diesel subsidy alone."""
    from sinchai_api.agents import saathi

    tenant = saathi.handle("k1", "H01", "कुसुम योजना के बारे में बताओ", channel="test")["reply"]
    assert "कुसुम" in tenant and "डीज" in tenant and "Kharif" not in tenant
    assert "own land" in saathi.handle("k2", "H01", "tell me about the kusum scheme", channel="test")["reply"]
    assert "own land" not in saathi.handle("k3", "H01", "is there a diesel subsidy", channel="test")["reply"]
