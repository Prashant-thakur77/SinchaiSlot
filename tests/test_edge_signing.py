"""Plans and resets are signed: who gets into the broker, or onto the line to it, can stop a machine but never start one."""

import copy
import json
from datetime import datetime

import pytest
from sinchai_edge import signing
from sinchai_edge.controller import unlock_code
from test_edge_loads import SECRET, Rig, slot

PLAN = {"pump_id": "P1", "version": 2, "budget_remaining_m3": 120.5, "load_kwh": {"mill": 8.0, "chaff": 2.75},
        "slots": [{"start": "2024-12-10T10:00", "end": "2024-12-10T10:30", "kind": "water", "booking_id": "B1", "m3": 12.345, "paid": True},
                  {"start": "2024-12-10T10:30", "end": "2024-12-10T11:00", "kind": "idle"}]}


def rig():
    return Rig([slot("10:00", "11:00", "idle")])


def refused(r):
    return [e["why"] for e in r.events("plan_refused")]


def test_the_signed_text_is_the_one_in_the_protocol():
    """docs/edge-protocol.md shows this plan, its text and its signature. Whoever writes another controller starts from there."""
    from pathlib import Path

    text = signing.plan_text(PLAN)
    assert text == ("plan|P1|2|120500|8000|2750|0\n2024-12-10T10:00|2024-12-10T10:30|water|B1|12345|1\n"
                    "2024-12-10T10:30|2024-12-10T11:00|idle||0|0")
    doc = (Path(__file__).resolve().parents[1] / "docs" / "edge-protocol.md").read_text()
    assert text in doc and signing.mac(SECRET, text) in doc and signing.mac(SECRET, "reset_fault|P1|3") in doc


def test_a_signed_plan_is_taken_over_also_after_a_trip_through_json():
    r = rig()
    r.edge.receive_plan(json.loads(json.dumps(signing.sign_plan(SECRET, PLAN))))
    assert r.edge.plan.version == 2 and not refused(r)


def test_changes_to_a_signed_plan_are_seen():
    good = signing.sign_plan(SECRET, PLAN)

    def changed(**kw):
        p = copy.deepcopy(good)
        first = {k: v for k, v in kw.items() if k in p["slots"][0]}
        p["slots"][0].update(first)
        return {**p, **{k: v for k, v in kw.items() if k not in first}}

    unpaid = copy.deepcopy(PLAN)
    unpaid["slots"][0]["paid"] = False
    stolen = signing.sign_plan(SECRET, unpaid)
    stolen["slots"][0]["paid"] = True
    bad = [changed(mac=None), changed(mac=""), changed(mac=5), changed(mac="0" * 64), changed(mac="é"), changed(version=3),
           changed(budget_remaining_m3=9999.0), changed(load_kwh={"mill": 99.0}), changed(m3=99.0), changed(kind="mill"),
           changed(booking_id="B2"), changed(end="2024-12-10T17:00"), changed(slots=good["slots"][:1]), stolen,
           signing.sign_plan(b"another secret", PLAN), PLAN]
    r = rig()
    for p in bad:
        r.edge.receive_plan(p)
    assert refused(r) == ["signature"] * len(bad) and r.edge.plan.version == 1
    assert signing.good(b"", signing.plan_text(PLAN), signing.sign_plan(b"", PLAN)["mac"]) is False, "an empty secret is no secret"


def test_a_signed_plan_for_another_pump_or_an_old_one_is_refused():
    r = rig()
    r.edge.receive_plan(signing.sign_plan(SECRET, {**PLAN, "pump_id": "P2"}))
    r.edge.receive_plan(signing.sign_plan(SECRET, PLAN))
    r.edge.receive_plan(signing.sign_plan(SECRET, PLAN))  # the broker sends its last plan again on every connection
    r.edge.receive_plan(signing.sign_plan(SECRET, {**PLAN, "version": 1}))
    assert refused(r) == ["pump_id", "version"] and [e["version"] for e in r.events("plan_accepted")] == [1, 2]


@pytest.mark.parametrize("field", ["booking_id", "kind", "start"])
def test_the_signs_that_divide_the_text_are_not_allowed_in_it(field):
    p = copy.deepcopy(PLAN)
    p["slots"][0][field] = "B1|99000|1\n2024-12-10T10:30"
    with pytest.raises(ValueError):
        signing.sign_plan(SECRET, p)
    with pytest.raises(ValueError):
        rig().edge.receive_plan({**p, "mac": "0" * 64})


def test_a_reset_is_signed_and_works_once(tmp_path):
    r = Rig([slot("10:00", "12:00", "water", "B1", 100.0)], state_dir=tmp_path)
    r.run(2)
    r.edge.command({"type": "stop"}, r.t)
    assert r.edge.held and r.edge.status()["stop_n"] == 1, "a stop needs no signature"
    first = signing.sign_command(SECRET, "P1", "reset_fault", 1)
    wrong = [{"type": "reset_fault"}, {**first, "mac": "0" * 64}, {**first, "stop_n": 2}, {**first, "stop_n": "1"}, {**first, "stop_n": True},
             signing.sign_command(b"x", "P1", "reset_fault", 1), signing.sign_command(SECRET, "P2", "reset_fault", 1)]
    for msg in wrong:
        r.edge.command(msg, r.t)
    assert r.edge.held and {e["why"] for e in r.events("command_refused")} == {"signature"}
    r.edge.command(first, r.t)
    assert not r.edge.held
    r.edge.command(first, r.t)  # nothing is stopped now
    r.edge.stop(r.t)
    r.edge.command(first, r.t)
    assert r.edge.held and [e["why"] for e in r.events("command_refused")][-2:] == ["old", "old"]

    from sinchai_edge.controller import EdgeController, MemoryUplink
    again = EdgeController("P1", r.edge.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    again.load_cached_plan()
    again.command(first, r.t)
    assert again.held and again.stop_n == 2, "the count is kept through a power cut"


@pytest.mark.parametrize("cause", ["fault", "dry well", "contactor"])
def test_every_kind_of_standstill_has_its_own_number(cause):
    r = Rig([slot("10:00", "10:30", "water", "B1", 100.0), slot("10:30", "12:00", "mill")])
    r.run(3)
    if cause == "fault":
        r.model.inject_fault("OCF")
    elif cause == "dry well":
        r.model.set_dry_run(True)
    else:
        r.contactors.stuck_closed = "K1"
    r.run(40)
    assert r.edge.tripped and r.edge.stop_n == 1
    r.edge.command(signing.sign_command(SECRET, "P1", "reset_fault", 1), r.t)
    assert r.edge.tripped is None


def test_half_a_litre_does_not_make_two_codes():
    """Python rounds 102.5 down to the even number and C rounds it up; with whole numbers both give the same code."""
    assert unlock_code(SECRET, "P1", "B1", 10.25, 0) == unlock_code(SECRET, "P1", "B1", 10.3, 0)
    assert unlock_code(SECRET, "P1", "B1", 10.24, 0) == unlock_code(SECRET, "P1", "B1", 10.2, 0)


def test_the_village_signs_the_plan_it_gives_its_own_edge(seeded):
    from sinchai_api import state

    st = state.build_state()
    assert st.edge.plan is not None and not [e for e in st.edge.events if e.get("type") == "plan_refused"]
    assert datetime.fromisoformat(st.edge.plan.slots[0].start).date().isoformat() == st.day
