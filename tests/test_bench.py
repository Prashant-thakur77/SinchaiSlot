"""The bench mode of the app (docs/bench.md): a booking made in a visitor's village runs a pump on the real clock. The boards are played
by the simulated bench (sinchai_edge.bench_twin) with a clock that the tests move; between them is a list instead of a broker. The last test
puts the real broker in between."""

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta

import pytest

SECRET = "dev-only-secret"


@pytest.fixture()
def bench(seeded, monkeypatch):
    from fastapi.testclient import TestClient
    from sinchai_api import bench as B
    from sinchai_api import bridge, main
    from sinchai_api.settings import settings
    from sinchai_edge import bench_twin

    class World:
        t0 = datetime(2026, 12, 31, 10, 0, 20)
        t = 0.0
        inbox: list = []  # on the way to the board
        cut = False  # the network is gone

        def now(self):
            return self.t0 + timedelta(seconds=self.t)

        # both directions of the network
        def to_board(self, topic, payload, qos=0, retain=False):
            pump, kind = topic.split("/")[1:]
            if pump == "P1" and not self.cut:
                self.inbox.append((kind, json.loads(payload)))

        def deliver(self):
            while self.inbox:
                kind, msg = self.inbox.pop(0)
                {"plan": self.twin.ec.receive_plan, "cmd": self.twin.on_cmd}[kind](msg)

        def publish(self, topic, payload):
            if self.cut:
                return False
            bridge.handle(topic, json.dumps(payload).encode())
            return True

        @property
        def connected(self):
            return not self.cut

        def is_connected(self):
            return True

        def run(self, seconds, step=0.5):
            for _ in range(int(seconds / step)):
                self.t += step
                self.deliver()
                self.twin.step()

        def until(self, clock):
            h, m, s = map(int, clock.split(":"))
            self.run((self.now().replace(hour=h, minute=m, second=s) - self.now()).total_seconds())

        def turning(self):
            return self.twin.model.freq_hz > 0

        # the page
        def get(self):
            return self.client.get("/api/bench").json()

        def post(self, what, code=200, **body):
            r = self.client.post(f"/api/bench/{what}", json=body, headers={"Authorization": "Bearer dev-operator-token"})
            assert r.status_code == code, r.text
            self.deliver()
            return self.get() if code == 200 else r.json()

        def book(self, pay=True):
            """The farmer says yes on the phone, and the operator takes the money."""
            who = self.client.post("/api/village/join", json={"device": "benchphone", "language": "hi"}).json()["farmer_id"]
            sid = self.client.post("/api/channels/ivr/missed_call", json={"farmer_id": who}).json()["session_id"]
            self.client.post("/api/channels/ivr/say", json={"session_id": sid, "text": "हाँ, बुक कर दीजिए"})
            b = next(b for b in self.client.get("/api/bookings").json() if b["farmer_id"] == who)
            return b, self.pay(b) if pay else None

        def pay(self, b):
            r = self.client.post("/api/tools/record_payment", json={"args": {"booking_id": b["id"], "method": "cash"}, "confirm": True},
                                 headers={"Authorization": "Bearer dev-operator-token"}).json()
            return (r.get("result") or r)["unlock_code"]

        def booking(self, bid):
            return next(b for b in self.client.get("/api/bookings").json() if b["id"] == bid)

        def receipt(self):
            for _ in range(200):  # it is written by a thread of its own
                r = self.get()["run"]
                if r["receipt"] or (r["note"] and "writing" not in r["note"]):
                    return r["receipt"]
                time.sleep(0.1)
            raise AssertionError(f"no receipt: {self.get()}")

    w = World()
    w.inbox = []
    monkeypatch.setattr(settings(), "bench", True)
    monkeypatch.setattr(bridge, "_client", type("Client", (), {"publish": lambda s, *a, **k: w.to_board(*a, **k), "is_connected": lambda s: True,
                                                         "disconnect": lambda s: None, "loop_stop": lambda s: None})())
    monkeypatch.setattr(B, "_now", w.now)
    monkeypatch.setattr(B, "_tick", lambda: 1000 + w.t)
    monkeypatch.setattr(bench_twin, "_tick", lambda: 1000 + w.t)
    B.BENCH.clear()
    w.twin = bench_twin.Twin(w, SECRET.encode())
    w.twin.model.clock = lambda: w.t
    monkeypatch.setattr(w.twin, "now", w.now)
    with TestClient(main.app, headers={"X-Village": f"bench{time.time_ns() % 10**7:07d}"}) as w.client:
        w.run(1)
        yield w
    B.BENCH.clear()


