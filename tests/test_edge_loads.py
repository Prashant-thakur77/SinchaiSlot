"""One drive, three machines, one day: the Edge runs the plan's mill and chaff-cutter hours itself, keeps the
batteries off the array while the drive is tracking the sun, and writes one total per machine."""

import socket
import ssl
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sinchai_devices import altivar_map as M
from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_devices.charger import SimCharger
from sinchai_edge.controller import EdgeController, MemoryUplink, MqttUplink
from sinchai_edge.signing import sign_plan

DAY = "2024-12-10"
SECRET = b"test-secret"


class Rig:
    step_s = 10
    helper = True  # somebody at the mill and the cutter presses the ready button when it is their time

    def __init__(self, slots, pv=lambda t: 4.4, load_kwh=None, state_dir=None, meter=None, stop_seen=True):
        self.t = datetime(2024, 12, 10, 10, 0)
        self.pv = pv
        self.model = AltivarModel(pv_kw=lambda t: self.pv(self.t), clock=lambda: (self.t - datetime(2024, 1, 1)).total_seconds())
        self.contactors = SimContactors()
        drive = InProcessAltivar(self.model)
        self.edge = EdgeController(
            "P1", drive, SECRET, MemoryUplink(), state_dir=state_dir, output=Changeover(drive, self.contactors), stop_seen=stop_seen,
            charger=SimCharger(spare_kw=lambda: self.pv(self.t) - self.model.power_kw, clock=self.model.clock),
            flow_meter=meter and meter(self.model))
        self.slots = slots
        self.load_kwh = load_kwh or {"mill": 8.0, "chaff": 3.0, "battery": 0.0}
        self.send(1)

    def send(self, version, slots=None):
        self.edge.receive_plan(sign_plan(SECRET, {"pump_id": "P1", "version": version, "budget_remaining_m3": 500.0,
                                                  "load_kwh": self.load_kwh, "slots": slots or self.slots}))

    def run(self, minutes):
        end = self.t + timedelta(minutes=minutes)
        while self.t < end:
            self.step(1 if self.edge.switching else self.step_s)

    def step(self, seconds):
        self.t += timedelta(seconds=seconds)
        t = self.edge.step(self.t)
        if self.helper and self.edge.waiting_ready:
            self.edge.press_ready(self.t)
        return t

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
        r.step(1)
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
        t = r.step(10)
        seen.append((r.t, r.edge.charger.on, t.freq_hz, t.state))
    tracking = [s for s in seen if s[1] and 0 < s[2] < 49.4]
    assert not tracking, "two trackers must not work on one string of panels"
    on = [s[0] for s in seen if s[1]]
    assert datetime(2024, 12, 10, 10, 34, 30) <= on[0] <= datetime(2024, 12, 10, 10, 37), "after five minutes of spare sun at full speed"
    battery = [e for e in r.events("load_completed") if e["load"] == "battery"]
    assert len(battery) == 1 and battery[0]["kwh"] == pytest.approx(1.0, abs=0.05)


def switches(r, minutes):
    """[(minute, on)] each time the charger was switched, and how fast the drive ran."""
    out, was, start, hz = [], r.edge.charger.on, r.t, []
    while r.t < start + timedelta(minutes=minutes):
        hz.append(r.step(1 if r.edge.switching else 10).freq_hz)
        if r.edge.charger.on != was:
            was = r.edge.charger.on
            out.append(((r.t - start).total_seconds() / 60, was))
    return out, hz


def test_the_charger_is_not_switched_with_every_cloud():
    """A cloud every ten minutes for an hour: before, the charger went on and off with each of them."""
    r = Rig([slot("10:00", "12:00", "water", "B1", 200.0)], pv=lambda t: 4.8 if t.minute % 10 < 8 else 3.1, load_kwh={"battery": 5.0})
    seen, hz = switches(r, 60)
    assert min(hz[60:]) > 45 and 1 <= len(seen) <= 5, seen
    assert all(b[0] - a[0] >= 9.9 for a, b in zip(seen, seen[1:], strict=False)), "ten minutes in each state"


def test_the_charger_lets_go_when_the_drive_gets_too_little():
    r = Rig([slot("10:00", "12:00", "water", "B1", 200.0)], pv=lambda t: 4.8 if t < datetime(2024, 12, 10, 10, 8) else 1.8, load_kwh={"battery": 5.0})
    seen, _ = switches(r, 40)
    assert [on for _, on in seen] == [True, False] and 8.8 <= seen[1][0] <= 9.6, "off a minute after the sun has gone"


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


def test_a_fault_while_the_next_motor_starts_ends_the_changeover_and_a_reset_clears_it():
    r = Rig([slot("10:00", "11:00", "mill")])
    while r.edge.output.state != "start":
        r.run(1 / 60)
    r.model.inject_fault("OCF")
    r.run(2)
    assert not r.edge.switching and r.edge.tripped == "OCF", "a fault must not leave the changeover hanging"
    assert r.model.state != "operation_enabled"
    r.edge.acknowledge(r.t)
    r.run(5)
    assert r.edge.active.kind == "mill" and r.model.state == "operation_enabled"


