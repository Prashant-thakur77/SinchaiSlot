"""Stops that stay stopped: the emergency stop, a machine that stops turning, and faults nobody has a name for."""

from datetime import timedelta

import pytest
from sinchai_devices import altivar_map as M
from test_edge_loads import Rig, slot

DAY = [slot("10:00", "11:00", "water", "B1", 100.0), slot("11:00", "12:00", "mill"), slot("12:00", "13:00", "chaff")]


def runs(r) -> bool:
    return r.model.state == "operation_enabled"


def at(start, kind):
    return Rig([slot(start, "13:00", kind, "B1" if kind == "water" else None, 200.0)])


@pytest.mark.parametrize("kind", ["water", "mill", "chaff"])
def test_the_emergency_stop_holds_after_it_is_released(kind):
    r = at("10:00", kind)
    r.run(5)
    assert runs(r)
    r.model.set_sto(True)
    r.run(5)
    stopped, = r.events("stopped")
    assert stopped["by"] == "wire" and r.edge.held and r.edge.active is None
    r.edge.acknowledge(r.t)
    assert r.edge.held and r.events("reset_refused"), "no reset while the button is still in"
    r.model.set_sto(False)
    r.run(20)
    assert not runs(r) and r.model.freq_hz == 0 and not r.events("restart"), "letting the button go starts nothing"
    r.edge.acknowledge(r.t)
    r.run(3)
    assert runs(r) and r.edge.active.kind == kind and len(r.events("stopped")) == 1


def test_the_emergency_stop_is_seen_while_nothing_runs_and_in_a_changeover():
    r = Rig([slot("10:00", "10:30", "idle"), slot("10:30", "12:00", "mill")])
    r.run(5)
    r.model.set_sto(True)
    r.run(1)
    r.model.set_sto(False)
    r.run(40)
    assert r.edge.held and not runs(r), "pressed before the slot, so the slot does not start"
    r.edge.acknowledge(r.t)
    while r.edge.output.state != "start":
        r.run(1 / 60)
    r.model.set_sto(True)
    r.run(2)
    r.model.set_sto(False)
    r.run(5)
    assert [e["by"] for e in r.events("stopped")] == ["wire", "wire"]
    assert not r.edge.switching and not runs(r) and r.edge.active is None


@pytest.mark.parametrize("kind", ["mill", "chaff"])
@pytest.mark.parametrize("how", ["the drive stops", "the sun is gone"])
def test_a_machine_that_stops_by_itself_is_not_started_again(kind, how):
    r = at("10:00", kind)
    r.run(5)
    if how == "the drive stops":
        r.model.state = "switched_on"
    else:
        r.pv = lambda t: 0.0
    r.run(1)
    r.pv = lambda t: 4.4
    r.run(20)
    assert not runs(r) and r.model.freq_hz == 0 and not r.events("restart")
    stopped, = r.events("stopped")
    assert stopped["by"] == "machine" and r.edge.status()["held"]
    assert len(r.events("load_completed")) == 1, "what it used is on a receipt"


def test_the_pump_is_started_again_when_it_was_not_the_emergency_stop():
    r = at("10:00", "water")
    r.run(5)
    r.model.state = "switched_on"
    r.run(2)
    assert runs(r) and len(r.events("restart")) == 1 and not r.edge.held


def test_a_cutter_in_weak_sun_ends_before_it_stands_still():
    r = Rig([slot("10:00", "12:00", "chaff"), slot("12:00", "13:00", "water", "B1", 20.0)])
    r.run(5)
    r.pv = lambda t: 0.4 if t.hour < 12 else 4.4
    r.run(20)
    assert r.events("chaff_low_sun") and not r.edge.held and r.edge.active is None
    r.run(100)
    assert r.edge.active.booking_id == "B1", "the next farmer does not wait for a reset"


@pytest.mark.parametrize("name, lft", [("TSF", 0), ("SCF2", 0), (None, 250)])
def test_a_fault_without_a_known_number_is_a_fault(name, lft):
    assert not any(f.lft_value == lft for f in M.faults().values())
    r = at("10:00", "water")
    r.run(5)
    r.model.inject_unlisted(lft) if name is None else r.model.inject_fault(name)
    t = r.edge.drive.read_telemetry()
    assert (t.fault, t.fault_lft) == (f"LFT {lft}", lft)
    r.run(10)
    fault, = r.events("drive_fault")
    assert fault["fault"] == f"LFT {lft}" and fault["lft"] == lft and r.edge.tripped == f"LFT {lft}"
    assert not r.events("restart") and r.edge.active is None
    r.edge.acknowledge(r.t)
    r.run(2)
    assert runs(r) and r.edge.tripped is None


def test_a_number_left_over_from_the_last_fault_is_not_a_fault():
    r = at("10:00", "water")
    r.run(5)
    r.model.regs[M.addr("LFT")] = 16
    real = r.model._publish
    r.model._publish = lambda: (real(), r.model.regs.update({M.addr("LFT"): 16}))
    r.run(5)
    assert runs(r) and r.edge.drive.read_telemetry().fault is None, "the status word decides, not the last number"


def test_the_simulated_drive_takes_the_emergency_stop_over_modbus():
    from sinchai_devices.sim_server import SIM_CTRL_FAULT, SIM_CTRL_STO
    from test_devices import modbus_drive

    with modbus_drive() as (drive, model):
        drive.start(50)
        write = lambda a, v: drive.client.write_register(a, v, device_id=1)  # noqa: E731
        write(SIM_CTRL_STO, 1)
        assert drive.read_telemetry().sto and not drive.read_telemetry().fault
        with pytest.raises(TimeoutError):
            drive.start(50)
        write(SIM_CTRL_STO, 0)
        t = drive.read_telemetry()
        assert not t.sto and t.state == "switch_on_disabled"
        write(SIM_CTRL_FAULT, 250)
        assert drive.read_telemetry().fault == "LFT 250"


def test_a_stop_by_a_person_says_so():
    r = at("10:00", "mill")
    r.run(5)
    r.edge.stop(r.t + timedelta(seconds=1))
    assert r.events("stopped")[0]["by"] == "person"