def test_a_booking_from_the_call_runs_the_pump_for_exactly_its_minutes(bench):
    b, _ = bench.book()
    s = bench.post("send", booking_id=b["id"], wait_min=1, minutes=2)
    assert s["run"]["phase"] == "waiting" and s["run"]["start"].endswith("10:01:00") and s["run"]["end"].endswith("10:03:00")
    bench.until("10:00:59")
    assert not bench.turning(), "too early"
    bench.until("10:01:03")
    assert bench.turning() and bench.get()["run"]["phase"] == "running"
    bench.until("10:02:58")
    assert bench.turning()
    bench.until("10:03:08")
    assert not bench.turning(), "it did not stop by itself"
    r = bench.get()["run"]
    assert r["phase"] == "over" and r["done"] and 118 <= r["ran_s"] <= 122 and r["litres"] == pytest.approx(2.3, abs=0.2)
    got = bench.receipt()
    assert got["m3"] == pytest.approx(r["today_m3"], abs=0.2) and [got["start"], got["end"]] == r["slot"]
    assert bench.booking(b["id"])["m3_delivered"] == pytest.approx(got["m3"], abs=0.1)
    check = bench.client.get("/api/ledger/verify").json()
    assert check["ok"] and not check.get("n_implausible"), check


def test_the_pump_stops_on_time_also_when_the_network_goes(bench):
    b, _ = bench.book()
    bench.post("send", booking_id=b["id"], wait_min=1, minutes=1)
    bench.until("10:00:50")
    bench.cut = True  # before the pump even starts: the app hears nothing of the run
    bench.until("10:01:50")
    assert bench.turning() and not bench.get()["online"]
    bench.until("10:02:08")
    assert not bench.turning()
    bench.cut = False  # what happened comes afterwards
    bench.run(3)
    r = bench.get()["run"]
    assert r["done"] and r["litres"] == pytest.approx(1.1, abs=0.15) and bench.receipt()


def test_it_stays_locked_until_the_farmers_own_code_is_typed(bench):
    b, code = bench.book(pay=False)
    assert "not paid" in bench.post("send", 409, booking_id=b["id"])["detail"]
    bench.post("send", booking_id=b["id"], ask_code=True, minutes=2)
    bench.until("10:01:20")
    assert not bench.turning() and bench.get()["run"]["phase"] == "locked"
    bench.twin.typed("123456789")
    assert bench.get()["run"]["wrong_code"] and not bench.turning()
    bench.twin.typed(bench.pay(b))
    bench.run(4)
    assert bench.turning() and not bench.get()["run"]["wrong_code"]
    bench.until("10:03:10")
    r = bench.get()["run"]
    assert not bench.turning() and r["done"]
    got = bench.receipt()
    assert got["m3"] == pytest.approx(r["today_m3"] * r["ran_s"] / 120, abs=0.3), "a late start is not billed as the whole time"


def test_the_same_booking_begins_locked_again_in_the_next_take(bench):
    b, code = bench.book()
    for _ in range(2):
        bench.post("send", booking_id=b["id"], ask_code=True, minutes=1)
        assert bench.get()["run"]["phase"] == "locked"
        bench.twin.typed(code)
        assert bench.get()["run"]["phase"] == "waiting"
        bench.post("cancel")
        assert bench.get()["run"]["phase"] == "over"
    bench.run(120)
    assert not bench.turning()


def test_an_empty_well_stops_the_pump_and_nothing_starts_before_a_person_looked(bench):
    b, _ = bench.book()
    bench.post("send", booking_id=b["id"], minutes=2)
    bench.until("10:01:30")
    bench.twin.typed("dry")
    bench.run(2)
    s = bench.get()
    assert not bench.turning() and s["stopped"] and "empty" in s["stopped_why"] and s["run"]["phase"] == "over" and not s["run"]["done"]
    assert "Reset" in bench.post("send", 409, booking_id=b["id"])["detail"]
    bench.twin.typed("wet")
    bench.post("reset")
    bench.run(60)
    assert not bench.turning() and not bench.get()["stopped"], "after the reset the old job must not go on"


