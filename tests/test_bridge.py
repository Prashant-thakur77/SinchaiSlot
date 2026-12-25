"""Pump P2 as docker compose runs it: its own edge controller and drive on a fast demo day, joined to the platform by
MQTT messages. The broker here is a list in memory; everything on both sides of it is the real code."""

import json
from datetime import date, datetime, timedelta

import pytest
from sinchai_api.state import load_proof
from sinchai_edge.signing import sign_plan

DAY = load_proof()["demo_day"]["date"]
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
            if contactors:  # --contactors simulated: run.py takes such a site as set up, with a stop that has been seen
                self.edge.output, self.edge.stop_seen = Changeover(self.edge.drive, SimContactors(), current=None), True
            self.edge.load_cached_plan()
            self.day = DemoDay(self.edge, self.clock)

        def run(self, hours):
            for _ in range(int(hours * 3600 / SPEED / STEP)):
                self.t += STEP
                self.day.step()

        def receipts(self):
            with db.session() as s:
                return [(r.receipt_id, r.booking_id, r.m3, r.kwh, r.start, r.end) for r in
                        s.query(db.LedgerRow).filter(db.LedgerRow.pump_id == "P2", db.LedgerRow.start.like(f"{DAY}%"))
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
    assert sum(r[2] for r in got) > 100, "P2 hardly pumped"
    paid = {s.booking_id for s in world.edge.plan.slots if s.paid}
    assert paid and {r[1] for r in got} == paid, "every paid field of the plan has a receipt, and nobody is watered before paying"
    with db.session() as s:
        for bid in {r[1] for r in got}:
            b = s.get(db.Booking, bid)
            m3 = sum(r[2] for r in got if r[1] == bid)
            assert m3 == pytest.approx(b.m3_delivered, abs=0.02)
            assert 0 < m3 <= b.m3_requested + 0.5
            assert b.status == ("completed" if m3 >= b.m3_requested - 0.3 else "paid")
    v = world.verify()
    assert v["ok"] and v["n_implausible"] == 0, (v["problems"], v["implausible"])
    assert all(f"{DAY}T06:00" <= r[4] < r[5] <= f"{DAY}T18:30" for r in got), got


def test_the_same_day_with_the_mill_and_the_cutter_on_the_drive(world):
    from sinchai_api import db

    world.boot(contactors=True)
    plan = world.edge.plan.to_json()  # P2 sells only water, so two slots of the late morning go to the machines here
    first, second = [s for s in plan["slots"] if s["start"][11:] >= "10:00"][:2]
    for s, kind in ((first, "mill"), (second, "chaff")):
        s.update(kind=kind, booking_id=None, m3=0.0)
    world.edge.receive_plan(sign_plan(b"dev-only-secret", {**plan, "version": plan["version"] + 1,
                                                           "load_kwh": {"mill": 2.0, "chaff": 1.0}}))
    world.run(24)
    kinds = {"mill", "chaff"}
    said = [json.loads(raw) for topic, raw in world.broker.log if topic.endswith("/event")]
    assert {e["load"] for e in said if e["type"] == "load_completed"} == kinds
    assert not [e for e in said if e["type"] in ("changeover_failed", "drive_fault")]
    water = world.receipts()
    with db.session() as s:
        loads = s.query(db.LedgerRow).filter(db.LedgerRow.pump_id == "P2", db.LedgerRow.kind.in_(kinds),
                                             db.LedgerRow.start.like(f"{DAY}%")).all()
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
    world.boot()  # the power went and came back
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


@pytest.mark.parametrize("cut", ["after the first run", "in the middle of it"])
def test_two_runs_of_one_booking_keep_their_own_times_through_a_power_cut(world, cut):
    """The totals of a booking only grow, so a receipt that is lost puts its water on the next one: 20 m3 in half an hour."""
    from sinchai_api import db

    with db.session() as s:
        big, other = sorted(s.query(db.Booking).filter(db.Booking.pump_id == "P2").all(), key=lambda b: -b.m3_requested)[:2]
        big, other, most = big.id, other.id, big.m3_requested
    run = lambda a, b, bid: {"start": f"{DAY}T{a}", "end": f"{DAY}T{b}", "kind": "water", "booking_id": bid, "m3": most, "paid": True}  # noqa: E731
    plan = {**world.edge.plan.to_json(), "version": world.edge.plan.version + 1, "budget_remaining_m3": 500.0,
            "slots": [run("08:30", "09:00", big), run("09:30", "10:00", other), run("11:00", "11:30", big)]}
    world.edge.receive_plan(sign_plan(b"dev-only-secret", plan))
    world.run(8)
    world.broker.connected = False
    world.run(1.2 if cut == "after the first run" else 0.75)
    first = world.edge.delivered_m3[big]
    world.t += 0.6 * 3600 / SPEED  # no power until that half hour is over
    world.boot()
    world.broker.connected = True
    world.run(4)
    got = [r for r in world.receipts() if r[1] == big]
    assert [(r[4][11:16], r[5][11:16]) for r in got] == [("08:30", "09:00" if cut == "after the first run" else "08:45"), ("11:00", "11:30")]
    assert got[0][2] == pytest.approx(first, abs=0.2) and got[1][2] > 2
    assert sum(r[2] for r in got) == pytest.approx(world.edge.delivered_m3[big], abs=0.02), "no water is lost or counted twice"
    assert world.verify()["ok"] and world.verify()["n_implausible"] == 0, world.verify()["implausible"]


def test_odd_messages_change_nothing_and_stop_nothing(world):
    from sinchai_api import bridge, db

    before = world.verify()
    p2 = next(s.booking_id for s in world.edge.plan.slots if s.booking_id)
    with db.session() as s:
        p1 = s.query(db.Booking).filter(db.Booking.pump_id == "P1").first().id
    ok = {"type": "slot_completed", "pump_id": "P2", "booking_id": p2, "m3": 5.0, "kwh": 0.6,
          "start": f"{DAY}T10:00:00", "ts": f"{DAY}T10:30:00"}
    bad = [b"", b"{", b"null", b"[]", b"7", b'"x"', b"\xff\xfe", b"[" * 50_000, b'{"type": "slot_completed"}',
           *(json.dumps({**ok, **c}).encode() for c in (
               {"booking_id": "NOPE"}, {"booking_id": None}, {"booking_id": ["x"]}, {"booking_id": p1}, {"pump_id": "P1"},
               {"m3": -1}, {"m3": 0}, {"m3": 1e9}, {"m3": "5"}, {"m3": None}, {"m3": True}, {"m3": float("nan")}, {"m3": float("inf")},
               {"kwh": -1}, {"kwh": 1e6}, {"kwh": "x"}, {"start": "soon"}, {"start": 5}, {"ts": None},
               {"start": f"{DAY}T11:00:00"}, {"start": "2023-02-24T10:00:00"}, {"ts": "2026-01-01T10:00:00"},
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
        "type": "slot_completed", "booking_id": p2, "m3": 5.0, "kwh": 0.6, "start": f"{DAY}T10:00:00",
        "ts": f"{DAY}T10:30:00"}).encode())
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


def test_readings_from_the_days_without_a_network_are_kept_under_their_own_time(world, monkeypatch):
    from sinchai_api import bridge, db

    def rows():
        with db.session() as s:
            return s.query(db.Telemetry).filter(db.Telemetry.pump_id == "P2").order_by(db.Telemetry.ts).all()

    with db.session() as s:
        s.query(db.Telemetry).delete()
        s.commit()
    monkeypatch.setattr(bridge, "_stored", {})
    now = datetime.now(bridge.IST).replace(tzinfo=None, microsecond=0)
    taken = [now - timedelta(minutes=k) for k in (4000, 3999, 3998, 60 * 24 * 40)] + [datetime(2024, 3, 2, 10)]
    for _ in range(2):  # the edge may send them again after a power cut
        for t in taken:
            bridge.handle("sinchai/P2/telemetry", json.dumps({"ts": t.isoformat(), "power_kw": 1.0, "stored": True}).encode())
    bridge.handle("sinchai/P2/telemetry", json.dumps({"ts": now.isoformat(), "power_kw": 2.0}).encode())
    got = rows()
    assert [r.data["power_kw"] for r in got] == [1.0, 1.0, 1.0, 2.0], "the readings of 40 days ago and of the demo day are not"
    assert got[0].ts == datetime.fromisoformat(got[0].data["ts"]) - timedelta(hours=5, minutes=30)
    with db.session() as s:
        s.query(db.Telemetry).delete()
        s.commit()


def test_the_receipt_says_what_measured_the_water(world):
    from sinchai_api import bridge, db

    ids = [b for b in dict.fromkeys(s.booking_id for s in world.edge.plan.slots) if b][:2]
    assert len(ids) == 2
    for k, (bid, method) in enumerate(zip(ids, ("meter", "drive-estimate"), strict=True)):
        bridge.handle("sinchai/P2/event", json.dumps({
            "type": "slot_completed", "booking_id": bid, "m3": 5.04, "drive_m3": 4.9, "kwh": 0.6, "method": method,
            "start": f"{DAY}T1{k}:00:00", "ts": f"{DAY}T1{k}:30:00"}).encode())
    with db.session() as s:
        got = [s.query(db.LedgerRow).filter(db.LedgerRow.booking_id == b).one().payload for b in ids]
    assert [(p["method"], p["m3"], p["m3_meter"], p["m3_drive"]) for p in got] == [
        ("flow-meter", 5.04, 5.04, 4.9), ("drive-estimate", 5.04, None, 4.9)]


def test_a_closed_valve_shows_on_the_receipts(world):
    """The drive says the pump moved twice the water the meter counted: the farmer pays the meter's figure and the check of
    the receipts names the run. An unreadable count from the drive costs nobody a receipt."""
    from sinchai_api import bridge, db, ledger_service
    from sinchai_rasid.audit import rules

    ids = [b for b in dict.fromkeys(s.booking_id for s in world.edge.plan.slots) if b][:2]
    for bid, h, m3, drive in ((ids[0], 10, 3.0, 6.1), (ids[0], 11, 5.0, 8.2), (ids[1], 12, 4.0, "?")):
        bridge.handle("sinchai/P2/event", json.dumps({
            "type": "slot_completed", "booking_id": bid, "m3": m3, "drive_m3": drive, "kwh": m3 / 8, "method": "meter",
            "start": f"{DAY}T{h}:00:00", "ts": f"{DAY}T{h}:40:00"}).encode())
    with db.session() as s:
        got = [r for r in ledger_service.receipts(s) if r.booking_id in ids]
    assert [(r.m3, r.m3_drive) for r in got] == [(3.0, 6.1), (2.0, pytest.approx(2.1)), (4.0, None)], "totals become runs"
    assert [f.receipt_id for f in rules(got) if f.rule == "R4"] == [got[0].receipt_id]


def test_a_plan_sent_after_a_restart_is_newer_than_the_one_the_edge_kept(world):
    """The API counts its plans from 1 again after a restart; the edge ignores anything that is not newer."""
    from sinchai_api import bridge

    held = world.edge.plan.version
    for v in (1, 1, 2):
        bridge.publish_plan("P2", {**world.edge.plan.to_json(), "version": v})
        assert world.edge.plan.version > held
        held = world.edge.plan.version
    assert held < 2**31, "the firmware keeps it in 32 bits"


def test_a_person_at_the_platform_can_stop_the_pump_and_let_it_go_on_once(world, monkeypatch):
    from sinchai_api import bridge, db

    sent = []

    class Client:
        def publish(self, topic, payload, qos=0, retain=False):
            assert topic == "sinchai/P2/cmd" and not retain
            sent.append(json.loads(payload))
            world.edge.command(sent[-1], world.day.now())

    monkeypatch.setattr(bridge, "_client", Client())
    monkeypatch.setattr(bridge, "STORE_EVERY_S", 0.0)
    with db.session() as s:
        s.query(db.Telemetry).delete()
        s.commit()
    with pytest.raises(bridge.Odd):
        bridge.send_command("P2", "reset_fault")
    bridge.send_command("P2", "stop")
    assert world.edge.held
    world.run(0.1)
    bridge.send_command("P2", "reset_fault")
    assert not world.edge.held and "mac" not in sent[0] and sent[1]["stop_n"] == 1
    bridge.send_command("P2", "stop")
    world.edge.command(sent[1], world.day.now())
    assert world.edge.held, "the first reset does not end the second stop"


def test_the_edge_and_the_simulated_sun_read_the_same_time():
    from sinchai_devices.demo_clock import DemoClock
    from sinchai_devices.sim_server import pv_profile

    c = DemoClock(60.0, lambda: 1_700_000_123.25)
    lap, now = c.read(date.fromisoformat(DAY))
    secs = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6
    assert secs == pytest.approx(c.seconds() % 86400, abs=0.01) and lap == int(c.seconds() // 86400)
    sun = pv_profile("demo")
    at = [sun(h * 3600.0) for h in range(24)]
    assert max(at) == at[10] > 2 and at[0] == at[5] == at[20] == 0.0, "brightest at ten, before the cloud, and dark at night"
    bell = pv_profile("clear", start=5_000.0)
    assert bell(5_000.0) == pytest.approx(0) and bell(5_000.0 + 6 * 3600) == pytest.approx(4.2)


def test_every_farmers_code_opens_the_pump_without_a_network(world, monkeypatch):
    """From the server to the box: the codes are made here, typed there, in another order than they were paid."""
    from sinchai_api import bridge, db, tools

    monkeypatch.setattr(bridge, "_client", None)  # nothing reaches the box any more
    with db.session() as s:
        for b in s.query(db.Booking).filter(db.Booking.pump_id == "P2"):
            b.paid, b.status = False, "confirmed"
        s.commit()
    for x in world.edge.plan.slots:
        x.paid = False
    todo = list(dict.fromkeys(x.booking_id for x in world.edge.plan.slots if x.booking_id))
    assert len(todo) >= 2
    codes = {b: tools.call("record_payment", {"booking_id": b}, tools.ToolContext(role="system"))["unlock_code"] for b in todo}
    assert len(set(codes.values())) == len(todo)
    for b in reversed(todo):
        assert world.edge.enter_code_any(codes[b]) == b
        assert world.edge.enter_code_any(codes[b]) is None, "good once"
    assert all(x.paid for x in world.edge.plan.slots if x.booking_id)


def test_every_pump_has_its_own_water_limit(world):
    from sinchai_api import cluster, db, state

    st = state.get_state()
    with db.session() as s:
        before = {p: st.water_left(s, p) for p in ("P1", "P2", "P3")}
    assert len(set(before.values())) == 3, "each from its own receipts"
    assert world.edge.plan.budget_remaining_m3 == pytest.approx(before["P2"], abs=0.01)
    world.run(24)
    given = sum(r[2] for r in world.receipts())
    assert given > 1
    with db.session() as s:
        assert st.water_left(s, "P2") == pytest.approx(before["P2"] - given, abs=0.1), "its receipts count"
        assert st.water_left(s, "P3") == before["P3"]
    cluster.send_plans()
    assert world.edge.plan.budget_remaining_m3 == pytest.approx(before["P2"] - given, abs=0.1)
