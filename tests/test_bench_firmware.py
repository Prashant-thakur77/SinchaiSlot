"""The firmware of both bench boards, run in the emulator and joined by their cable (tests/bench_boards.py), driven by the app's own bench
mode. Skipped when the firmware is not built or there is no emulator: `make bench-check` builds it and runs this."""

import json
import re
import threading
import time
from datetime import datetime, timedelta

import pytest
from bench_boards import BENCH, SECRET, Boards, available
from sinchai_devices import altivar_map as M
from sinchai_devices.commissioning import first_wrong, limits, settings

why_not = available()
emulated = pytest.mark.skipif(why_not is not None, reason=why_not or "")


def test_board_b_answers_every_register_that_the_controller_needs():
    """Compared with the yaml, so that a new check in the firmware cannot leave the bench standing still."""
    src = (BENCH / "src" / "drive.cpp").read_text()
    table = {int(a): int(v) for a, v in re.findall(r"\{(\d{4,5}), *(\d+)\}", src.split("settings[] = {")[1].split("};")[0])}

    class Drive:
        def read_setting(self, name):
            return table[M.addr(name)]  # a KeyError is a register that board B does not have

    assert first_wrong(Drive(), "pump", contactors=False) is None
    for s in settings():
        if "raw" in s and s["set"] in ("ACC", "DEC") and s["motors"] == "pump":
            assert table[M.addr(s["set"])] == limits(s)[0], "the shortest ramp that the controller accepts"
    live = {int(x) for x in re.findall(r"case (\d{4,5}):", src)}
    assert {M.addr(x) for x in ("ETA", "RFR", "OPR", "LFT", "HMIS", "LCR")} <= live
    assert f"LFT_OLF = {M.faults()['OLF'].lft_value}, LFT_ULF = {M.faults()['ULF'].lft_value}" in src


def test_no_pin_has_two_uses_and_they_are_the_ones_of_the_wiring_plan():
    a, keypad, b = ((BENCH / f).read_text() for f in ("src/controller.cpp", "controller/keypad.h", "src/drive.cpp"))
    own = [int(x) for x in re.findall(r"#define PIN_\w+ (\d+)", a)]
    keys = [int(x) for group in re.findall(r"_PIN\[\d\] = \{([\d, ]+)\}", keypad) for x in group.split(",")]
    assert keys == [13, 14, 18, 19, 23, 25, 26]
    every = [*own, *keys, 1, 3, 4, 16, 17]  # the USB port and RS-485
    assert len(every) == len(set(every)) and {21, 22} <= set(own) and not set(every) & set(range(6, 12))
    pins = dict(re.findall(r"(PIN_\w+) = (\d+)", b))
    assert pins == {"PIN_PUMP": "25", "PIN_FLOW": "27", "PIN_FLOAT": "33", "PIN_KNOB": "34", "PIN_PANEL": "35", "PIN_DE": "4", "PIN_RX": "16", "PIN_TX": "17",
                    "PIN_SDA": "21", "PIN_SCL": "22"}


@pytest.fixture()
def table(monkeypatch):
    """The app's bench mode with the emulated boards instead of a broker."""
    from sinchai_api import bench, bridge
    from sinchai_api.settings import settings as app

    monkeypatch.setattr(app(), "bench", True)
    monkeypatch.setattr(app(), "edge_secret", SECRET)
    skew = timedelta()
    with Boards() as t:
        def now():
            return datetime.now(bench.IST).replace(tzinfo=None) + skew

        def publish(topic, payload, qos=0, retain=False):
            t.send(topic.rsplit("/", 1)[1], json.loads(payload))

        monkeypatch.setattr(bridge, "_client", type("Client", (), {"publish": staticmethod(publish), "is_connected": lambda s: True})())
        monkeypatch.setattr(bench, "_now", now)
        bench.BENCH.clear()
        over = threading.Event()

        def listen():
            seen = 0
            while not over.is_set():
                lines = t.a.log[seen:]
                seen += len(lines)
                for x in lines:
                    if x.startswith("@sinchai/"):
                        topic, _, body = x[1:].partition(" ")
                        bridge.handle(topic, body.encode())
                time.sleep(0.05)

        def begin_at(second: int) -> None:
            """Put the clock of app and board forward to this second of a minute, so that no test waits for the next one."""
            nonlocal skew
            at = now()
            skew += (at.replace(second=second, microsecond=0) - at) % timedelta(minutes=1)

        t.app, t.begin_at, t.now = bench.BENCH, begin_at, now
        threading.Thread(target=listen, daemon=True).start()
        t.a.wait(lambda: t.app.status()["online"] and t.app.status()["drive"], 30, "the app to hear both boards")
        yield t
        over.set()
        bench.BENCH.clear()


def until(t, what, seconds, why):
    t.a.wait(lambda: what(t.app.status()), seconds, f"{why}: {t.app.status()}")


