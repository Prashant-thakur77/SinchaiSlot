"""The app listens to Harsh's boards (services/api/sinchai_api/bench_usb.py). His own sketches run here (tests/kit_boards.py), and each run is
followed from the farmer's call to the farmer's next call, "did my irrigation happen?"."""

import ast
import json
import os
import pty
import re
import threading
import time
import tty
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from kit_boards import ROOT, WHY_NOT, Table
from sinchai_api import bench_setup
from sinchai_api import bench_usb as U

real_boards = pytest.mark.skipif(WHY_NOT is not None, reason=WHY_NOT or "")
AUTH = {"Authorization": "Bearer dev-operator-token"}
ASK = "मेरी सिंचाई हुई या नहीं?"
SOURCE = Path(U.__file__).read_text(encoding="utf8")


def row(state="LOCKED", dry=0, mv=5200, ma=0, pwm=0, pulses=0):
    return f"B {state} {dry} 34 {mv} {ma} {pwm} {pulses}"


@pytest.fixture()
def app(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from sinchai_api import main
    from sinchai_api.settings import settings

    class App:
        t = 0.0

        def pass_(self, seconds):
            self.t += seconds

        def hear(self, line):
            U.USB.hear(line)

        def lines(self, *lines, every=0.2):
            for x in lines:
                self.t += every
                self.hear(x)

        def get(self):
            return self.client.get("/api/bench/usb").json()

        def post(self, what, code=200, **body):
            r = self.client.post(f"/api/bench/usb/{what}", json=body, headers=AUTH)
            assert r.status_code == code, r.text
            return r.json()

        def ask(self, text=ASK):
            sid = self.client.post("/api/channels/ivr/missed_call", json={"farmer_id": self.who}).json()["session_id"]
            r = self.client.post("/api/channels/ivr/say", json={"session_id": sid, "text": text}).json()
            return r["reply"], r["reply_en"] or r["reply"]

        def book(self, pay=True):
            sid = self.client.post("/api/channels/ivr/missed_call", json={"farmer_id": self.who}).json()["session_id"]
            self.client.post("/api/channels/ivr/say", json={"session_id": sid, "text": "हाँ, बुक कर दीजिए"})
            b = next(b for b in self.client.get("/api/bookings").json() if b["farmer_id"] == self.who)
            if pay:
                assert self.client.post("/api/tools/record_payment", json={"args": {"booking_id": b["id"], "method": "cash"}, "confirm": True}, headers=AUTH).status_code == 200
            return b["id"]

    a = App()
    a.folder = tmp_path / "bench"
    monkeypatch.setattr(settings(), "bench_usb", "/dev/not-opened")
    monkeypatch.setattr(U, "FOLDER", a.folder)
    monkeypatch.setattr(U, "_tick", lambda: 1000 + a.t)
    monkeypatch.setattr(U, "_utc", lambda: datetime(2026, 12, 31, 6, 0, tzinfo=UTC) + timedelta(seconds=a.t))
    monkeypatch.setattr(U.UsbBench, "start", lambda self: None)
    U.USB.clear()
    U.USB._new_session("USB_A", "/dev/not-opened")
    with TestClient(main.app, headers={"X-Village": f"usb{time.time_ns() % 10**8:08d}"}) as a.client:
        a.who = a.client.post("/api/village/join", json={"device": "usbphone01", "language": "hi"}).json()["farmer_id"]
        yield a
    U.USB.clear()


@pytest.fixture()
def table(app, tmp_path):
    def heard(line):
        app.t = app.table.ms / 1000
        app.hear(line)

    app.table = Table(str(tmp_path), heard)
    app.table.run(4)  # the pump rests for 3 seconds after the start
    yield app
    app.table.close()


# ---------------------------------------------------------------- with his sketches
@real_boards
def test_one_booking_from_the_call_through_ten_seconds_of_water_to_the_answer_on_the_phone(table):
    a, t = table, table.table
    bid = a.book()
    assert "अभी नहीं हुई" in a.ask()[0] and bid in a.ask()[0]
    assert a.get()["fresh"] and a.get()["sample"]["state"] == "LOCKED"
    assert a.post("link", booking_id=bid)["run"]["phase"] == "linked"
    t.key("1", "#")
    t.run(1)
    assert a.get()["sample"]["state"] == "PUMP_LOCKED"
    t.arm()
    assert a.get()["sample"]["state"] == "PUMP_ARMED" and a.get()["run"]["phase"] == "linked" and t.pwm == 0
    t.key("1", "#")
    t.run(4)
    s = a.get()
    assert s["run"]["phase"] == "running" and s["sample"]["pwm_pct"] == 40 and s["run"]["pulses"] > 30 and t.pwm > 0
    assert "अभी आपकी बुकिंग" in a.ask()[0]
    a.post("close", 409, water_seen=True)
    t.run(8)
    s = a.get()["run"]
    assert s["phase"] == "ended" and s["reason"] == "DONE" and s["seconds"] == pytest.approx(10, abs=0.3) and t.pwm == 0 and not s["odd"]
    assert "जाँचना बाकी" in a.ask()[0], "a timer that ended is not water in the field"
    r = a.post("close", water_seen=True, b_log=t.b_usb, note="plant wet")["run"]["receipt"]
    exact = U.read_log(t.b_usb)
    assert r["outcome"] == "ran" and r["figures_from"] == "board B" and r["duration_ms"] == exact["duration_ms"] and 10_000 <= r["duration_ms"] < 10_050
    assert r["pulse_delta"] == exact["pulses"] and abs(exact["pulses"] - s["pulses"]) <= 5 and r["litres"] is None
    assert r["booking_ref"] == bid and r["min_mV"] == exact["min_mV"] and r["peak_abs_mA"] == exact["peak_abs_mA"] > 80
    hi, en = a.ask()
    assert hi.startswith("हाँ, सिंचाई हुई") and "10 सेकंड" in hi and bid in hi and en.startswith("Yes. The pump ran for 10 seconds")
    # The evidence is on the disk, and a second press changes nothing.
    kept = [json.loads(x) for x in (a.folder / r["evidence_file"]).read_text().splitlines()]
    assert {x["state"] for x in kept} >= {"PUMP_LOCKED", "PUMP_ARMED", "PUMP_RUN", "DONE"} and kept[-1]["booking_ref"] == bid
    assert a.post("close", water_seen=False, b_log="")["run"]["receipt"] == r
    U.USB.records, U.USB.run = None, None  # as after a restart of the app
    assert a.ask()[0] == hi
    # The village's books are not touched by ten seconds on a table.
    b = next(b for b in a.client.get("/api/bookings").json() if b["id"] == bid)
    assert b["status"] == "paid" and not b["m3_delivered"]


@real_boards
def test_low_water_refuses_the_start_and_the_farmer_hears_why(table):
    a, t = table, table.table
    bid = a.book()
    a.post("link", booking_id=bid)
    t.world(dry=1)
    t.key("1", "#")
    t.run(1)
    t.arm()
    s = a.get()
    assert s["sample"]["state"] == "DRY" and s["sample"]["float_raw"] == 1 and s["run"]["reason"] == "DRY" and s["run"]["seconds"] == 0 and t.pwm == 0
    hi, en = a.ask()
    assert hi.startswith("पानी कम होने के कारण सिंचाई रुक गई") and "बनी हुई है" in hi and "water is low" in en
    assert a.ask("पंप क्यों रुक गया?")[0] == hi and hi in a.ask("मेरी बुकिंग का क्या हुआ?")[0]
    assert a.post("close", water_seen=False)["run"]["receipt"]["outcome"] == "dry"
    # Water again: the same booking gets another run, and an old DRY on the display is not taken for a new one.
    a.post("link", booking_id=bid)
    t.run(1)
    assert a.get()["run"]["phase"] == "linked"
    t.world(dry=0)
    t.start_pump()
    t.run(11)
    a.post("close", water_seen=True, b_log=t.log_of_b())
    assert a.ask()[0].startswith("हाँ, सिंचाई हुई")


@real_boards
@pytest.mark.parametrize("what, reason, says", [("dry", "DRY", "पानी कम"), ("star", "STOPPED", "बीच में रुक गया"), ("blocked", "NO_FLOW", "बीच में रुक गया"), ("stuck", "CURRENT", "बीच में रुक गया")])
def test_every_early_end_is_told_as_what_it_was(table, what, reason, says):
    a, t = table, table.table
    a.post("link", booking_id=a.book())
    t.start_pump()
    t.run(3)
    t.key("*") if what == "star" else t.world(**{what: 1})
    t.run(4)
    s = a.get()["run"]
    assert s["reason"] == reason and s["phase"] == "ended" and 3 <= s["seconds"] < 7 and t.pwm == 0
    r = a.post("close", water_seen=True, b_log=t.log_of_b())["run"]["receipt"]
    assert r["outcome"] == ("dry" if reason == "DRY" else "stopped") and r["stop_reason"] == reason
    assert says in a.ask()[0]


@real_boards
def test_what_was_not_seen_is_not_claimed(table):
    a, t = table, table.table
    a.post("link", booking_id=a.book())
    t.start_pump()
    t.run(2)
    t.cut = True  # the USB cable of board A comes out; the pump goes on
    t.run(5)
    a.t = t.ms / 1000
    s = a.get()
    assert not s["fresh"] and s["last_seen_s"] >= 4 and s["run"]["phase"] == "running" and s["run"]["reason"] is None and s["run"]["seconds"] < 3
    t.run(6)
    t.cut = False
    t.run(1)
    s = a.get()["run"]
    assert s["reason"] == "DONE" and any("missing" in x for x in s["odd"])
    r = a.post("close", water_seen=True, b_log=t.log_of_b())["run"]["receipt"]
    assert r["outcome"] == "review" and r["pulse_delta"] > 100 and "जाँचना बाकी" in a.ask()[0]


@real_boards
def test_the_cable_between_the_boards_breaks_and_the_run_ends_as_link_lost(table):
    a, t = table, table.table
    a.post("link", booking_id=a.book())
    t.start_pump()
    t.run(2)
    t.cable = False
    t.run(1)
    assert t.pwm == 0, "board B stops by itself"
    t.cable = True
    t.run(1)
    assert a.get()["run"]["reason"] == "LINK_LOST"
    assert a.post("close", water_seen=True, b_log=t.log_of_b())["run"]["receipt"]["outcome"] == "stopped"


@real_boards
def test_the_mill_is_never_a_farmers_water(app, tmp_path):
    a = app

    def heard(line):
        a.t = t.ms / 1000
        a.hear(line)

    t = Table(str(tmp_path), heard, "MillDiagnostic")
    try:
        t.run(4)
        a.post("link", booking_id=a.book())
        t.key("2", "#")
        t.run(1)
        t.arm()
        t.key("2", "#")
        t.run(1)
        assert a.get()["sample"]["state"] == "MILL_RUN" and a.get()["run"]["phase"] == "linked"
        t.run(4)
        assert a.get()["run"]["phase"] == "linked" and "अभी नहीं हुई" in a.ask()[0]
    finally:
        t.close()


@real_boards
def test_a_byte_into_board_a_is_a_pressed_key_so_the_app_must_not_send_any(table):
    """Why the listener may not write, shown on the sketch itself, and that it does not."""
    t = table.table
    for k in (b"1", b"#"):
        _, said, _ = t.a.step(10, usb=k)
        t.b.step(10, cable=said)
    t.run(0.5)
    assert table.get()["sample"]["state"] == "PUMP_LOCKED"
    calls = {n.func.attr for n in ast.walk(ast.parse(SOURCE)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", "") == "dev"}
    assert calls == {"open", "read"}


# ---------------------------------------------------------------- without them
def test_the_same_lines_are_taken_as_by_his_bridge():
    kit = ROOT / "Kit" / "bridge.py"
    if not kit.exists():
        pytest.skip("needs Harsh's kit in Kit/")
    his: dict = {}
    exec(compile(ast.Module([n for n in ast.parse(kit.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "parse"], []), "bridge", "exec"), his)
    for x in ["B MILL_RUN 0 34 5184 24 40 0", "B DONE 0 34 5184 -3 0 77", "B DRY 1 0 0 0 0 0", "", "PING", "B PUMP_RUN 0 34 5184 24 40", "B PUMP_RUN 2 34 5184 24 40 0",
              "B PUMP_RUN 0 134 5184 24 40 0", "B PUMP_RUN 0 34 5184 24 140 0", "B PUMP_RUN 0 34 5184 24 40 -1", "B 77 0 34 5184 24 40 0", "FLOW pulses=3 duration_ms=4", "B DONE 0 34 5x 0 0 0"]:
        assert U.parse(x) == his["parse"](x), x


def test_who_may_link_what_and_when(app):
    a = app
    bid = a.book(pay=False)
    assert "not paid" in a.post("link", 409, booking_id=bid)["detail"]
    assert "no such booking" in a.post("link", 409, booking_id="B9999999")["detail"]
    assert a.client.post("/api/bench/usb/link", json={"booking_id": bid}, headers={"Authorization": "Bearer wrong"}).status_code in (401, 403)
    a.client.post("/api/tools/record_payment", json={"args": {"booking_id": bid, "method": "cash"}, "confirm": True}, headers=AUTH)
    assert "No lines" in a.post("link", 409, booking_id=bid)["detail"]
    a.lines(row("PUMP_RUN", pwm=40))
    assert "running" in a.post("link", 409, booking_id=bid)["detail"]
    a.lines(row())
    a.post("link", booking_id=bid)
    a.lines(row("PUMP_RUN", pwm=40), row("DONE", pulses=3))
    assert "not closed" in a.post("link", 409, booking_id=bid)["detail"]


def test_missing_evidence_can_be_brought_later_and_wrong_evidence_is_named(app):
    a = app
    a.lines(row(pulses=5))
    a.post("link", booking_id=a.book())
    a.lines(*[row("PUMP_RUN", pwm=40, ma=90, mv=5100, pulses=5 + 6 * i) for i in range(50)], row("DONE", pulses=305))
    r = a.post("close", water_seen=True)["run"]["receipt"]
    assert r["outcome"] == "review" and r["missing"] == ["the FLOW and DIAG lines of board B"] and r["pulse_delta"] == 300
    diag = "DIAG {} valid=1 mV=5100 mA=90 min_mV=5090 max_mV=5204 peak_abs_mA=101 PWM_before=40%"
    r = a.post("close", water_seen=True, b_log="FLOW pulses=12 duration_ms=2000\n" + diag.format("STOPPED"))["run"]["receipt"]
    assert r["outcome"] == "review" and "another run" in r["to_check"][0]
    r = a.post("close", water_seen=False, b_log="FLOW pulses=301 duration_ms=10003\n" + diag.format("DONE"))["run"]["receipt"]
    assert r["outcome"] == "review" and r["missing"] == ["a person who saw the water arrive"]
    r = a.post("close", water_seen=True, b_log="FLOW pulses=301 duration_ms=10003\n" + diag.format("DONE"))["run"]["receipt"]
    assert r["outcome"] == "ran" and r["pulse_delta"] == 301 and not r["to_check"] and not r["missing"]


def test_a_board_that_starts_again_in_the_middle_is_a_case_for_a_person(app):
    a = app
    a.lines(row(pulses=900))
    a.post("link", booking_id=a.book())
    a.lines(row("PUMP_RUN", pwm=40, pulses=903), row("PUMP_RUN", pwm=40, pulses=910), row("LOCKED", pulses=0))
    s = a.get()["run"]
    assert s["phase"] == "ended" and s["pulses"] is None and len(s["odd"]) == 2
    assert a.post("close", water_seen=True)["run"]["receipt"]["outcome"] == "review"


def test_a_recording_made_on_harshs_laptop_becomes_the_run_of_the_booking(app):
    a = app
    bid = a.book()

    def rec(lines, booking=bid, source="USB_A", session="ab" * 16):
        t0 = datetime(2026, 12, 31, 5, 0, tzinfo=UTC)
        return "\n".join(json.dumps({**U.parse(x), "session": session, "seq": i, "booking_ref": booking, "source": source,
                                     "received_at": (t0 + timedelta(seconds=0.2 * i)).isoformat()}) for i, x in enumerate(lines))

    good = [row(), row("PUMP_LOCKED"), row("PUMP_ARMED"), *[row("PUMP_RUN", pwm=40, ma=90, mv=5100, pulses=6 * i) for i in range(50)], row("DONE", pulses=300)]
    assert "replay" in a.post("bring", 409, booking_id=bid, text=rec(good, source="REPLAY"))["detail"]
    assert "not for" in a.post("bring", 409, booking_id=bid, text=rec(good, booking="DEMO-27"))["detail"]
    assert "did not run" in a.post("bring", 409, booking_id=bid, text=rec(good[:3]))["detail"]
    assert "not written by" in a.post("bring", 409, booking_id=bid, text=rec(good, session="../../x"))["detail"]
    assert "no lines" in a.post("bring", 409, booking_id=bid, text="{}\nhello")["detail"]
    s = a.post("bring", booking_id=bid, text=rec(good))["run"]
    assert s["phase"] == "ended" and s["seconds"] == 10 and s["pulses"] == 300 and not s["odd"]
    assert (a.folder / f"brought-{'ab' * 16}.jsonl").exists()


def test_the_rehearsal_is_marked_and_leaves_nothing_behind(app):
    a = app
    U.USB._new_session("REPLAY", None)
    U.USB.stand_in = U.StandIn()

    def play(seconds):
        for _ in range(int(seconds * 5)):
            a.pass_(0.2)
            a.hear(U.USB.stand_in.line(1000 + a.t))

    play(1)
    bid = a.book()
    a.post("link", booking_id=bid)
    play(21)
    s = a.get()
    assert s["source"] == "REPLAY" and s["run"]["reason"] == "DONE" and s["run"]["seconds"] == pytest.approx(10, abs=0.3)
    r = a.post("close", water_seen=True, b_log=s["sample_log"])["run"]["receipt"]
    assert r["outcome"] == "ran" and r["source"] == "REPLAY" and r["evidence_file"] is None and not a.folder.exists()
    a.post("dry", dry=True)
    a.post("link", booking_id=bid)
    play(8)
    assert a.get()["run"]["reason"] == "DRY" and "पानी कम" in a.ask()[0]


def test_it_listens_on_a_port_and_sends_nothing(monkeypatch, tmp_path):
    from sinchai_api.settings import settings

    ours, theirs = pty.openpty()
    tty.setraw(ours)
    tty.setraw(theirs)
    monkeypatch.setattr(U, "FOLDER", tmp_path)
    monkeypatch.setattr(settings(), "bench_usb", os.ttyname(theirs))
    u = U.UsbBench()
    u.start()
    try:
        end = time.monotonic() + 10
        while time.monotonic() < end and u.seq < 3:
            os.write(ours, b"rubbish\r\r\nB LOCKED 0 34 5200 0 0 7\r\r\nB LOC")
            time.sleep(0.1)
            os.write(ours, b"KED 0 34 5200 0 0 8\r\r\n")
        assert u.seq >= 3 and u.status()["fresh"] and u.sample["pulses_total"] in (7, 8)
        os.set_blocking(ours, False)
        with pytest.raises(BlockingIOError):
            os.read(ours, 1)
    finally:
        u.stop()
        time.sleep(0.6)


def test_set_up_of_our_firmware_sends_nothing_to_a_board_with_his(monkeypatch, capsys):
    ours, theirs = pty.openpty()
    tty.setraw(ours)
    tty.setraw(theirs)
    over = threading.Event()

    def board():
        while not over.wait(0.1):
            os.write(ours, b"B LOCKED 0 34 5200 0 0 0\r\r\n")

    threading.Thread(target=board, daemon=True).start()
    monkeypatch.setenv("WIFI_PASSWORD", "wifi-password-1")
    monkeypatch.setattr("sys.argv", ["bench_setup", "--port", os.ttyname(theirs), "--ssid", "Hotspot", "--address", "192.168.4.2"])
    assert bench_setup.main() == 1 and "Harsh" in capsys.readouterr().out
    over.set()
    os.set_blocking(ours, False)
    with pytest.raises(BlockingIOError):
        os.read(ours, 1)


# ---------------------------------------------------------------- the farmer's words
def test_the_question_whether_the_water_came_is_heard_in_four_languages_and_no_other_is_taken_for_it():
    from sinchai_api.agents.nlu import parse
    from sinchai_api.agents.questions import asks_if_watered

    for x in [ASK, "मेरी सिंचाई हुई या नहीं", "पानी चला कि नहीं?", "मेरा खेत पटा कि नहीं", "हमर पटवन भेल कि नै?", "हमार पटवन भइल कि ना?", "did my irrigation happen?", "was my field watered?",
              "meri sinchai hui ya nahi", "क्या मेरी सिंचाई हो गई?", "is my irrigation done?", "hamar patwan bhel ki nai"]:
        assert asks_if_watered(parse(x)), x
    for x in ["पानी मिलेगा कि नहीं?", "कल पानी चलेगा या नहीं", "पानी चाहिए", "सिंचाई के लिए पंप चाहिए", "हाँ, बुक कर दीजिए", "नहीं", "पानी नहीं आया", "क्या हुआ पानी का?", "is there water in the field pump today?",
              "मेरा खेत 6 कट्ठा है", "क्या पानी चला जाएगा?", "can I water my field?", "पंप खराब हुआ है"]:
        assert not asks_if_watered(parse(x)), x


def test_who_asks_for_an_hour_that_is_taken_hears_that_it_is_taken(app):
    a = app
    held = next(b for b in a.client.get("/api/bookings").json() if b["pump_id"] == "P1" and b["slot_start"] <= "08:00" < b["slot_end"])
    hi, en = a.ask("मुझे सुबह आठ बजे सिंचाई के लिए पंप चाहिए")
    assert "8 बजे पंप किसी और के नाम बुक है" in hi and "बुक करने के लिए 1" in hi and "booked by somebody else" in en and held["farmer"].split()[0] not in hi + en
    assert "किसी और" not in a.ask("मुझे सुबह साढ़े 11 बजे पंप चाहिए")[0]
    assert "किसी और" not in a.ask("मुझे कल सुबह आठ बजे पंप चाहिए")[0], "tomorrow at eight is not taken"
    assert not [b for b in a.client.get("/api/bookings").json() if b["farmer_id"] == a.who]


def test_the_way_to_the_lines_is_the_same_in_the_notes():
    assert re.search(r"B PUMP_RUN 0 34 5100 99 40 9", SOURCE)