def test_stop_works_at_once_and_holds(bench):
    bench.post("send", minutes=3)  # a test run without a booking
    bench.until("10:01:20")
    assert bench.turning() and bench.get()["run"]["test"]
    bench.post("stop")
    bench.run(6)
    s = bench.get()
    assert not bench.turning() and s["stopped"] and s["run"]["why"] == "stopped by the operator" and s["run"]["receipt"] is None
    bench.post("reset")
    bench.run(30)
    assert not bench.turning() and not bench.get()["stopped"]
    assert "nothing to reset" in bench.post("reset", 409)["detail"]


def test_no_water_through_the_sensor_means_no_receipt(bench, monkeypatch):
    from sinchai_edge import bench_twin

    monkeypatch.setattr(bench_twin, "ML_MIN", 0.0)
    b, _ = bench.book()
    bench.post("send", booking_id=b["id"], minutes=1)
    bench.until("10:02:10")
    r = bench.get()["run"]
    assert r["done"] and r["receipt"] is None and "no water" in r["note"]
    assert bench.booking(b["id"])["m3_delivered"] == 0


def test_what_the_page_says_when_something_is_not_connected(bench):
    from sinchai_api import bench as B

    assert "no such booking" in bench.post("send", 409, booking_id="B999999")["detail"]
    other = next(b for b in bench.client.get("/api/bookings").json() if b["pump_id"] != "P1")
    assert "at pump" in bench.post("send", 409, booking_id=other["id"], ask_code=True)["detail"]
    bench.t += 10  # nothing heard for ten seconds
    assert not bench.get()["online"] and "ESP32 A" in bench.post("send", 409)["detail"]
    B.settings().bench = False
    assert bench.get()["on"] is False
    for what in ("send", "stop", "reset", "cancel"):
        assert "make bench" in bench.post(what, 409)["detail"]


def test_messages_that_cannot_be_true_change_nothing(bench):
    from sinchai_api import bridge

    bench.post("send", minutes=1)
    before = bench.get()["run"]
    for kind, msg in (("event", {"type": "slot_completed", "booking_id": "B1", "ts": "x"}), ("bench", {"litres": "many", "booking_id": "BENCH-TEST"}),
                      ("event", {"type": ["x"]}), ("event", {"type": "slot_started", "booking_id": None}), ("bench", [1])):
        bridge.handle(f"sinchai/P1/{kind}", json.dumps(msg).encode())
    bench.run(1)
    after = bench.get()["run"]
    assert after["litres"] == 0 and {**after, "left_s": 0, "litres": None} == {**before, "left_s": 0}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_the_broker_carries_messages_lets_no_stranger_in_and_survives_a_board_that_vanishes():
    import paho.mqtt.client as mqtt

    port, got, refused = free_port(), [], []
    p = subprocess.Popen([sys.executable, "-m", "sinchai_edge.broker", "--port", str(port)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         env={**os.environ, "MQTT_USER": "u", "MQTT_PASSWORD": "right"})

    def client(name, password):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name)
        c.username_pw_set("u", password)
        c.on_message = lambda *a: got.append((a[2].topic, a[2].payload))
        c.on_connect = lambda c, u, f, why, p: refused.append(name) if why.is_failure else c.subscribe("sinchai/P1/plan", qos=1)
        c.connect("127.0.0.1", port, keepalive=5)
        c.loop_start()
        return c

    def wait(what):
        end = time.monotonic() + 10
        while not what():
            assert time.monotonic() < end, (got, refused)
            time.sleep(0.05)
    try:
        assert b"broker on port" in p.stdout.readline()
        app = client("app", "right")
        board = client("board", "right")
        wait(lambda: board.is_connected() and app.is_connected())
        time.sleep(0.3)
        app.publish("sinchai/P1/plan", "one", qos=1)
        wait(lambda: len(got) == 2)
        board._sock.close()  # the power goes: no goodbye
        board.loop_stop()
        board = client("board", "right")  # the same name comes back at once
        wait(board.is_connected)
        time.sleep(0.5)
        app.publish("sinchai/P1/plan", "x" * 6000, qos=1)
        wait(lambda: sum(len(m) == 6000 for _, m in got) == 2)
        client("stranger", "wrong")
        wait(lambda: "stranger" in refused)
    finally:
        p.terminate()
        assert p.wait(10) == 0