@emulated
def test_a_slot_starts_on_the_minute_and_the_pump_stops_by_itself(table):
    t = table
    t.begin_at(45)
    r = t.app.send(None, 1, 1, False)["run"]
    until(t, lambda s: s["run"]["phase"] == "waiting", 5, "the plan")
    assert t.pump() == 0
    until(t, lambda s: s["run"]["phase"] == "running", 25, "the start")
    begun = t.now()
    assert 0 <= (begun - datetime.fromisoformat(r["start"])).total_seconds() < 5
    time.sleep(4)
    assert t.pump() == 100
    m = t.bench()
    assert m["phase"] == "running" and m["ma"] == 300 and m["mv"] == 5000 and m["float_water"] and m["flow_fitted"]
    # The controller loses its network and the app is gone; the pump still stops on time.
    t.send("cmd", {"type": "link", "up": False})
    time.sleep(max((datetime.fromisoformat(r["end"]) - t.now()).total_seconds() - 3, 0))
    assert t.pump() == 100
    time.sleep(8)
    assert t.pump() == 0
    t.send("cmd", {"type": "link", "up": True})
    until(t, lambda s: s["run"]["phase"] == "over", 15, "what happened meanwhile")
    until(t, lambda s: (s["run"]["litres"] or 0) > 0.9, 3, "the water that the app did not see")
    s = t.app.status()["run"]
    assert s["done"] and 55 <= s["ran_s"] <= 63, s
    assert s["litres"] == pytest.approx(1.1, abs=0.15), s


@emulated
def test_the_code_on_the_keypad_then_a_dry_well_then_a_reset(table):
    from sinchai_edge.controller import unlock_code

    t = table
    t.begin_at(50)
    job = {"booking_id": "B0301001", "m3": 82.4, "farmer": "X", "slot": ["11:30", "15:00"], "day": "2024-03-02", "today_m3": 0.0}
    t.app._booking = lambda *_: job
    try:
        t.app.send("B0301001", 1, 3, True)
        until(t, lambda s: s["run"]["phase"] == "locked", 5, "the locked booking")
        t.begin_at(1)
        t.app._set_clock()
        time.sleep(3)
        assert t.pump() == 0 and t.bench()["phase"] == "locked"
        t.send("cmd", {"type": "keys", "keys": "000000001#"})
        until(t, lambda s: s["run"]["wrong_code"], 5, "the wrong code")
        t.send("cmd", {"type": "keys", "keys": unlock_code(SECRET.encode(), "P1", "B0301001", 82.4) + "#"})
        until(t, lambda s: s["run"]["phase"] == "running", 10, "the start after the code")
        time.sleep(3)
        assert t.pump() == 100
        t.console("sim float dry")
        time.sleep(2)
        assert t.pump() == 0
        until(t, lambda s: s["stopped"] and "empty" in s["stopped_why"] and s["run"]["phase"] == "over", 5, "the dry well")
        t.app.reset()
        time.sleep(2)
        assert t.pump() == 0
        t.console("sim float wet")
        time.sleep(1)
        if t.app.status()["stopped"]:
            t.app.reset()
        until(t, lambda s: not s["stopped"], 10, "the reset")
        time.sleep(3)
        assert t.pump() == 0, "nothing starts by itself after a reset"
    finally:
        del t.app._booking


@emulated
def test_the_pump_stops_when_the_controller_dies_or_somebody_presses_stop(table):
    t = table
    t.begin_at(50)
    t.app.send(None, 1, 5, False)
    until(t, lambda s: s["run"]["phase"] == "running", 20, "the start")
    time.sleep(3)
    assert t.pump() == 100
    t.app.stop()
    time.sleep(4)
    assert t.pump() == 0 and t.app.status()["stopped"]
    until(t, lambda s: s["run"]["phase"] == "over", 5, "the end")
    t.app.reset()
    until(t, lambda s: not s["stopped"], 5, "the reset")
    t.begin_at(50)
    t.app.send(None, 1, 5, False)
    until(t, lambda s: s["run"]["phase"] == "running", 20, "the second start")
    time.sleep(3)
    assert t.pump() == 100
    t.a.off()  # the power of board A goes, in the middle of a run
    time.sleep(4)
    assert t.pump() > 0, "it has 5 seconds"
    time.sleep(5)
    assert t.pump() == 0


@emulated
def test_board_b_alone_runs_the_pump_from_its_console_for_a_test(table):
    t = table
    t.a.off()
    time.sleep(0.5)
    t.console("run 60 3")
    time.sleep(2.5)
    assert t.pump() == 60
    time.sleep(4)
    assert t.pump() == 0
    t.console("set maxma 500")
    t.console("sim stuck on")
    t.console("run 100 10")
    t.b.wait(lambda: any("too much current" in x for x in t.b.log), 6, "the stuck pump")
    assert t.pump() == 0
    t.b.off()
    t.b.on()
    t.b.wait(lambda: sum("Bench drive starts" in x for x in t.b.log) == 2, 30, "the second start")
    n = len(t.b.log)
    t.console("status")
    t.b.wait(lambda: any(re.match(r"set maxma +500 ", x) for x in t.b.log[n:]), 5, "the setting that was saved")
