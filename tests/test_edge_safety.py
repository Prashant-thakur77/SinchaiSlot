"""Stops that stay stopped: the emergency stop, a machine that stops turning, and faults nobody has a name for."""

from datetime import datetime, timedelta

import pytest
from sinchai_devices import altivar_map as M
from sinchai_devices.changeover import Changeover
from sinchai_devices.physics import PumpModel
from sinchai_edge.controller import EdgeController, MemoryUplink
from test_edge_loads import SECRET, Rig, slot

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


def test_mill_and_cutter_wait_until_the_drive_has_reported_an_emergency_stop(tmp_path):
    """The drive leaves the factory with a bridge from P24 to STO (PKR47019 p.62). While it is in, every red button is dead."""
    r = Rig([slot("10:00", "11:00", "mill"), slot("11:00", "12:00", "water", "B1", 200.0), slot("12:00", "14:00", "chaff")],
            stop_seen=False, state_dir=tmp_path)
    r.run(30)
    said, = r.events("stop_not_seen")
    assert said["load"] == "mill" and not runs(r) and r.edge.waiting_ready is None and not any(r.contactors.closed[k] for k in ("K2", "K3"))
    r.run(40)
    assert runs(r) and r.edge.active.kind == "water", "nobody can reach the shaft of a pump in its well"
    r.run(55)
    assert [e["load"] for e in r.events("stop_not_seen")] == ["mill", "chaff"] and not runs(r)
    r.model.set_sto(True)
    r.run(0.5)
    r.model.set_sto(False)
    assert len(r.events("stop_seen")) == 1 and r.edge.status()["stop_seen"]
    r.edge.acknowledge(r.t)
    r.run(3)
    assert runs(r) and r.edge.active.kind == "chaff"
    power_cut(r, tmp_path)
    r.run(3)
    r.edge.acknowledge(r.t)
    r.run(3)
    assert runs(r) and not r.events("stop_not_seen"), "kept through the night"


@pytest.mark.parametrize("when", ["before the drive is read", "just after it"])
def test_a_stop_that_also_opens_the_contactor_is_a_stop_and_not_a_broken_contactor(when, monkeypatch):
    """The stop relay takes the coils of K2 and K3 away, whatever the drive does."""
    r = at("10:00", "mill")
    r.run(5)
    assert runs(r) and r.contactors.closed["K2"]
    read = r.edge.drive.read_telemetry

    def press() -> None:
        r.model.set_sto(True)
        r.contactors.set("K2", False)

    def pressed_after_this_look():
        t = read()
        monkeypatch.undo()
        press()
        return t

    if when == "just after it":
        monkeypatch.setattr(r.edge.drive, "read_telemetry", pressed_after_this_look)
    else:
        press()
    r.run(1)
    stopped, = r.events("stopped")
    assert stopped["by"] == "wire" and r.edge.tripped is None and not r.events("changeover_failed") and not runs(r)
    r.model.set_sto(False)
    r.edge.acknowledge(r.t)
    r.run(3)
    assert runs(r) and r.contactors.closed["K2"] and r.edge.switches[-1]["from"] is None, "all three contactors are looked at again"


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


SHALLOW = PumpModel(rated_kw=3.7, q_rated_m3h=30, h_rated_m=20, static_head_ratio=0.2)  # water high in the well comes from 19 Hz up


def test_a_pump_that_turns_too_slowly_for_its_motor_rests_and_is_tried_again():
    """Below 30 Hz the motor's bearing has no film of water and little water passes to cool it (Grundfos MS6000 p.11, p.12)."""
    r = Rig([slot("10:00", "11:00", "water", "B1", 200.0), slot("11:00", "12:00", "water", "B2", 10.0)])
    r.model.pump = SHALLOW
    r.pv = lambda t: 0.5 if (t.hour, t.minute) < (10, 45) else 4.4
    slow, longest, starts = 0, 0, []
    for _ in range(6 * 45):
        r.run(1 / 6)
        slow = slow + 10 if 0 < r.model.freq_hz < 30 else 0
        longest = max(longest, slow)
    lows = r.events("pump_low_sun")
    starts = [datetime.fromisoformat(e["ts"]) for e in r.events("slot_started")]
    assert 180 <= longest <= 210 and lows[0]["booking_id"] == "B1" and 0 < lows[0]["freq_hz"] < 30
    assert len(lows) <= 4 and all(b - a >= timedelta(minutes=12) for a, b in zip(starts, starts[1:], strict=False)), "not all morning"
    assert not r.edge.held and not r.edge.tripped and lows[0]["until"] <= starts[1].isoformat()
    r.run(12)
    assert runs(r) and r.edge.active.booking_id == "B1" and r.model.freq_hz > 49, "the sun is back"
    before = r.edge.delivered_m3["B1"]
    r.run(25)
    done = r.events("slot_completed")
    assert done[-1]["booking_id"] == "B2" and done[-1]["m3"] == pytest.approx(10, abs=0.3), "the next farmer has the whole of it"
    assert max(e["m3"] for e in done if e["booking_id"] == "B1") > before > 0, "one total for all the runs of a booking"


