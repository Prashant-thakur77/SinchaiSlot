"""Pump P2 as docker compose runs it: its own edge controller and drive on a fast demo day, joined to the platform by
MQTT messages. The broker here is a list in memory; everything on both sides of it is the real code."""

import json
from datetime import date, datetime

import pytest

SPEED, STEP = 60.0, 0.5  # as in docker-compose.yml: one demo minute a second, a control step every half second


class Broker:
    """Delivers every message, some of them twice, and remembers them so they can be played again."""

    def __init__(self):
        self.connected, self.log, self.twice = True, [], True

    def publish(self, topic, payload):
        from sinchai_api import bridge

        if not self.connected:
            return False
        raw = json.dumps(payload).encode()
        self.log.append((topic, raw))
        for _ in range(2 if self.twice else 1):
            bridge.handle(topic, raw)
        return True


@pytest.fixture()
def world(seeded, tmp_path, monkeypatch):
    from sinchai_api import bridge, cluster, db, seed, state
    from sinchai_devices.adapter import InProcessAltivar
    from sinchai_devices.altivar_model import AltivarModel
    from sinchai_devices.changeover import Changeover, SimContactors
    from sinchai_devices.demo_clock import DAY_S, DemoClock
    from sinchai_devices.sim_server import pv_profile
    from sinchai_edge.controller import EdgeController
    from sinchai_edge.run import DemoDay

    seed.restore_snapshot()
    state.reset_state()

    class World:
        t = 1_000 * DAY_S / SPEED  # midnight of some lap
        broker, day = Broker(), None

        def __init__(self):
            self.clock = DemoClock(SPEED, lambda: self.t)
            self.boot()

        def boot(self, contactors=False):
            """The edge computer starts (again): only its disk is as it was."""
            model = AltivarModel(pv_kw=pv_profile("demo"), clock=self.clock.seconds)
            self.edge = EdgeController("P2", InProcessAltivar(model), b"dev-only-secret", self.broker, state_dir=tmp_path)
            if contactors:  # --contactors simulated
                self.edge.output = Changeover(self.edge.drive, SimContactors(), current=None)
            self.edge.load_cached_plan()
            self.day = DemoDay(self.edge, self.clock)

        def run(self, hours):
            for _ in range(int(hours * 3600 / SPEED / STEP)):
                self.t += STEP
                self.day.step()

        def receipts(self):
            with db.session() as s:
                return [(r.receipt_id, r.booking_id, r.m3, r.kwh, r.start, r.end) for r in
                        s.query(db.LedgerRow).filter(db.LedgerRow.pump_id == "P2", db.LedgerRow.start.like("2024-03-02%"))
                        .order_by(db.LedgerRow.seq)]

        def verify(self):
            from sinchai_api import ledger_service
            with db.session() as s:
                return ledger_service.verify(s)

    w = World()

    class Client:
        def publish(self, topic, payload, qos=0, retain=False):
            if topic == "sinchai/P2/plan":
                w.edge.receive_plan(json.loads(payload))

    monkeypatch.setattr(bridge, "_client", Client())
    cluster.neighbours()  # plans P2 and sends the plan, as the API does when it starts
    assert w.edge.plan is not None
    yield w
    monkeypatch.undo()
    seed.restore_snapshot()
    state.reset_state()


def test_one_demo_day_pumps_paid_bookings_and_writes_true_receipts(world):
    from sinchai_api import db

    world.run(24)
    got = world.receipts()
    assert len(got) >= 3 and sum(r[2] for r in got) > 40, "P2 hardly pumped"
    paid = {s.booking_id for s in world.edge.plan.slots if s.paid}
    assert {r[1] for r in got} <= paid, "nobody is watered before paying"
    with db.session() as s:
        for bid in {r[1] for r in got}:
            b = s.get(db.Booking, bid)
            m3 = sum(r[2] for r in got if r[1] == bid)
            assert m3 == pytest.approx(b.m3_delivered, abs=0.02)
            assert 0 < m3 <= b.m3_requested + 0.5
            assert b.status == ("completed" if m3 >= b.m3_requested - 0.3 else "paid")
    v = world.verify()
    assert v["ok"] and v["n_implausible"] == 0, (v["problems"], v["implausible"])
    assert all("2024-03-02T06:00" <= r[4] < r[5] <= "2024-03-02T18:30" for r in got), got


