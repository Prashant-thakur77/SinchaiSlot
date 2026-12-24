"""One drive, three motors: the changeover sequence, its interlocks, and the Edge kit for other controllers."""

from datetime import datetime, timedelta

import pytest
from sinchai_devices import altivar_map as M
from sinchai_devices.adapter import InProcessAltivar, config_bits
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import LOADS, Changeover, SimContactors, changeovers
from sinchai_devices.edge_kit import CAPABILITIES, EdgeKitAdapter, SimThirdPartyController
from sinchai_devices.flow_meter import SimFlowMeter
from sinchai_edge.controller import EdgeController, MemoryUplink, unlock_code
from sinchai_edge.signing import sign_plan


def running_drive(pv=4.5):
    clock = [0.0]
    m = AltivarModel(clock=lambda: clock[0], pv_kw=lambda t: pv)
    d = InProcessAltivar(m)
    d.start(50)
    for _ in range(150):
        clock[0] += 0.1
        d.read_telemetry()
    return d, m, clock


def test_multimotor_registers_are_from_the_manuals():
    assert [M.addr(x) for x in ("CNFS", "CNF1", "CNF2", "CHM")] == [8020, 8021, 8022, 8025]
    assert config_bits(0) == 0 and config_bits(1) == 1 << 12 and config_bits(2) == 1 << 13


def test_configuration_switches_only_at_standstill():
    d, m, clock = running_drive()
    d.select_configuration(1)
    for _ in range(20):
        clock[0] += 0.1
        d.read_telemetry()
    assert m.config == 0, "a request while running must wait for the stop"
    d.stop()
    for _ in range(120):
        clock[0] += 0.1
        d.read_telemetry()
    assert m.config == 1 and d.active_configuration() == 1


def test_stop_command_keeps_the_selected_configuration():
    d, m, clock = running_drive()
    d.stop()
    d.select_configuration(2)
    for _ in range(120):
        clock[0] += 0.1
        d.read_telemetry()
    d.stop()  # a later command word must carry bits 12/13 again
    for _ in range(5):
        clock[0] += 0.1
        d.read_telemetry()
    assert m.config == 2


def test_full_sequence_in_order_and_only_one_contactor_closed():
    d, m, clock = running_drive()
    k = SimContactors()
    log = Changeover(d, k).run("mill", clock)
    steps = [r["step"] for r in log]
    assert steps == ["stop", "zero", "open", "select", "interlock", "close", "start", "running"]
    assert k.closed == {"K1": False, "K2": True, "K3": False}
    assert m.config == 1 and d.read_telemetry().power_kw > 2.5
    t_open = next(r["t"] for r in log if r["step"] == "open")
    assert t_open >= 4.5, "the contactor opens only after the ramp reaches 0 Hz (the pump's DEC, 5 s)"
    assert m.flow_m3h == 0.0, "no water while the mill runs"
    back = Changeover(d, k, current="mill").run("pump", clock)
    assert back[-1]["step"] == "running" and k.closed["K1"] and not k.closed["K2"]
    assert next(r["t"] for r in back if r["step"] == "open") >= 9.0, "and the mill's takes 10 s"


def test_stuck_contactor_aborts_with_everything_off():
    d, m, clock = running_drive()
    k = SimContactors(stuck_closed="K1")
    c = Changeover(d, k)
    log = c.run("chaff", clock)
    assert log[-1]["step"] == "failed" and "K1 stuck closed" in log[-1]["detail"]
    assert not k.closed["K3"] and m.config == 0
    assert c.current is None and not c.ready("pump"), "a welded pump contactor must be found again, not trusted"


def test_contactor_that_will_not_close_aborts():
    d, m, clock = running_drive()
    log = Changeover(d, SimContactors(fails_to_close="K2")).run("mill", clock)
    assert log[-1]["step"] == "failed" and "K2 did not close" in log[-1]["detail"]
    assert d.read_telemetry().state != "operation_enabled"


def test_interlock_refuses_a_second_contactor():
    k = SimContactors()
    k.set("K2", True)
    assert k.closed == {"K1": True, "K2": False, "K3": False}