def test_a_short_cloud_does_not_stop_the_pump():
    r = at("10:00", "water")
    r.model.pump = SHALLOW
    r.pv = lambda t: 0.5 if t.minute % 10 in (5, 6) else 4.4
    r.run(58)
    assert not r.events("pump_low_sun") and len(r.events("slot_started")) == 1 and runs(r)


def test_a_start_that_the_sun_does_not_carry_is_not_repeated_every_minute():
    """At sunrise the drive wakes up, starts the pump, and its supply falls away under the load."""
    r = at("10:00", "water")
    for _ in range(30):
        r.run(0.5)
        r.model.set_no_sun(True)
        r.run(0.5)
        r.model.set_no_sun(False)
    assert 2 <= len(r.events("slot_started")) <= 4 and len(r.events("pump_low_sun")) == len(r.events("slot_started"))
    r.run(15)
    assert runs(r) and not r.edge.held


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


def power_cut(r, tmp_path):
    """The sun goes and comes back: every contactor drops, the drive forgets its fault and the controller starts from its disk."""
    r.contactors.closed = dict.fromkeys(r.contactors.closed, False)
    r.model.set_dry_run(False)
    r.model.fault, r.model.state, r.model.freq_hz = None, "switch_on_disabled", 0.0
    drive = r.edge.drive
    r.edge = EdgeController("P1", drive, SECRET, MemoryUplink(), state_dir=tmp_path, output=Changeover(drive, r.contactors, current=None))
    r.edge.load_cached_plan()


TRIPS = {
    "a contactor that stuck once": ("changeover", "K1 stuck closed: changeover stopped, all coils off"),
    "a contactor that did not close": ("changeover", "K2 did not close within 0.15 s: all coils off"),
    "a contactor that opened under a running motor": ("changeover", "K1 opened while its motor ran: all coils off"),
    "an earth fault that dried up": ("EPF1", None),
    "a fault of the drive": ("OCF", None),
    "a dry well": ("ULF", None),
}


@pytest.mark.parametrize("what", TRIPS)
def test_a_trip_survives_a_power_cut(what, tmp_path):
    r = Rig([slot("10:00", "10:20", "water", "B1", 200.0), slot("10:20", "14:00", "mill")], state_dir=tmp_path)
    r.run(5)
    assert runs(r)
    if "stuck" in what:
        r.contactors.stuck_closed = "K1"
    elif "not close" in what:
        r.contactors.fails_to_close = "K2"
    elif "opened" in what:
        r.contactors.set("K1", False)
    elif what == "a dry well":
        r.model.set_dry_run(True)
    else:
        r.model.inject_fault(TRIPS[what][0])
    r.run(20)
    why, said = TRIPS[what]
    assert r.edge.tripped == why and not runs(r) and r.edge.stop_n == 1
    assert [e["why"] for e in r.events("changeover_failed")] == ([said] if said else [])
    r.contactors.stuck_closed = r.contactors.fails_to_close = None  # whatever it was, it looks healthy now
    power_cut(r, tmp_path)
    r.run(20)
    assert r.edge.tripped == why and not runs(r) and r.model.freq_hz == 0, "nobody has looked at it"
    assert not r.edge.switches and not any(r.contactors.closed.values()), "not even a contactor moves"
    r.edge.acknowledge(r.t)
    r.run(5)
    assert runs(r) and r.edge.active.kind == "mill" and r.edge.tripped is None
    power_cut(r, tmp_path)
    assert r.edge.tripped is None and not r.edge.held, "the reset is kept too"


def test_a_stop_counts_before_the_first_plan_has_come(tmp_path):
    r = Rig([slot("10:00", "12:00", "water", "B1", 100.0)])
    r.edge = EdgeController("P1", r.edge.drive, SECRET, MemoryUplink(), state_dir=tmp_path)
    r.edge.stop(r.t)
    power_cut(r, tmp_path)
    assert r.edge.held and r.edge.stop_n == 1