def test_the_same_day_with_the_mill_and_the_cutter_on_the_drive(world):
    from sinchai_api import db

    world.boot(contactors=True)
    plan = world.edge.plan.to_json()  # P2 sells only water, so two slots of the late morning go to the machines here
    first, second = [s for s in plan["slots"] if s["start"][11:] >= "10:00"][:2]
    for s, kind in ((first, "mill"), (second, "chaff")):
        s.update(kind=kind, booking_id=None, m3=0.0)
    world.edge.receive_plan({**plan, "version": plan["version"] + 1, "load_kwh": {"mill": 2.0, "chaff": 1.0}})
    world.run(24)
    kinds = {"mill", "chaff"}
    said = [json.loads(raw) for topic, raw in world.broker.log if topic.endswith("/event")]
    assert {e["load"] for e in said if e["type"] == "load_completed"} == kinds
    assert not [e for e in said if e["type"] in ("changeover_failed", "drive_fault")]
    water = world.receipts()
    with db.session() as s:
        loads = s.query(db.LedgerRow).filter(db.LedgerRow.pump_id == "P2", db.LedgerRow.kind.in_(kinds),
                                             db.LedgerRow.start.like("2024-03-02%")).all()
        assert {r.kind for r in loads} == kinds
    assert len(water) > 3 and world.verify()["ok"] and world.verify()["n_implausible"] == 0


def test_nothing_doubles_when_messages_repeat_and_the_day_starts_again(world):
    world.run(24)
    first, v = world.receipts(), world.verify()
    from sinchai_api import bridge

    for topic, raw in world.broker.log + world.broker.log[::-1]:  # everything again, then in the wrong order
        if topic.endswith("/event"):
            bridge.handle(topic, raw)
    assert world.receipts() == first
    world.run(48)  # two more laps of the same day: the pump runs again, the receipts stay
    events = [json.loads(raw) for t, raw in world.broker.log if t.endswith("/event")]
    for bid in {r[1] for r in first}:
        full = sum(r[2] for r in first if r[1] == bid)
        days = [e for e in events if e["type"] == "slot_completed" and e["booking_id"] == bid and e["m3"] > 0.9 * full]
        assert len(days) >= 3, f"{bid} was watered on {len(days)} of 3 demo days"
        kwh = sum(r[3] for r in first if r[1] == bid)
        assert days[-1]["kwh"] == pytest.approx(kwh, rel=0.1), "each demo day is metered from zero"
    assert world.receipts() == first and world.verify()["head"] == v["head"]


def test_a_lost_connection_and_a_power_cut_lose_no_water(world):
    world.run(9)
    world.broker.connected = False
    world.run(3)
    world.boot()  # the power went and came back; what was still unsent is gone with it
    world.broker.connected = True
    world.run(12)
    with_cut = {}
    for r in world.receipts():
        with_cut[r[1]] = with_cut.get(r[1], 0) + r[2]
    from sinchai_api import db

    finished = [json.loads(raw) for t, raw in world.broker.log if t.endswith("/event")]
    for e in finished:
        if e["type"] == "slot_completed":
            assert with_cut[e["booking_id"]] == pytest.approx(max(x["m3"] for x in finished if x.get("booking_id") == e["booking_id"]
                                                                  and x["type"] == "slot_completed"), abs=0.02)
    assert with_cut and world.verify()["ok"] and world.verify()["n_implausible"] == 0
    with db.session() as s:
        assert s.query(db.Booking).filter(db.Booking.pump_id == "P2", db.Booking.m3_delivered > 0).count() == len(with_cut)


