"""One drive, three machines, one day: the Edge runs the plan's mill and chaff-cutter hours itself, keeps the
batteries off the array while the drive is tracking the sun, and writes one total per machine."""

from datetime import datetime, timedelta

import pytest
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_devices.charger import SimCharger
from sinchai_edge.controller import EdgeController, MemoryUplink, MqttUplink

DAY = "2024-12-10"


class Rig:
    def __init__(self, slots, pv=lambda t: 4.4, load_kwh=None, state_dir=None):
        self.t = datetime(2024, 12, 10, 10, 0)
        self.pv = pv
        self.model = AltivarModel(pv_kw=lambda t: self.pv(self.t), clock=lambda: (self.t - datetime(2024, 1, 1)).total_seconds())
        self.contactors = SimContactors()
        drive = InProcessAltivar(self.model)
        self.edge = EdgeController(
            "P1", drive, b"test-secret", MemoryUplink(), state_dir=state_dir, output=Changeover(drive, self.contactors),
            charger=SimCharger(spare_kw=lambda: self.pv(self.t) - self.model.power_kw, clock=self.model.clock))
        self.slots = slots
        self.load_kwh = load_kwh or {"mill": 8.0, "chaff": 3.0, "battery": 0.0}
        self.send(1)

    def send(self, version, slots=None):
        self.edge.receive_plan({"pump_id": "P1", "version": version, "budget_remaining_m3": 500.0,
                                "load_kwh": self.load_kwh, "slots": slots or self.slots})

    def run(self, minutes):
        end = self.t + timedelta(minutes=minutes)
        while self.t < end:
            self.t += timedelta(seconds=1 if self.edge.switching else 10)
            self.edge.step(self.t)

    def events(self, typ):
        return [e for e in self.edge.events if e.get("type") == typ]


def slot(start, end, kind, booking=None, m3=0.0, paid=True):
    return {"start": f"{DAY}T{start}", "end": f"{DAY}T{end}", "kind": kind, "booking_id": booking, "m3": m3, "paid": paid}


def test_pump_mill_and_chaff_cutter_share_the_drive_and_the_energy_adds_up():
    r = Rig([slot("10:00", "11:00", "water", "B1", 100.0), slot("11:00", "12:00", "mill"), slot("12:00", "13:00", "chaff")])
    r.run(181)
    assert [(s["from"], s["to"]) for s in r.edge.switches] == [("pump", "mill"), ("mill", "chaff")]
    assert all(5 < s["seconds"] < 60 for s in r.edge.switches)
    loads = {e["load"]: e["kwh"] for e in r.events("load_completed")}
    assert set(loads) == {"mill", "chaff"} and min(loads.values()) > 1.0
    total = sum(r.edge.kwh_by_booking.values())
    assert total == pytest.approx(r.model.energy_wh / 1000, rel=0.02), "the receipts must explain the drive's own counter"
    assert len(r.events("slot_completed")) == 1


def test_two_contactors_are_never_closed_together():
    r = Rig([slot("10:00", "10:20", "mill"), slot("10:20", "10:40", "chaff"), slot("10:40", "11:00", "water", "B1", 50.0)])
    end = r.t + timedelta(minutes=61)
    while r.t < end:
        r.t += timedelta(seconds=1)
        r.edge.step(r.t)
        assert sum(r.contactors.closed.values()) <= 1
    assert [s["to"] for s in r.edge.switches] == ["mill", "chaff", "pump"]


def test_water_nobody_paid_for_gives_its_sun_to_the_mill():
    r = Rig([slot("10:00", "11:00", "water", "B1", 40.0, paid=False)])
    r.run(30)
    assert r.edge.active.kind == "mill" and r.edge.delivered_m3.get("B1", 0) == 0
    r.send(2, [slot("10:00", "11:30", "water", "B1", 40.0, paid=True)])  # the payment arrives
    r.run(20)
    assert r.edge.active.booking_id == "B1" and r.edge.delivered_m3["B1"] > 3