@pytest.mark.parametrize("kind", ["water", "mill"])
def test_stop_holds_until_somebody_lets_it_go(kind, tmp_path):
    r = Rig([slot("10:00", "11:00", kind, "B1" if kind == "water" else None, 100.0), slot("11:00", "12:00", "water", "B2", 50.0)],
            state_dir=tmp_path)
    r.run(10)
    assert r.model.state == "operation_enabled"
    r.edge.stop(r.t)
    r.run(30)
    assert r.model.state != "operation_enabled" and r.edge.active is None
    assert len(r.events("stopped")) == 1 and r.edge.status()["held"] is True
    r.edge = EdgeController("P1", r.edge.drive, SECRET, MemoryUplink(), state_dir=tmp_path, output=r.edge.output)
    r.edge.load_cached_plan()  # a power cut in between
    r.run(30)
    assert r.model.state != "operation_enabled", "not for the next farmer and not after a power cut either"
    r.edge.acknowledge(r.t)
    r.run(5)
    assert r.edge.active.booking_id == "B2" and r.edge.status()["held"] is False


def test_stop_during_a_changeover_leaves_the_next_motor_off():
    r = Rig([slot("10:00", "11:00", "mill")])
    while r.edge.output.state != "select":
        r.run(1 / 60)
    r.edge.stop(r.t)
    r.run(5)
    assert not r.edge.switching and r.model.state != "operation_enabled" and r.edge.active is None


def test_a_motor_whose_slot_ended_during_the_changeover_is_not_started():
    r = Rig([slot("10:00", "10:20", "water", "B1", 100.0), slot("10:20", "10:21", "mill"), slot("10:21", "11:00", "idle")])
    r.edge.output.stop_timeout_s = 300
    r.run(5)  # the settings are read at the start, and with this one the pump would not start
    r.model.regs[M.addr("DEC")] = 900  # a 90 s ramp: the mill's minute is over before its contactor is in
    r.run(20)
    assert not r.edge.switching and r.contactors.closed["K2"]
    assert r.model.state != "operation_enabled" and r.edge.kwh_by_booking.get(f"mill:{DAY}", 0.0) == 0.0


def test_a_contactor_still_welded_after_the_reset_is_found_again():
    r = Rig([slot("10:00", "10:30", "mill"), slot("10:30", "11:30", "water", "B1", 100.0)])
    r.contactors.stuck_closed = "K1"
    r.run(5)
    assert r.edge.tripped == "changeover"
    r.run(30)  # the water slot has begun
    r.edge.acknowledge(r.t)  # acknowledged without freeing it
    r.run(5)
    assert r.edge.tripped == "changeover" and r.model.state != "operation_enabled"
    r.contactors.stuck_closed = None
    r.contactors.set("K1", False)
    r.edge.acknowledge(r.t)
    r.run(5)
    assert r.edge.active.booking_id == "B1" and r.contactors.closed == {"K1": True, "K2": False, "K3": False}


def test_a_drive_that_is_silent_when_the_motor_should_start_is_tried_again(monkeypatch):
    r = Rig([slot("10:00", "11:00", "mill")])
    real, calls = r.edge.drive.start, []

    def start(hz):
        calls.append(hz)
        if len(calls) < 3:
            raise TimeoutError("no reply on Modbus")
        real(hz)

    monkeypatch.setattr(r.edge.drive, "start", start)
    r.run(5)
    assert r.edge.active.kind == "mill" and r.events("start_failed") and r.contactors.closed["K2"]


def test_a_stop_the_drive_did_not_hear_still_gives_the_farmer_a_receipt(monkeypatch):
    r = Rig([slot("10:00", "10:20", "water", "B1", 100.0), slot("10:20", "11:00", "idle")])
    r.run(15)
    real, calls = r.edge.drive.stop, []

    def stop():
        calls.append(1)
        if len(calls) < 3:
            raise OSError("no reply on Modbus")
        real()

    monkeypatch.setattr(r.edge.drive, "stop", stop)
    r.run(10)
    assert len(r.events("slot_completed")) == 1 and r.model.state != "operation_enabled"


def test_the_cutter_is_metered_against_its_own_motor():
    r = Rig([slot("10:00", "11:00", "chaff")])
    r.run(30)
    t = r.edge.drive.read_telemetry()
    assert t.power_kw == pytest.approx(1.5, abs=0.02) and t.power_pct == pytest.approx(100, abs=1), "OPR is a share of this motor's power"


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


def test_with_a_ca_certificate_it_talks_only_to_the_real_broker(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    def certificate(name: str) -> Path:
        key, who = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
        day = datetime(2026, 1, 1)
        cert = x509.CertificateBuilder(who, who, key.public_key(), x509.random_serial_number(), day, day.replace(year=2046)).add_extension(
            x509.SubjectAlternativeName([x509.DNSName("localhost")]), False).add_extension(
            x509.BasicConstraints(ca=True, path_length=None), True).sign(key, hashes.SHA256())
        pem = tmp_path / f"{name}.pem"
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        return pem

    def first_bytes(broker: Path, trusted: Path) -> bytes:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(broker)
        with socket.create_server(("localhost", 0)) as srv:
            srv.settimeout(10)
            up = MqttUplink("localhost", srv.getsockname()[1], user="u", password="p", ca=str(trusted))
            try:
                with ctx.wrap_socket(srv.accept()[0], server_side=True) as s:
                    return s.recv(64)
            except ssl.SSLError:
                return b""
            finally:
                up.c.disconnect()
                up.c.loop_stop()

    ours, other = certificate("ours"), certificate("other")
    assert b"MQTT" in first_bytes(ours, ours)
    assert first_bytes(other, ours) == b"", "the name and password are not given to somebody else"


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