def test_odd_messages_change_nothing_and_stop_nothing(world):
    from sinchai_api import bridge, db

    before = world.verify()
    p2 = next(s.booking_id for s in world.edge.plan.slots if s.booking_id)
    with db.session() as s:
        p1 = s.query(db.Booking).filter(db.Booking.pump_id == "P1").first().id
    ok = {"type": "slot_completed", "pump_id": "P2", "booking_id": p2, "m3": 5.0, "kwh": 0.6,
          "start": "2024-03-02T10:00:00", "ts": "2024-03-02T10:30:00"}
    bad = [b"", b"{", b"null", b"[]", b"7", b'"x"', b"\xff\xfe", b"[" * 50_000, b'{"type": "slot_completed"}',
           *(json.dumps({**ok, **c}).encode() for c in (
               {"booking_id": "NOPE"}, {"booking_id": None}, {"booking_id": ["x"]}, {"booking_id": p1}, {"pump_id": "P1"},
               {"m3": -1}, {"m3": 0}, {"m3": 1e9}, {"m3": "5"}, {"m3": None}, {"m3": True}, {"m3": float("nan")}, {"m3": float("inf")},
               {"kwh": -1}, {"kwh": 1e6}, {"kwh": "x"}, {"start": "soon"}, {"start": 5}, {"ts": None},
               {"start": "2024-03-02T11:00:00"}, {"start": "2023-03-02T10:00:00"}, {"ts": "2026-01-01T10:00:00"},
               {"type": "load_completed", "load": "water", "kwh": 2}, {"type": "load_completed", "load": "gold", "kwh": 2},
               {"type": "load_completed", "load": "mill", "kwh": 1e5}, {"type": "x" * 1000}, {"type": None}, {"type": {}}))]
    for raw in bad:
        bridge.handle("sinchai/P2/event", raw)
    good = json.dumps(ok).encode()
    for topic in ("sinchai/P1/event", "sinchai/P9/event", "sinchai", "", "sinchai/P2", "sinchai/P2/event/more", "sinchai/../event"):
        bridge.handle(topic, good)
    for topic in ("sinchai/P2/telemetry", "sinchai/P9/telemetry"):
        for raw in bad:
            bridge.handle(topic, raw)
    now = world.verify()
    assert (now["checked"], now["head"]) == (before["checked"], before["head"]) and now["ok"]
    bridge.handle("sinchai/P2/event", good)
    assert world.verify()["checked"] == before["checked"] + 1, "and a good message still gets through"


def test_a_busy_database_only_delays_a_receipt(world, monkeypatch):
    from sinchai_api import bridge, ledger_service
    from sqlalchemy.exc import OperationalError

    p2 = next(s.booking_id for s in world.edge.plan.slots if s.booking_id)
    real, tries = ledger_service.record_water_receipt, []

    def flaky(*a, **k):
        tries.append(1)
        if len(tries) < 3:
            raise OperationalError("insert", {}, Exception("database is locked"))
        return real(*a, **k)

    monkeypatch.setattr(ledger_service, "record_water_receipt", flaky)
    monkeypatch.setattr(bridge, "WAIT_S", 0.01)
    n = world.verify()["checked"]
    bridge.handle("sinchai/P2/event", json.dumps({
        "type": "slot_completed", "booking_id": p2, "m3": 5.0, "kwh": 0.6, "start": "2024-03-02T10:00:00",
        "ts": "2024-03-02T10:30:00"}).encode())
    assert len(tries) == 3 and world.verify()["checked"] == n + 1


def test_telemetry_does_not_fill_the_disk(world, monkeypatch):
    from sinchai_api import bridge, db

    with db.session() as s:
        s.query(db.Telemetry).delete()
        s.add(db.Telemetry(ts=datetime(2024, 1, 1), pump_id="P2", data={}))
        s.commit()
    monkeypatch.setattr(bridge, "_stored", {})
    for _ in range(500):
        bridge.handle("sinchai/P2/telemetry", b'{"power_kw": 1.0}')
    with db.session() as s:
        rows = s.query(db.Telemetry).filter(db.Telemetry.pump_id == "P2").all()
        assert len(rows) == 1 and rows[0].ts.year > 2024, "one reading every few seconds, and old ones are dropped"
        s.query(db.Telemetry).delete()
        s.commit()


def test_a_plan_sent_after_a_restart_is_newer_than_the_one_the_edge_kept(world):
    """The API counts its plans from 1 again after a restart; the edge ignores anything that is not newer."""
    from sinchai_api import bridge

    held = world.edge.plan.version
    for v in (1, 1, 2):
        bridge.publish_plan("P2", {**world.edge.plan.to_json(), "version": v})
        assert world.edge.plan.version > held
        held = world.edge.plan.version
    assert held < 2**31, "the firmware keeps it in 32 bits"


def test_the_edge_and_the_simulated_sun_read_the_same_time():
    from sinchai_devices.demo_clock import DemoClock
    from sinchai_devices.sim_server import pv_profile

    c = DemoClock(60.0, lambda: 1_700_000_123.25)
    lap, now = c.read(date(2024, 3, 2))
    secs = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6
    assert secs == pytest.approx(c.seconds() % 86400, abs=0.01) and lap == int(c.seconds() // 86400)
    sun = pv_profile("demo")
    at = [sun(h * 3600.0) for h in range(24)]
    assert max(at) == at[11] > 3 and at[0] == at[5] == at[20] == 0.0, "brightest before noon on this day, dark at night"
    bell = pv_profile("clear", start=5_000.0)
    assert bell(5_000.0) == pytest.approx(0) and bell(5_000.0 + 6 * 3600) == pytest.approx(4.2)