def test_a_machine_stops_at_its_daily_energy():
    r = Rig([slot("10:00", "13:00", "mill")], load_kwh={"mill": 2.0})
    r.run(120)
    done = r.events("load_completed")
    assert len(done) == 1 and done[0]["kwh"] == pytest.approx(2.0, abs=0.05)
    assert r.model.state != "operation_enabled"


def test_mill_stops_when_the_sun_is_too_weak_to_grind():
    r = Rig([slot("10:00", "11:00", "mill")], pv=lambda t: 4.0 if t.minute < 15 else 1.2)
    r.run(40)
    assert r.events("mill_low_sun") and r.edge.active is None


def test_batteries_take_only_sun_the_drive_cannot_use():
    seen = []
    r = Rig([slot("10:00", "11:00", "water", "B1", 200.0), slot("11:00", "12:00", "idle")],
            pv=lambda t: 3.0 if t.hour == 10 and t.minute < 30 else 4.8, load_kwh={"battery": 1.0})
    end = r.t + timedelta(minutes=120)
    while r.t < end:
        r.t += timedelta(seconds=10)
        t = r.edge.step(r.t)
        seen.append((r.t, r.edge.charger.on, t.freq_hz, t.state))
    tracking = [s for s in seen if s[1] and 0 < s[2] < 49.4]
    assert not tracking, "two trackers must never work on one string of panels"
    assert any(s[1] for s in seen), "spare sun at full speed charges the packs"
    battery = [e for e in r.events("load_completed") if e["load"] == "battery"]
    assert len(battery) == 1 and battery[0]["kwh"] == pytest.approx(1.0, abs=0.05)


def test_stuck_contactor_stops_everything_until_someone_looks():
    r = Rig([slot("10:00", "10:30", "water", "B1", 100.0), slot("10:30", "11:30", "mill")])
    r.run(25)
    r.contactors.stuck_closed = "K1"
    r.run(20)
    assert r.edge.tripped == "changeover" and r.events("changeover_failed")
    assert r.model.state != "operation_enabled" and r.edge.active is None
    r.contactors.stuck_closed = None  # freed by the operator, then acknowledged
    r.edge.acknowledge(r.t)
    r.run(10)
    assert r.edge.tripped is None and r.edge.active.kind == "mill"


def test_a_drive_that_does_not_answer_is_tried_again(monkeypatch):
    r = Rig([slot("10:00", "11:00", "water", "B1", 100.0)])
    real, calls = r.edge.drive.start, []

    def start(hz):
        calls.append(hz)
        if len(calls) < 4:
            raise TimeoutError("no reply on Modbus")
        real(hz)

    monkeypatch.setattr(r.edge.drive, "start", start)
    r.run(10)
    assert len(r.events("start_failed")) == 3 and r.edge.delivered_m3["B1"] > 1


def test_broker_restart_does_not_lose_the_plan_topic():
    up = MqttUplink.__new__(MqttUplink)
    up.connected, up.topics, asked = False, [], []

    class Client:
        def message_callback_add(self, topic, fn):
            self.fn = fn

        def subscribe(self, topic, qos):
            asked.append(topic)

    up.c = Client()
    got = []
    up.subscribe("sinchai/P1/plan", got.append)
    up._on_connect()
    up.connected = False
    up._on_connect()  # the broker came back with no memory of us
    assert asked == ["sinchai/P1/plan"] * 2
    bad = type("M", (), {"payload": b"not json", "topic": "sinchai/P1/plan"})
    up.c.fn(None, None, bad)  # must not raise: that would end the network thread
    up.c.fn(None, None, type("M", (), {"payload": b'{"version": 3}', "topic": "t"}))
    assert got == [{"version": 3}]


def test_state_files_are_replaced_whole(tmp_path):
    r = Rig([slot("10:00", "11:00", "mill")], state_dir=tmp_path)
    r.run(10)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["plan.json", "state.json"]
