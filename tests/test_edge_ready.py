"""The ready button and the horn: a machine fed by hand moves only after somebody at it said so, and everybody heard it."""

from datetime import timedelta

import pytest
from test_edge_loads import Rig, slot


def rig(slots, **kw):
    r = Rig(slots, **kw)
    r.helper, r.horn = False, []
    r.edge.horn = lambda on: r.horn.append((r.model.clock(), on))
    return r


def runs(r) -> bool:
    return r.model.state == "operation_enabled"


def horn_s(r) -> list[float]:
    return [b[0] - a[0] for a, b in zip(r.horn[::2], r.horn[1::2], strict=True)]


@pytest.mark.parametrize("kind", ["mill", "chaff"])
def test_a_machine_fed_by_hand_waits_for_the_button_and_then_the_horn(kind):
    r = rig([slot("10:00", "12:00", kind)])
    r.run(30)
    assert not runs(r) and not r.edge.switches and r.edge.status()["waiting_ready"] == r.edge.waiting_ready == kind
    assert [e["waiting_ready"] for e in r.edge.events if e["kind"] == "telemetry"][-1] == kind
    r.edge.press_ready(r.t)
    r.step(1)
    assert r.horn == [(r.model.clock(), True)] and r.edge.waiting_ready is None and r.edge.switching
    while r.horn[-1][1]:
        assert not r.edge._changing and not runs(r), "nothing moves while the horn sounds, not even a contactor"
        r.step(1)
    r.run(2)
    assert runs(r) and r.edge.active.kind == kind and horn_s(r) == [5]
    pressed, = r.events("ready_pressed")
    assert pressed["load"] == kind and pressed["by"] == "button" and r.events("horn")[0]["load"] == kind


def test_the_horn_also_sounds_when_the_machine_is_connected_already():
    r = rig([slot("10:00", "10:20", "mill"), slot("10:20", "10:30", "idle"), slot("10:30", "11:00", "mill")])
    r.run(1)
    r.edge.press_ready(r.t)
    r.run(29)
    r.run(5)
    assert not runs(r) and r.edge.waiting_ready == "mill", "a press is good for one run"
    r.edge.press_ready(r.t)
    r.run(1)
    assert runs(r) and horn_s(r) == [5, 5] and len(r.edge.switches) == 1


def test_a_press_before_the_hour_counts_for_fifteen_minutes():
    slots = [slot("10:00", "10:30", "water", "B1", 200.0), slot("10:30", "12:00", "mill")]
    r = rig(slots)
    r.run(20)
    r.edge.press_ready(r.t)
    r.run(12)
    assert runs(r) and r.edge.active.kind == "mill"
    r = rig(slots)
    r.run(10)
    r.edge.press_ready(r.t)
    r.run(25)
    assert not runs(r) and r.edge.waiting_ready == "mill", "twenty minutes later nobody may be standing there"


def test_the_pump_needs_no_button():
    r = rig([slot("10:00", "11:00", "water", "B1", 200.0)])
    r.run(2)
    assert runs(r) and not r.horn and r.edge.waiting_ready is None


def test_the_sun_of_a_machine_nobody_stands_at_goes_to_the_battery():
    r = rig([slot("10:00", "11:00", "mill")], load_kwh={"mill": 8.0, "battery": 2.0})
    r.run(40)
    assert not runs(r) and r.edge.load_kwh("battery", "2024-12-10") > 0.5


@pytest.mark.parametrize("why", ["stop", "emergency", "fault"])
def test_after_a_stop_somebody_presses_again(why):
    r = rig([slot("10:00", "12:00", "mill")])
    r.edge.press_ready(r.t)
    r.run(5)
    assert runs(r)
    if why == "stop":
        r.edge.stop(r.t)
    elif why == "emergency":
        r.model.set_sto(True)
        r.run(1)
        r.model.set_sto(False)
    else:
        r.model.inject_fault("OCF")
    r.run(1)
    r.edge.press_ready(r.t)  # a press before the reset does not count
    r.edge.acknowledge(r.t)
    r.run(10)
    assert not runs(r) and r.edge.waiting_ready == "mill"
    r.edge.press_ready(r.t)
    r.run(1)
    assert runs(r)


def test_a_press_while_the_machine_runs_does_not_start_the_next_one():
    r = rig([slot("10:00", "10:20", "mill"), slot("10:20", "11:00", "chaff")])
    r.edge.press_ready(r.t)
    r.run(15)
    r.edge.press_ready(r.t)
    r.run(10)
    assert not runs(r) and r.edge.waiting_ready == "chaff" and len(r.events("ready_pressed")) == 1


def test_a_farmer_who_pays_while_the_horn_sounds_gets_the_water():
    r = rig([slot("10:00", "11:00", "water", "B1", 40.0, paid=False)])
    r.edge.press_ready(r.t)
    r.step(1)
    assert r.horn[-1][1] is True
    r.send(2, [slot("10:00", "11:00", "water", "B1", 40.0, paid=True)])
    r.run(3)
    assert r.edge.active.booking_id == "B1" and r.horn[-1][1] is False


def test_a_start_that_failed_needs_the_button_again(monkeypatch):
    r = rig([slot("10:00", "11:00", "chaff")])

    def deaf(hz):
        raise TimeoutError("no reply on Modbus")

    monkeypatch.setattr(r.edge.drive, "start", deaf)
    r.edge.press_ready(r.t)
    r.run(1)
    monkeypatch.undo()
    r.run(10)
    assert not runs(r) and r.edge.waiting_ready == "chaff", "minutes later it would start without a warning"


def test_a_clock_set_back_does_not_keep_the_button_or_the_horn():
    r = rig([slot("08:00", "12:00", "mill")])
    r.edge.press_ready(r.t)
    r.step(1)
    r.t -= timedelta(hours=1)
    r.run(10)
    assert not runs(r) and r.horn[-1][1] is False and r.edge.waiting_ready == "mill"
