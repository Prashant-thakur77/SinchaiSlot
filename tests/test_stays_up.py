"""The server keeps running: failing background steps, a locked or lost database, crowds of visitors and screens that vanish."""

import asyncio
import gc
import os
import socket
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sinchai_api import db, main, state, villages
from sinchai_api.settings import settings
from sqlalchemy import event
from sqlalchemy.exc import OperationalError


@pytest.fixture(scope="module")
def client(seeded):
    with TestClient(main.app, raise_server_exceptions=False, headers={"Authorization": "Bearer dev-operator-token"}) as c:
        c.post("/api/demo/reset")
        yield c


def _in(code):
    return {"X-Village": code}


def _until(what, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


# ---------------------------------------------------------------- background tasks

def test_one_failing_day_does_not_stop_the_others_or_the_clock(client, monkeypatch, caplog):
    a, b = _in("playgood"), _in("playbad1")
    for h in (a, b):
        client.post("/api/demo/autoplay", json={"on": True, "speed": 600}, headers=h)
    broken = villages.get("playbad1").state
    monkeypatch.setattr(broken, "advance", lambda *_: 1 / 0)
    assert _until(lambda: not broken.autoplay), "a day that fails again and again is paused, not tried for ever"
    before = client.get("/api/state", headers=a).json()["clock"]
    assert _until(lambda: client.get("/api/state", headers=a).json()["clock"] > before), "the other day goes on"
    assert "playbad1" in caplog.text and "ZeroDivisionError" in caplog.text, "and the reason is in the log"
    monkeypatch.undo()
    client.post("/api/demo/autoplay", json={"on": True, "speed": 600}, headers=b)
    clock = client.get("/api/state", headers=b).json()["clock"]
    assert _until(lambda: client.get("/api/state", headers=b).json()["clock"] > clock), "Play works again once the cause is gone"
    for h in (a, b):
        client.post("/api/demo/autoplay", json={"on": False}, headers=h)


async def test_the_clock_loop_survives_an_error_of_its_own(monkeypatch, caplog):
    seen = []

    def failing():
        seen.append(1)
        raise RuntimeError("no state")

    monkeypatch.setattr(state, "get_state", failing)
    task = asyncio.create_task(main._ticker(period_s=0.01))
    await asyncio.sleep(0.2)
    assert len(seen) > 3 and not task.done()
    assert "the clock missed a tick" in caplog.text
    task.cancel()


def test_a_reset_waits_for_a_running_jump(client):
    """A jump that is still running must not write its receipts into the new day."""
    h = _in("racing11")
    client.get("/api/state", headers=h)
    with ThreadPoolExecutor(4) as pool:
        jump = pool.submit(client.post, "/api/demo/run_to", json={"hhmm": "17:30"}, headers=h)
        time.sleep(0.05)
        resets = [pool.submit(client.post, "/api/demo/reset", headers=h) for _ in range(3)]
        assert jump.result().status_code == 200 and all(r.result().status_code == 200 for r in resets)
    s = client.get("/api/state", headers=h).json()
    rows = client.get("/api/ledger", params={"limit": 200}, headers=h).json()["rows"]
    assert s["clock"] == "06:00" and not [r for r in rows if r["start"][:10] == s["day"]]
    assert client.get("/api/ledger/verify", headers=h).json()["ok"]


def test_the_day_ends_and_does_not_run_for_ever(client):
    h = _in("longday1")
    for _ in range(4):
        r = client.post("/api/demo/advance", json={"minutes": 720}, headers=h)
    assert r.status_code == 200 and r.json()["clock"] == "23:59"


# ---------------------------------------------------------------- the database

@contextmanager
def _locked():
    """Another program is writing to the shared SQLite file."""
    con = sqlite3.connect(db.engine().url.database, isolation_level=None)
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    finally:
        con.execute("ROLLBACK")
        con.close()


ISSUE = {"args": {"farmer_id": "H05", "kind": "leak"}}


def test_the_readings_of_a_village_do_not_pile_up_over_the_days(client):
    from sinchai_api import villages
    from sinchai_api.state import KEEP_REPORTS

    who = {"X-Village": "longvisit"}
    for _ in range(2):
        assert client.post("/api/demo/run_to", json={"hhmm": "17:30"}, headers=who).status_code == 200
        assert client.post("/api/demo/next-morning", headers=who).status_code == 200
    st = villages._open["longvisit"].state
    assert 0 < len(st.edge.events) < 2 * KEEP_REPORTS and len(st.uplink.sent) < KEEP_REPORTS


def test_a_short_lock_is_waited_out(client):
    if db.engine().dialect.name != "sqlite":
        pytest.skip("SQLite only")
    with ThreadPoolExecutor(1) as pool, _locked():
        r = pool.submit(client.post, "/api/tools/report_issue", json=ISSUE)
        time.sleep(0.7)
        assert not r.done()
    assert r.result().status_code == 200


def test_a_long_lock_is_a_clean_503_and_reading_goes_on(client):
    if db.engine().dialect.name != "sqlite":
        pytest.skip("SQLite only")
    with _locked():
        r = client.post("/api/tools/report_issue", json=ISSUE)
        assert client.get("/api/bookings").status_code == 200
    assert r.status_code == 503 and r.headers["Retry-After"] and "try again" in r.json()["detail"]
    assert client.post("/api/tools/report_issue", json=ISSUE).status_code == 200


@contextmanager
def _lost_connection(times: int):
    left = [times]

    def drop(conn, cursor, statement, *_):
        if left[0] > 0:
            left[0] -= 1
            raise OperationalError(statement, {}, Exception("server closed the connection unexpectedly"))

    event.listen(db.engine(), "before_cursor_execute", drop)
    try:
        yield
    finally:
        event.remove(db.engine(), "before_cursor_execute", drop)


def test_a_dropped_connection_is_tried_again_then_answered_503(client):
    with _lost_connection(1):
        assert client.get("/api/bookings").status_code == 200, "one dropped connection is not the visitor's problem"
    with _lost_connection(10_000):
        for method, path, body in (("get", "/api/bookings", None), ("get", "/api/ledger/verify", None),
                                   ("post", "/api/tools/report_issue", ISSUE),
                                   ("post", "/api/channels/ivr/missed_call", {"farmer_id": "H05"})):
            r = client.request(method, path, json=body)
            assert r.status_code == 503 and isinstance(r.json()["detail"], str), path
    assert client.get("/api/bookings").status_code == 200


# ---------------------------------------------------------------- crowds

def _files() -> int:
    gc.collect()
    return len(os.listdir("/proc/self/fd"))


def _memory_mb() -> float:
    gc.collect()
    return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6


@pytest.mark.skipif(not Path("/proc/self/fd").exists(), reason="needs /proc")
def test_fifty_villages_opened_played_and_dropped(client, monkeypatch):
    monkeypatch.setattr(settings(), "max_villages", 8)
    villages.close_all()

    def visit(k: int) -> None:
        h = _in(f"crowd{k:03d}")
        assert client.post("/api/demo/run_to", json={"hhmm": "10:00"}, headers=h).json()["clock"] == "10:00"
        call = client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"}, headers=h).json()
        assert client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"}, headers=h).status_code == 200
        assert client.post("/api/demo/run_to", json={"hhmm": "14:00"}, headers=h).status_code == 200

    for k in range(10):  # what the libraries load once is not a leak
        visit(k)
    files, memory = _files(), _memory_mb()
    for k in range(10, 60):
        visit(k)
        assert len(villages.all_open()) <= 8
    assert _files() <= files + 5, "files of dropped villages must be closed"
    assert _memory_mb() < memory + 60, f"{memory:.0f} MB before, {_memory_mb():.0f} MB after 50 more villages"
    assert len(list(villages._dir.glob("crowd*.db"))) <= 8
    villages.close_all()
    assert not list(villages._dir.glob("crowd*")) and _files() < files
    from sinchai_api.agents import runtime

    assert not [k for k in runtime.SESSIONS if (k[0] or "").startswith("crowd")]


def test_a_crowd_arriving_at_once_is_served_or_asked_to_wait(client, monkeypatch):
    monkeypatch.setattr(settings(), "max_villages", 6)
    villages.close_all()
    with ThreadPoolExecutor(40) as pool:
        got = [r.status_code for r in pool.map(lambda k: client.get("/api/state", headers=_in(f"rush{k:04d}")), range(60))]
    assert set(got) <= {200, 503} and got.count(200) > 30, got
    assert len(villages.all_open()) <= 6 and not villages._active
    assert client.get("/api/state", headers=_in("latecomer")).status_code == 200


def test_somebody_who_opens_many_villages_loses_only_their_own(client, monkeypatch):
    monkeypatch.setattr(settings(), "max_villages", 5)
    villages.close_all()

    def visit(code: str, address: str) -> str:
        token = villages._who.set(address)
        try:
            return villages.get(code).code
        finally:
            villages._who.reset(token)

    judge = [visit(f"judge00{k}", "10.0.0.1") for k in range(3)]
    for k in range(30):
        visit(f"flood{k:03d}", "10.0.0.66")
    assert {v.code for v in villages.all_open()} >= set(judge)
    monkeypatch.setattr(villages, "IN_USE_S", 0)  # half an hour later nobody is still looking at them
    for k in range(5):
        visit(f"later{k:03d}", "10.0.0.7")
    assert not {v.code for v in villages.all_open()} & set(judge)
    villages.close_all()


def test_a_village_that_is_answering_is_not_dropped(client, monkeypatch):
    monkeypatch.setattr(settings(), "max_villages", 1)
    villages.close_all()
    client.get("/api/state", headers=_in("busyone1"))
    villages._active["busyone1"] += 1
    r = client.get("/api/state", headers=_in("nextone1"))
    assert r.status_code == 503 and "too many people" in r.json()["detail"] and r.headers["Retry-After"]
    del villages._active["busyone1"]
    assert client.get("/api/state", headers=_in("nextone1")).status_code == 200
    assert [v.code for v in villages.all_open()] == ["nextone1"]


def test_a_village_that_could_not_open_leaves_nothing_behind(client, monkeypatch):
    def full(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(villages.shutil, "copyfile", full)
    r = client.get("/api/state", headers=_in("nospace1"))
    assert r.status_code == 503 and "full" in r.json()["detail"]
    monkeypatch.undo()
    monkeypatch.setattr(state, "build_state", lambda **_: 1 / 0)
    assert client.get("/api/state", headers=_in("nospace1")).status_code == 500
    monkeypatch.undo()
    assert client.get("/api/state", headers=_in("nospace1")).status_code == 200, "the next try starts clean"


def test_visitors_do_not_see_each_others_messages(client):
    client.post("/api/channels/whatsapp", json={"farmer_id": "H03", "text": "my secret words"}, headers=_in("chatter1"))
    other = client.post("/api/channels/whatsapp", json={"farmer_id": "H03", "text": "kitna lagega?"}, headers=_in("chatter2")).json()
    assert "secret" not in str(other) and len(other["transcript"]) == 2


def test_nothing_kept_per_request_grows_for_ever(client):
    h = _in("chatty11")
    for k in range(120):
        client.post("/api/channels/whatsapp", json={"farmer_id": "H03", "text": "kitna lagega?"}, headers=h)
        if k < 40:
            client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H05"}, headers=h)
    v = villages.get("chatty11")
    v.phones.tidy()
    assert len(v.phones.wa.chats["H03"].turns) <= 100
    assert len(v.state.offers) <= villages.KEEP_OFFERS


# ---------------------------------------------------------------- live screens

@pytest.fixture(scope="module")
def live(client):
    """The same app behind a real server, because only real sockets can vanish."""
    import uvicorn

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    assert _until(lambda: server.started)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(10)


def _screen(url: str, code: str) -> socket.socket:
    host, port = url.removeprefix("http://").split(":")
    s = socket.create_connection((host, int(port)))
    s.settimeout(10)
    s.sendall(f"GET /api/events?village={code} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    return s


def test_a_screen_that_vanishes_is_cleaned_up(live, monkeypatch):
    monkeypatch.setattr(main, "KEEPALIVE_S", 0.2)
    httpx.get(f"{live}/api/state", headers=_in("screens1"))
    bus = villages.get("screens1").state.bus
    files = _files() if Path("/proc/self/fd").exists() else 0
    screens = [_screen(live, "screens1") for _ in range(30)]
    assert _until(lambda: len(bus.subscribers) == 30)
    for k, s in enumerate(screens):
        if k % 2:  # half of them just disappear: a reset instead of a goodbye
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
        s.close()
    assert _until(lambda: not bus.subscribers and not main._screens), f"{len(bus.subscribers)} screens left behind"
    if files:
        assert _until(lambda: _files() <= files + 2)


def test_a_screen_that_leaves_before_the_stream_starts_leaves_nothing(live):
    httpx.get(f"{live}/api/state", headers=_in("screens2"))
    bus = villages.get("screens2").state.bus
    for _ in range(20):
        _screen(live, "screens2").close()
    time.sleep(0.3)
    assert _until(lambda: not bus.subscribers and not main._screens)


def test_the_stream_of_a_dropped_village_ends_so_the_screen_connects_again(live):
    httpx.get(f"{live}/api/state", headers=_in("screens3"))
    s = _screen(live, "screens3")
    assert _until(lambda: len(villages.get("screens3").state.bus.subscribers) == 1)
    villages.close("screens3")
    data = b""
    while not data.endswith(b"0\r\n\r\n"):  # the end of a chunked answer
        got = s.recv(4096)
        assert got, "closed without finishing the answer"
        data += got
    s.close()
    assert b"retry: 2000" in data and b"village_closed" not in data


def test_too_many_screens_are_asked_to_wait(live, monkeypatch):
    monkeypatch.setattr(main, "MAX_SCREENS", 0)
    r = httpx.get(f"{live}/api/events?village=screens4")
    assert r.status_code == 503 and r.headers["Retry-After"]


def test_broken_http_does_not_stop_the_server(live):
    host, port = live.removeprefix("http://").split(":")
    for raw in (b"\x00\x01\x02\r\n\r\n", b"GET\r\n\r\n", b"GET / HTTP/9.9\r\n\r\n", b"POST /api/demo/advance HTTP/1.1\r\nHost: x\r\n"
                b"Content-Length: 100\r\n\r\n{", b"POST /api/demo/advance HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n",
                b"GET /" + b"a" * 200_000 + b" HTTP/1.1\r\nHost: x\r\n\r\n"):
        with socket.create_connection((host, int(port))) as s:
            s.sendall(raw)
    for method in ("PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"):
        assert httpx.request(method, f"{live}/api/state").status_code < 500
    assert httpx.get(f"{live}/health").json()["ok"]


def test_a_day_that_begins_again_under_a_running_request_gives_no_error(client):
    """Two browsers in one village: one resets, the other is in the middle of something."""
    h = {"X-Village": "tworeset"}
    call = client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"}, headers=h).json()
    old = villages.get("tworeset")
    villages._active["tworeset"] += 1  # the other browser's request
    try:
        assert client.post("/api/demo/reset", headers=h).status_code == 200
        with old.make_session() as s:  # it opens another connection to the old day
            assert s.query(db.Farmer).count() > 0
        assert old.path.exists()
    finally:
        del villages._active["tworeset"]
    r = client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"}, headers=h)
    assert r.status_code == 404 and "began again" in r.json()["detail"], "a sentence for people, not a code"
    villages._sweep(everything=True)
    assert not old.path.exists()


def test_resets_and_jumps_at_the_same_time_answer_without_a_busy_database(client):
    h, answers = {"X-Village": "mixreset"}, []
    client.get("/api/state", headers=h)

    def many(url, body):
        for _ in range(6):
            answers.append((url, client.post(url, json=body, headers=h).status_code))

    ts = [threading.Thread(target=many, args=x) for x in (("/api/demo/reset", {}), ("/api/demo/run_to", {"hhmm": "10:00"}),
                                                          ("/api/demo/reset", {}), ("/api/channels/ivr/missed_call", {"farmer_id": "H01"}))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert {code for _, code in answers} <= {200, 404}, answers
