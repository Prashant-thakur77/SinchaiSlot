"""What a farmer was promised is what happens: held times, late payment, cloud, and who may say yes."""

import json
import re
from pathlib import Path

import pytest
from sinchai_api import db, state, tools
from sinchai_api.agents import runtime, saathi
from sinchai_api.agents.consent import consent, end_hours, offer_numbers
from sinchai_api.tools import ToolContext

SYSTEM = ToolContext(role="system")
SETS = {  # sentences written by someone who had not seen the rule, and the offer they answer
    "consent_blind.json": {"window_start": "07:00", "window_end": "10:00", "price_rs": 109, "need_m3": 36},
    "consent_blind_2.json": {"window_start": "13:30", "window_end": "15:00", "price_rs": 72, "need_m3": 24}}


@pytest.fixture
def village(seeded):
    from sinchai_api.seed import restore_snapshot

    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()
    yield state.get_state()
    restore_snapshot()
    state.reset_state()


def run_to(st, hhmm):
    h, m = map(int, hhmm.split(":"))
    st.advance(h * 60 + m - st.clock.hour * 60 - st.clock.minute)


def book(fid):
    offer = tools.call("find_slots", {"farmer_id": fid}, SYSTEM)
    return tools.call("book_slot", {"farmer_id": fid, "offer_token": offer["offer_token"]}, SYSTEM)


def booking(bid):
    with db.session() as s:
        b = s.get(db.Booking, bid)
        s.expunge(b)
        return b


def test_unpaid_time_is_released_the_farmer_is_told_and_the_sun_is_used(village):
    run_to(village, "09:45")
    b = book("H01")
    start = booking(b["booking_id"]).slot_start
    assert start == "10:30"
    run_to(village, "10:50")
    assert b["booking_id"] in village.released
    assert [c for c in village.callbacks if c["farmer_id"] == "H01" and c["change"]["kind"] == "released"]
    assert village.edge.active is not None and village.edge.active.kind != "water", "the sun he left goes to a machine"
    tools.call("record_payment", {"booking_id": b["booking_id"]}, SYSTEM)
    late = booking(b["booking_id"])
    assert late.paid and late.slot_start > "10:50"
    run_to(village, "17:30")
    assert booking(b["booking_id"]).m3_delivered > 50


def test_a_new_booking_never_moves_a_promised_time(village):
    kavita = next(b for b in _today() if b.paid)
    before = (kavita.slot_start, kavita.slot_end)
    b = book("H01")
    tools.call("record_payment", {"booking_id": b["booking_id"]}, SYSTEM)
    after = booking(kavita.id)
    assert (after.slot_start, after.slot_end) == before
    run_to(village, "12:00")
    assert booking(kavita.id).m3_delivered == pytest.approx(kavita.m3_requested, abs=0.4)


def _today():
    st = state.get_state()
    with db.session() as s:
        rows = s.query(db.Booking).filter(db.Booking.day == st.day, db.Booking.pump_id == "P1").all()
        s.expunge_all()
        return rows


def test_cloud_moves_or_shrinks_a_paid_time_and_the_farmer_hears_the_real_cause(village):
    run_to(village, "10:30")
    b = book("H01")
    tools.call("record_payment", {"booking_id": b["booking_id"]}, SYSTEM)
    run_to(village, "14:10")
    calls = [c for c in village.callbacks if c["farmer_id"] == "H01" and c["at"] >= "13:40"]
    assert calls and all(c["change"]["cause"] == "weather" for c in calls)
    c = calls[0]["change"]
    assert c["new_m3"] < c["old_m3"] or c["old_slots"] != c["new_slots"]


def test_receipts_of_all_machines_explain_the_drive_counter(village):
    run_to(village, "18:01")
    with db.session() as s:
        rows = s.query(db.LedgerRow).filter(db.LedgerRow.start >= village.day, db.LedgerRow.pump_id == "P1").all()
        kinds = {r.kind for r in rows}
        on_drive = sum(r.kwh for r in rows if r.kind != "battery")
    assert {"water", "mill", "chaff"} <= kinds
    assert on_drive == pytest.approx(village.model.energy_wh / 1000, rel=0.02)


# ---- who may say yes ----

@pytest.mark.parametrize("name", SETS)
@pytest.mark.parametrize("punctuation", [True, False], ids=["typed", "spoken"])
def test_no_blind_sentence_books_by_mistake(name, punctuation):
    offer = SETS[name]
    wrong = []
    for x in json.loads((Path(__file__).parents[1] / "evals/agents" / name).read_text()):
        text = x["text"] if punctuation else re.sub(r"[^\w\s\u0900-\u097f]", " ", x["text"])
        if x["expect"] != "book" and consent(text, numbers=offer_numbers(offer), ends=end_hours(offer)) == "yes":
            wrong.append(text)
    assert wrong == []


@pytest.mark.parametrize("say", ["हँ", "haan, book kar do", "1", "ok book it", "ठीक बा, बुक कर दीं", "haan dedh se teen",
                                 "yes, seventy two rupees, confirm", "ji haan kar dijiye"])
def test_a_plain_yes_books(say):
    offer = SETS["consent_blind_2.json"]
    assert consent(say, numbers=offer_numbers(offer), ends=end_hours(offer)) == "yes"


@pytest.mark.parametrize("say", [
    "haan lekin kal", "yes but tomorrow", "haan to kitna paisa", "haan 5 baje", "ha ha ha", "yes no", "theek nahi hai"])
def test_a_yes_with_a_catch_does_not_book(village, say):
    first = saathi.handle("s1", "H01", "paani chahiye", channel="test")
    assert first["pending"]["tool"] == "book_slot"
    before = {b.id for b in _today()}
    saathi.handle("s1", "H01", say, channel="test")
    assert {b.id for b in _today()} == before


def test_three_unclear_answers_go_to_a_person(village):
    saathi.handle("s2", "H01", "paani chahiye", channel="test")
    for _ in range(3):
        out = saathi.handle("s2", "H01", "gehu ka bhav badh gaya", channel="test")
    with db.session() as s:
        assert s.get(db.AgentRun, out["run_id"]).status == "escalated"


def test_nobody_is_called_about_a_time_already_past():
    """At 10:16 the water can start at once; the farmer must not hear 10:00."""
    from types import SimpleNamespace

    from sinchai_api.agents.saathi import callback_message

    f = SimpleNamespace(language="en", display_name="Ramesh Sahni")
    c = {"kind": "moved", "cause": "free", "old_slots": ["10:30"], "new_slots": ["10:00", "10:30"], "old_m3": 146, "new_m3": 154}
    text = callback_message(f, c, "10:16")
    assert "10:16-11:00" in text and "10:00" not in text
    assert "10:00-11:00" in callback_message(f, c, "09:50")
