"""A controller that no longer hears the drive must not keep it running. Every request the controller sends, also one whose
answer is lost, resets the drive's own 5 s timer, so the only sure stop is to be silent."""

import pytest
from sinchai_devices import altivar_map as M
from sinchai_devices.adapter import InProcessAltivar
from test_edge_loads import Rig, slot


class Cable(InProcessAltivar):
    """The drive at the end of a cable. When `broken`, it still hears the controller, but its answers do not arrive."""

    def __init__(self, model):
        super().__init__(model)
        self.broken, self.asked, self.stops = False, [], 0
        model.comm_clock = model.clock

    def _arrived(self):
        self.model.comm_seen()
        self.asked.append(self.model.clock())
        if self.broken:
            raise OSError("no answer")

    def read_telemetry(self):
        t = super().read_telemetry()
        self._arrived()
        return t

    def _w(self, mn, v):
        super()._w(mn, v)
        self.stops += mn == "CMD" and v & 0x0F == M.CMD_SWITCH_ON
        self._arrived()


def rig(slots, budget=500.0, **kw):
    r = Rig(slots, **kw)
    r.step_s = 2  # as in run.py and the firmware: the drive stops after 5 s without a question
    cable = Cable(r.model)
    cable.commission()
    r.edge.drive = r.edge.output.drive = cable
    r.edge.plan.budget_remaining_m3 = budget
    return r, cable


@pytest.mark.parametrize("why", ["the slot ends", "the volume is reached", "the budget is used up"])
def test_a_broken_receive_wire_does_not_let_the_pump_run_on(why):
    end = "10:20" if why == "the slot ends" else "12:00"
    r, cable = rig([slot("10:00", end, "water", "B1", 9.0 if why == "the volume is reached" else 300.0)],
                   budget=9.0 if why == "the budget is used up" else 500.0)
    true = [0.0]

    def run(minutes):
        for _ in range(int(minutes * 60)):
            r.run(1 / 60)
            r.model.tick()
            true[0] += r.model.flow_m3h / 3600

    run(15)
    before, cable.broken = true[0], True
    run(180)
    assert r.model.state != "operation_enabled" and r.model.freq_hz == 0
    assert true[0] - before < 30 * 30 / 3600, "no more than some 25 seconds of water: 10 to notice, 5 of the drive's timer, its ramp"
    assert len(r.events("drive_silent")) == 1 and len(r.events("slot_completed")) == 1
    assert not any(r.contactors.closed.values()), "and the contactor is open"
    assert r.edge.status()["drive_silent"] is True


def test_it_sends_one_stop_then_nothing_until_the_drive_has_stopped_itself():
    r, cable = rig([slot("10:00", "12:00", "water", "B1", 300.0)])
    r.run(5)
    stops, cable.broken = cable.stops, True
    r.run(5)
    assert cable.stops == stops + 1
    gaps = [b - a for a, b in zip(cable.asked, cable.asked[1:], strict=False)]
    assert max(gaps) >= 30, "the drive's 5 s timer runs out"
    silent = r.model.clock() - 240
    assert all(b - a >= 30 for a, b in zip(cable.asked, cable.asked[1:], strict=False) if a > silent), "one question now and then"


def test_the_contactor_opens_only_after_the_ramp():
    r, cable = rig([slot("10:00", "12:00", "water", "B1", 300.0)])
    r.run(5)
    cable.broken = True
    while any(r.contactors.closed.values()):
        r.model.tick()
        r.run(1 / 60)
    assert r.events("drive_silent") and r.model.freq_hz == 0, "not under load"


def test_it_goes_on_when_the_drive_answers_again_and_stands_still():
    r, cable = rig([slot("10:00", "12:00", "water", "B1", 300.0)])
    r.run(5)
    cable.broken = True
    r.run(10)
    r.model.regs[M.addr("SLL")], r.model.regs[M.addr("TTO")] = M.SLL_FREEWHEEL_FAULT, 100  # it lost its power: factory settings
    cable.broken = False
    r.run(3)
    assert r.events("drive_answers") and r.edge.active.booking_id == "B1" and r.model.freq_hz > 45
    assert r.contactors.closed == {"K1": True, "K2": False, "K3": False}
    assert r.model.regs[M.addr("SLL")] == M.SLL_PER_STT and r.model.regs[M.addr("TTO")] == 50, "commissioned again"