@pytest.mark.parametrize("kind", ["water", "mill"])
def test_the_evening_is_not_a_fault(kind, tmp_path):
    """Too little sun for the drive's own supply is USF. It clears by itself, so it must not ask for a person every morning."""
    r = Rig([slot("10:00", "14:00", kind, "B1" if kind == "water" else None, 200.0)], state_dir=tmp_path)
    r.run(5)
    assert runs(r)
    r.model.set_no_sun(True)
    r.run(10)
    assert not r.edge.tripped and not r.events("drive_fault") and not r.events("restart") and r.edge.active is None
    assert r.edge.held == (kind == "mill"), "a mill that stops in front of somebody waits for a person, as at any stop"
    r.model.set_no_sun(False)
    r.run(5)
    assert runs(r) == (kind == "water") and len(r.events("slot_started")) == (2 if kind == "water" else 1)
    if kind == "water":
        power_cut(r, tmp_path)
        r.run(5)
        assert runs(r) and not r.edge.held, "the next morning"


def test_a_drive_from_the_factory_does_not_listen_and_the_controller_says_so(tmp_path):
    """The settings a drive leaves the factory with: it answers on Modbus, but takes its commands from the terminals."""
    from sinchai_devices.adapter import InProcessAltivar
    from sinchai_devices.altivar_model import AltivarModel

    clock = [0.0]
    m = AltivarModel(clock=lambda: clock[0], factory=True)
    d = InProcessAltivar(m)
    d.start(50.0)
    for _ in range(20):
        clock[0] += 1
        t = d.read_telemetry()
    assert t.state == "switch_on_disabled" and t.freq_hz == 0, "the command word changes nothing"
    m.di4 = True  # its other command channel is Modbus, chosen by a wire on DI4
    d.start(50.0)
    clock[0] += 60
    assert d.read_telemetry().freq_hz > 40

    for contactors in (False, True):
        r = Rig([slot("10:00", "14:00", "water", "B1", 200.0)], state_dir=tmp_path / str(contactors))
        r.model.__dict__.update(AltivarModel(pv_kw=r.model.pv_kw, clock=r.model.clock, factory=True).__dict__)
        r.edge.output = Changeover(r.edge.drive, r.contactors, current=None) if contactors else None  # as after power on
        r.run(10)
        said, = r.events("drive_not_set_up")
        assert {k: said[k] for k in ("load", "setting", "reads", "needs")} == (
            {"load": "water", "setting": "CHM", "reads": 0, "needs": "Yes"} if contactors else
            {"load": "water", "setting": "CHCF", "reads": 2, "needs": "Not separate (SIM)"})
        assert not runs(r) and not r.events("slot_started") and not r.events("start_failed") and r.edge.tripped == "drive_setup"
        assert not any(r.contactors.closed.values()) or not contactors


@pytest.mark.parametrize("motor, setting, value", [
    ("pump", "ULT", 0), ("pump", "RFC", 132), ("mill", "CTT", 7), ("mill", "OPL", 1), ("chaff", "ETF", 0), ("chaff", "ATR", 1), ("mill", "CHCF", 2), ("pump", "ADC", 1),
    ("pump", "ACC", 100), ("pump", "DEC", 100), ("pump", "LSP", 0), ("mill", "DEC", 300), ("chaff", "INR", 2)])
def test_one_wrong_setting_of_one_motor_stops_that_motor_only(motor, setting, value):
    from sinchai_devices.commissioning import MOTORS

    order = [m for m in MOTORS if m != motor] + [motor]
    kind = lambda m: "water" if m == "pump" else m  # noqa: E731
    r = Rig([slot(f"1{k}:00", f"1{k + 1}:00", kind(m), "B1" if m == "pump" else None, 200.0) for k, m in enumerate(order)])
    was = r.model._own[MOTORS.index(motor)][M.addr(setting)]
    r.model.set_by_hand(setting, value, MOTORS.index(motor))
    r.run(150)
    said, = r.events("drive_not_set_up")
    assert (said["load"], said["setting"], said["reads"]) == (kind(motor), setting, value)
    assert len(r.events("slot_started")) == 2 and not runs(r) and not any(r.contactors.closed.values())
    r.edge.acknowledge(r.t)  # nobody has changed it
    r.run(3)
    assert len(r.events("drive_not_set_up")) == 2 and not runs(r)
    r.model.set_by_hand(setting, was, MOTORS.index(motor))
    r.edge.acknowledge(r.t)
    r.run(5)
    assert runs(r) and r.edge.active.kind == kind(motor)


def test_a_dry_well_is_found_without_the_drive(tmp_path):
    """The controller's own check, for a drive whose underload function does not see it."""
    r = Rig([slot("10:00", "14:00", "water", "B1", 200.0)])
    r.run(5)
    r.model.set_by_hand("ULT", 0)
    r.model.set_dry_run(True)
    r.run(5)
    assert r.edge.tripped == "dry_run" and not runs(r) and r.events("dry_run_cutoff") and not r.events("drive_fault")
