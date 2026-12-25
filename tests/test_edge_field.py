"""Days without a network: codes typed on the keypad, and readings kept until somebody hears them."""

import json
from datetime import timedelta

import pytest
from sinchai_edge.controller import EdgeController, MemoryUplink, unlock_code
from sinchai_edge.readings import KEEP, Readings
from test_edge_loads import SECRET, Rig, slot

DAY = [slot("10:00", "11:00", "water", "B1", 10.0, paid=False), slot("11:00", "12:00", "water", "B2", 20.0, paid=False),
       slot("12:00", "13:00", "water", "B3", 10.0)]


def test_a_code_alone_opens_the_booking_it_was_made_for():
    r = Rig(DAY)
    code = unlock_code(SECRET, "P1", "B2", 20.0)
    assert r.edge.enter_code_any("123456789") is None
    assert r.events("unlock_rejected")[-1]["booking_id"] is None
    assert r.edge.enter_code_any(code) == "B2"
    assert [s.paid for s in r.edge.plan.slots] == [False, True, True]
    assert r.edge.enter_code_any(code) is None, "good once"
    assert r.edge.enter_code_any(unlock_code(SECRET, "P1", "B3", 10.0)) is None, "B3 is paid already"
    r.edge.command({"type": "unlock", "code": unlock_code(SECRET, "P1", "B1", 10.0)}, r.t)
    assert r.edge.plan.slots[0].paid
    for odd in ("", "१२३४५६७८९", "x" * 5000):
        assert r.edge.enter_code_any(odd) is None
    assert [e["why"] for e in r.events("unlock_rejected")] == ["wrong", "used", "used", "wrong", "wrong", "wrong"]


def test_somebody_who_guesses_codes_has_to_wait(tmp_path):
    r = Rig(DAY, state_dir=tmp_path)
    code = unlock_code(SECRET, "P1", "B2", 20.0)
    r.run(1)
    for n in range(5):
        assert r.edge.enter_code_any(f"{n:09d}") is None
    assert r.edge.enter_code_any(code) is None and r.events("unlock_rejected")[-1]["why"] == "wait"
    r.run(4)
    assert r.edge.enter_code_any(code) is None, "five minutes are not over"
    r.run(2)
    assert r.edge.enter_code_any(code) == "B2"
    for n in range(4):
        assert r.edge.enter_code_any(f"{n:09d}") is None
    assert r.edge.enter_code_any(unlock_code(SECRET, "P1", "B1", 10.0)) == "B1", "a right code in between begins the count again"


def test_a_plan_kept_by_an_older_version_is_still_read(tmp_path):
    r = Rig(DAY, state_dir=tmp_path)
    r.edge.enter_code_any(unlock_code(SECRET, "P1", "B2", 20.0))
    kept = json.loads((tmp_path / "plan.json").read_text())
    kept["slots"] = [{**s, "counter": 4} for s in kept["slots"]]
    (tmp_path / "plan.json").write_text(json.dumps(kept))
    again = EdgeController("P1", r.edge.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    again.load_cached_plan()
    assert [s.paid for s in again.plan.slots] == [False, True, True]


def test_three_days_without_a_network_are_kept_one_a_minute(tmp_path):
    r = Rig([slot("10:00", "11:00", "idle")], state_dir=tmp_path)
    up = r.edge.uplink
    up.connected = False
    r.step_s = 30
    r.run(3 * 24 * 60)
    kept = r.edge.readings.kept
    assert 3 * 24 * 60 - 1 <= len(kept) <= 3 * 24 * 60 + 1 and r.edge.status()["outbox"] >= len(kept)
    first = kept[0]["ts"]

    # the power goes: the readings are on disk, also when the last line was not written to its end
    with (tmp_path / "readings.jsonl").open("a") as f:
        f.write('{"ts": "2024-12-13T10:0')
    again = EdgeController("P1", r.edge.drive, SECRET, MemoryUplink(connected=False), state_dir=tmp_path)
    assert len(again.readings) == len(kept) and again.readings.kept[0]["ts"] == first

    again.uplink.connected = True
    again.load_cached_plan()
    steps = 0
    while len(again.readings):
        steps += 1
        r.t += timedelta(seconds=2)
        before = len(again.uplink.sent)
        again.step(r.t)
        assert len(again.uplink.sent) - before < 250, "not all at once"
    assert steps < 60
    sent = [p for t, p in again.uplink.sent if t.endswith("telemetry") and p.get("stored")]
    assert [p["ts"] for p in sent] == sorted(p["ts"] for p in sent) and sent[0]["ts"] == first and len(sent) == len(kept)
    live = [p for t, p in again.uplink.sent if t.endswith("telemetry") and not p.get("stored")]
    assert len(live) == steps, "what is happening now does not wait behind the past"
    assert not (tmp_path / "readings.jsonl").exists()


@pytest.mark.parametrize("on_disk", [True, False])
def test_the_oldest_reading_goes_first(tmp_path, on_disk):
    path = tmp_path / "readings.jsonl" if on_disk else None
    r = Readings(path)
    n = 2 * KEEP + 500
    for i in range(n):
        r.add({"ts": f"{i:016d}:00", "n": i})
    assert len(r) == KEEP >= 3 * 24 * 60 and r.kept[0]["n"] == n - KEEP
    if path:
        assert [m["n"] for m in Readings(path).kept] == list(range(n - KEEP, n))
        assert path.stat().st_size < 1_000_000