def test_batteries_are_not_on_the_drive_output():
    d, _, clock = running_drive()
    with pytest.raises(KeyError):
        Changeover(d, SimContactors()).request("battery", clock[0])
    assert {v["contactor"] for v in LOADS.values()} == {"K1", "K2", "K3"}


def test_changeover_count_for_a_day_plan():
    day = ["idle", "water", "water", "battery", "water", "mill", "battery", "mill", "water", "chaff", "idle"]
    assert changeovers(day) == 3  # pump→mill, mill→pump, pump→chaff
    assert changeovers(["water"] * 10) == 0


def kit(pv=4.0, dry=False):
    clk = {"t": datetime(2024, 12, 10, 10, 0)}
    mono = lambda: (clk["t"] - datetime(2024, 1, 1)).total_seconds()  # noqa: E731
    ctl = SimThirdPartyController(pv_kw=lambda t: pv, clock=mono, dry=dry)
    return EdgeKitAdapter(meter=ctl, relay=ctl, flow=ctl), ctl, clk


def test_edge_kit_runs_a_paid_booking_on_another_controller():
    a, ctl, clk = kit()
    secret = b"s"
    ec = EdgeController("P9", a, secret, MemoryUplink())
    ec.receive_plan(sign_plan(secret, {"pump_id": "P9", "version": 1, "budget_remaining_m3": 100, "slots": [
        {"start": "2024-12-10T10:00", "end": "2024-12-10T11:00", "kind": "water", "booking_id": "B1", "m3": 8.0}]}))
    assert ec.enter_code("B1", unlock_code(secret, "P9", "B1", 8.0, 0))
    for _ in range(360):
        clk["t"] += timedelta(seconds=10)
        ec.step(clk["t"])
    assert not ctl.enabled, "the relay opens when the booked volume is metered"
    assert ec.delivered_m3["B1"] == pytest.approx(8.0, abs=0.5)
    assert ctl.m3 == pytest.approx(ec.delivered_m3["B1"], rel=0.05), "power + pump curve meters the water"


def _old_pump(dry=False, pv=4.0, m3=8.0):
    a, ctl, clk = kit(pv=pv)
    secret = b"s"
    ec = EdgeController("P9", a, secret, MemoryUplink(), flow_meter=SimFlowMeter(lambda: ctl.m3))
    ec.receive_plan(sign_plan(secret, {"pump_id": "P9", "version": 1, "budget_remaining_m3": 100, "slots": [
        {"start": "2024-12-10T10:00", "end": "2024-12-10T14:00", "kind": "water", "booking_id": "B1", "m3": m3, "paid": True}]}))

    def run(minutes):
        for _ in range(int(minutes * 6)):
            clk["t"] += timedelta(seconds=10)
            ec.step(clk["t"])
        return [e for e in ec.events if e.get("type") in ("dry_run_cutoff", "meter_silent", "controller_idle", "slot_completed")]
    return ec, ctl, run


def test_power_without_water_stops_another_makers_pump_and_is_not_billed():
    ec, ctl, run = _old_pump(m3=60.0)
    run(20)
    before = ctl.m3
    ctl.dry = True
    seen = run(10)
    assert [e["type"] for e in seen] == ["dry_run_cutoff", "slot_completed"] and ec.tripped == "dry_run" and not ctl.enabled
    assert seen[1]["method"] == "meter" and seen[1]["m3"] == pytest.approx(before, abs=0.5)


def test_another_makers_controller_that_does_nothing_is_reported_once():
    ec, ctl, run = _old_pump(pv=0.0)
    assert [e["type"] for e in run(45)] == ["controller_idle"] and ctl.enabled and ec.tripped is None


def test_edge_kit_cannot_set_speed_or_switch_motors_and_needs_a_flow_meter_for_dry_run():
    a, ctl, clk = kit(dry=True)
    a.start()
    a.set_reference(30)
    assert ctl.enabled
    with pytest.raises(NotImplementedError):
        a.select_configuration(1)
    a.dry_run(clk["t"])
    clk["t"] += timedelta(seconds=30)
    assert a.dry_run(clk["t"]) is True
    no_meter = EdgeKitAdapter(meter=ctl, relay=ctl)
    assert no_meter.dry_run(clk["t"]) is None
    assert len(CAPABILITIES) >= 8 and all(len(r) == 3 for r in CAPABILITIES)
