"""The server is killed in the middle of the day and starts again: the day goes on, nothing that was paid or pumped is lost."""

import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

OP = {"Authorization": "Bearer dev-operator-token"}


@pytest.fixture()
def server(tmp_path, monkeypatch):
    """Starts the app on its own database file. Leaving a start without closing it is what `kill -9` does."""
    from sinchai_api import db, main, state, villages
    from sinchai_api.settings import settings

    path = tmp_path / "pump.db"
    monkeypatch.setattr(settings(), "database_url", f"sqlite:///{path}")
    monkeypatch.setattr(settings(), "keep_day", True)
    db.reset_engine()
    first = state._STATE
    import sinchai_api.seed as seeding

    whole = seeding.seed
    monkeypatch.setattr(seeding, "seed", lambda verbose=False: whole(ledger_from=date(2024, 2, 10), verbose=False))
    running = []

    def start():
        db.reset_engine()  # nothing of the last process is left but the file
        state._STATE = None
        c = TestClient(main.app, raise_server_exceptions=False, headers=OP)
        c.__enter__()
        running.append(c)
        return c

    start.path = path
    yield start
    for c in running:
        c.__exit__(None, None, None)
    db.reset_engine()
    state._STATE = first
    villages.shutdown()


def day(c):
    bookings = {b["id"]: (b["farmer_id"], b["m3"], b["paid"], b["status"], b["finish_by"]) for b in c.get("/api/bookings").json()}
    return bookings, {b["id"]: b["m3_delivered"] for b in c.get("/api/bookings").json()}


def receipts():
    from sinchai_api import db

    with db.session() as s:
        return [(r.hash, r.pump_id, r.kind) for r in s.query(db.LedgerRow).order_by(db.LedgerRow.seq)]


def test_a_paid_booking_half_watered_goes_on_after_the_power_came_back(server):
    from sinchai_api import state

    c = server()
    said = c.post("/api/demo/run_to", json={"hhmm": "08:40"}).json()
    running = said["edge"]["run"]
    assert running and running["m3"] > 1, "water is running"
    c.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"})
    before, pumped = day(c)
    times = {b["id"]: (b["slot_start"], b["slot_end"]) for b in c.get("/api/bookings").json() if b["paid"]}
    told = {b["id"]: b["times"] for b in c.get("/api/bookings").json()}
    assert any(told.values())
    used = state.get_state().budget.used_m3.copy()

    c = server()
    after, still = day(c)
    snap = c.get("/api/state").json()
    assert after == before and snap["clock"] >= "08:30"
    assert all(still[k] >= pumped[k] - 0.01 for k in pumped)
    assert {b["id"]: (b["slot_start"], b["slot_end"]) for b in c.get("/api/bookings").json() if b["paid"]}[running["booking_id"]][1] == \
        times[running["booking_id"]][1], "the farmer keeps the time that was told"
    assert {b["id"]: b["times"] for b in c.get("/api/bookings").json()} == told, "and the page still knows every time that was told"
    assert sum(state.get_state().budget.used_m3.values()) == pytest.approx(sum(used.values()), abs=0.1)
    c.post("/api/demo/run_to", json={"hhmm": "17:30"})
    b = next(x for x in c.get("/api/bookings").json() if x["id"] == running["booking_id"])
    assert b["status"] == "completed" and b["m3_delivered"] == pytest.approx(b["m3"], abs=0.5)
    v = c.get("/api/ledger/verify").json()
    assert v["ok"] and v["n_implausible"] == 0, v["implausible"]


def test_receipts_and_money_survive_and_visitors_still_get_a_fresh_morning(server):
    c = server()
    c.post("/api/demo/run_to", json={"hhmm": "13:00"})
    n, old = c.get("/api/ledger/verify").json()["checked"], receipts()
    c = server()
    v, now = c.get("/api/ledger/verify").json(), receipts()
    assert v["ok"] and now[:len(old)] == old, "every receipt is the one that was written before the restart"
    # The other pumps are planned anew, so what they gave this morning is written down now.
    assert {(pump, kind) for _, pump, kind in now[len(old):]} <= {("P2", "water"), ("P3", "water")}
    new = c.get("/api/state", headers={"X-Village": "visitor1"}).json()
    assert new["clock"] == "06:00" and not any(b["m3_delivered"] for b in c.get("/api/bookings", headers={"X-Village": "visitor1"}).json())
    assert c.get("/api/ledger/verify", headers={"X-Village": "visitor1"}).json()["checked"] < n