def test_it_does_not_go_on_from_a_drive_that_still_turns():
    r, cable = rig([slot("10:00", "12:00", "water", "B1", 300.0)])
    r.model.regs[M.addr("TTO")] = 65_000  # somebody changed the drive's timer
    r.run(5)
    stop, cable.stop = cable.stop, cable._arrived  # and it does not take the stop either
    cable.broken = True
    r.run(5)
    cable.broken = False
    r.run(5)
    assert r.edge.active is None and not r.events("drive_answers"), "a running drive is not one to go on from"
    cable.stop = stop
    r.run(3)
    assert r.events("drive_answers") and r.edge.active.booking_id == "B1"


def test_a_short_gap_changes_nothing():
    r, cable = rig([slot("10:00", "12:00", "water", "B1", 300.0)])
    r.run(5)
    m3, cable.broken = r.edge.delivered_m3["B1"], True
    r.run(8 / 60)
    cable.broken = False
    r.run(1)
    assert not r.events("drive_silent") and len(r.events("slot_started")) == 1
    assert r.edge.delivered_m3["B1"] == pytest.approx(m3 + 30 * 68 / 3600, abs=0.05), "the gap is made up for"


def test_silence_in_a_changeover_ends_with_all_contactors_open_and_no_motor():
    r, cable = rig([slot("10:00", "10:10", "water", "B1", 300.0), slot("10:10", "12:00", "mill")])
    while r.edge.output.state != "start":
        r.run(1 / 60)
    cable.broken = True
    r.run(5)
    assert not r.edge.switching and not any(r.contactors.closed.values()) and r.model.state != "operation_enabled"
    assert r.edge.tripped is None and not r.edge.held


def test_every_motor_stops_on_the_ramp_when_the_controller_goes_silent():
    """The drive keeps its fault settings for each motor, so the pump's answer to a silent controller is not the mill's."""
    r, cable = rig([slot("10:00", "10:10", "water", "B1", 300.0), slot("10:10", "10:20", "mill"), slot("10:20", "12:00", "chaff")])
    for minutes, load in ((8, "water"), (10, "mill"), (10, "chaff")):
        r.run(minutes)
        assert r.edge.active.kind == load and r.model.regs[M.addr("SLL")] == M.SLL_PER_STT
    cable.broken = True
    r.run(2)
    assert r.model.state != "operation_enabled" and r.model.fault is None


def test_stop_and_reset_survive_a_drive_that_does_not_answer():
    r, cable = rig([slot("10:00", "12:00", "water", "B1", 300.0)])
    r.run(5)
    cable.broken = True
    r.run(2)
    r.edge.stop(r.t)
    r.edge.acknowledge(r.t)
    r.edge.stop(r.t)
    cable.broken = False
    r.run(5)
    assert r.edge.held and r.model.state != "operation_enabled"


def test_the_main_loop_survives_a_drive_that_goes_away(monkeypatch):
    """run.py over a real Modbus port: the library's own errors arrive as something the controller understands."""
    from sinchai_edge.controller import EdgeController, MemoryUplink
    from test_devices import modbus_drive

    with modbus_drive() as (drive, model):
        ec = EdgeController("P1", drive, b"s", MemoryUplink())
        from datetime import datetime, timedelta
        t = datetime(2024, 12, 10, 10)
        assert ec.step(t).state == "switch_on_disabled"
        drive.client.close()
        monkeypatch.setattr(drive.client, "connect", lambda: False)
        for k in range(1, 9):
            assert ec.step(t + timedelta(seconds=2 * k)) is None
        assert [e["type"] for e in ec.events if e["kind"] == "event"] == ["drive_silent"]