def test_a_second_crash_while_starting_loses_nothing(server, monkeypatch):
    from sinchai_api import db, main, resume

    c = server()
    c.post("/api/demo/run_to", json={"hhmm": "12:00"})
    before, _ = day(c)
    with monkeypatch.context() as m:
        m.setattr(main, "_go_on", lambda day: None)  # the process dies before the day is put back
        server()
    after, _ = day(server())
    assert after == before
    with db.session() as s:
        assert s.get(db.Memory, ("H00", resume.ROWS)) is None


def test_a_reset_begins_the_day_again_also_after_a_restart(server):
    c = server()
    c.post("/api/demo/run_to", json={"hhmm": "12:00"})
    c.post("/api/demo/reset")
    assert server().get("/api/state").json()["clock"] == "06:00"


def test_a_stop_by_hand_still_holds_after_a_restart(server):
    c = server()
    c.post("/api/demo/run_to", json={"hhmm": "08:00"})
    c.post("/api/drive/stop")
    c = server()
    assert c.get("/api/state").json()["edge"]["held"]
    c.post("/api/demo/run_to", json={"hhmm": "09:00"})
    assert c.get("/api/state").json()["edge"]["active"] is None, "nothing starts by itself"


@pytest.mark.parametrize("why", ["damaged", "older-version"])
def test_a_database_that_cannot_be_used_is_kept_and_the_server_starts(server, why):
    server().get("/api/state")
    from sinchai_api import db

    db.reset_engine()
    if why == "damaged":
        server.path.write_bytes(b"this is not a database" * 200)
        for x in ("-wal", "-shm"):
            server.path.with_name(server.path.name + x).unlink(missing_ok=True)
    else:
        with sqlite3.connect(server.path) as raw:
            raw.execute("ALTER TABLE bookings DROP COLUMN terms")
    assert server().get("/api/state").json()["clock"] == "06:00"
    assert [p.name for p in server.path.parent.glob(f"pump.{why}-*.db")]


def test_strangers_cannot_stop_or_move_the_shared_pump(server):
    c = server()
    for path, body in (("/api/drive/stop", None), ("/api/drive/reset", None), ("/api/drive/fault", {"fault": "OHF"}), ("/api/drive/dry_run", {"on": True}),
                       ("/api/demo/run_to", {"hhmm": "09:00"}), ("/api/demo/advance", {"minutes": 5}), ("/api/demo/autoplay", {"on": True}),
                       ("/api/demo/reset", None)):
        assert c.post(path, json=body, headers={"Authorization": ""}).status_code == 401, path
        assert c.post(path, json=body, headers={"Authorization": "", "X-Village": "visitor2"}).status_code == 200, path
    assert c.get("/api/state").json()["clock"] == "06:00"


def test_the_question_to_the_other_owner_survives_a_restart(server):
    """The farmer who heard a no had the other owner asked; the power goes before the answer comes."""
    from sinchai_api import db

    c = server()
    c.post("/api/channels/ivr/missed_call", json={"farmer_id": "H31"})
    asked = c.post("/api/tools/ask_seller", json={"args": {"farmer_id": "H31", "seller_id": "S1"}, "confirm": True})
    assert asked.status_code == 200, asked.text
    one = asked.json()["issue_id"]
    c = server()
    with db.session() as s:
        rows = s.query(db.Refusal).filter(db.Refusal.farmer_id == "H31").all()
        assert [r.outcome for r in rows] == ["asked other"]
    assert next(i for i in c.get("/api/issues").json() if i["kind"] == "ask_pump")["ask"]["seller_id"] == "S1"
    assert c.post("/api/tools/seller_answer", json={"args": {"issue_id": one, "free": True}, "confirm": True}).json()["free"] is True
    c = server()
    with db.session() as s:
        assert [r.outcome for r in s.query(db.Refusal).filter(db.Refusal.farmer_id == "H31")] == ["other pump"] and s.get(db.Seller, "S1").agent_bookings == 1
    assert "H31" not in [x["farmer_id"] for x in c.get("/api/state").json()["told_no"] if x.get("outcome") == "no water yet" and x.get("farmer_id")]
