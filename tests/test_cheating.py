"""Try to cheat: change the ledger behind its back, act for somebody else, or use the operator's tools without the token."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

OP = {"Authorization": "Bearer dev-operator-token"}


@pytest.fixture(scope="module")
def client(seeded):
    from sinchai_api.main import app

    with TestClient(app) as c:
        c.post("/api/demo/reset")
        yield c


def _in(code, **more):
    return {"X-Village": code, **more}


def _water(client, h, n=5):
    return client.get("/api/ledger", params={"kind": "water", "limit": n}, headers=h).json()["rows"]


def _file(code):
    from sinchai_api import villages

    return next(villages._dir.glob(f"{code}*.db"))


# ---------------------------------------------------------------- the visitor's own ledger

@pytest.mark.parametrize("field,value", [
    ("m3", 999.0), ("kwh", 0.5), ("amount_rs", 1.0), ("diesel_l_avoided", 77.0), ("co2_kg_avoided", 5.5), ("quantity", 1234.0),
    ("start", "2024-02-01T07:00"), ("end", "2024-02-01T23:59"), ("kind", "mill"), ("method", "charger-energy"), ("tenant", None),
    ("booking_id", "BK-0"), ("pump_id", "P9"), ("plot_id", "PL-9"), ("farmer_ref", "H99")])
def test_every_field_a_reader_sees_is_caught_and_named(client, field, value):
    h = _in("cheatfields")
    r = _water(client, h)[2]
    value = (not r["tenant"]) if field == "tenant" else value
    done = client.post("/api/ledger/tamper", json={"receipt_id": r["receipt_id"], "field": field, "value": value}, headers=h)
    assert done.status_code == 200, done.text
    assert done.json()["was"] == r[field] and done.json()["now"] == value
    v = client.get("/api/ledger/verify", headers=h).json()
    named = [p for p in v["problems"] if p["receipt_id"] == r["receipt_id"] and p["field"] == field]
    assert not v["ok"] and named, v["problems"]
    assert v["first_bad_receipt"] == r["receipt_id"] and named[0]["said"] == value
    back = client.post("/api/ledger/restore", headers=h).json()
    assert back["restored"] == 1 and back["verify"]["ok"] and _water(client, h)[2] == r


def test_the_original_value_is_shown_next_to_the_edit(client):
    h = _in("cheatvalue")
    r = _water(client, h)[0]
    client.post("/api/ledger/tamper", json={"receipt_id": r["receipt_id"], "field": "m3", "value": r["m3"] + 40}, headers=h)
    v = client.get("/api/ledger/verify", headers=h).json()
    p = next(p for p in v["problems"] if p["field"] == "m3")
    assert p["said"] == pytest.approx(r["m3"] + 40) and p["should"] == pytest.approx(r["m3"])
    assert any(x["receipt_id"] == r["receipt_id"] for x in v["implausible"]), "that much water is not possible either"
    assert client.get("/api/ledger/claim", headers=h).json()["ledger_verified"] is False
    assert client.get("/api/ledger/report.pdf", headers=h).content[:4] == b"%PDF"
    assert client.get("/api/ledger/verify").json()["ok"], "the shared ledger is another database"


def test_edits_in_the_file_itself_are_caught(client):
    """Not through the API: another program opens the village's database."""
    h = _in("cheatfile")
    client.post("/api/demo/run_to", json={"hhmm": "12:00"}, headers=h)
    noted = client.get("/api/ledger/head", headers=h).json()
    ok = client.get("/api/ledger/verify", params={"count": noted["count"], "hash": noted["hash"]}, headers=h).json()
    assert ok["ok"] and ok["your_head"]["ok"]
    rows = _water(client, h, 12)
    middle, last = rows[6]["receipt_id"], client.get("/api/ledger", params={"limit": 1}, headers=h).json()["rows"][0]["receipt_id"]

    def sql(text, *args):
        with sqlite3.connect(_file("cheatfile"), timeout=5) as c:
            c.execute(text, args)

    def problems():
        return client.get("/api/ledger/verify", headers=h).json()

    with sqlite3.connect(_file("cheatfile")) as c:
        saved = c.execute("SELECT * FROM ledger WHERE receipt_id = ?", (last,)).fetchone()
        marks = ",".join("?" * len(saved))
    sql("DELETE FROM ledger WHERE receipt_id = ?", last)  # cut off the end: a plain hash chain does not notice this
    v = problems()
    assert not v["ok"] and v["problems"][0]["receipt_id"] == last, v["problems"]
    gone = client.get("/api/ledger/verify", params={"count": noted["count"], "hash": noted["hash"]}, headers=h).json()
    assert not gone["ok"] and not gone["your_head"]["ok"]
    sql(f"INSERT INTO ledger VALUES ({marks})", *saved)
    assert problems()["ok"], "put back exactly, the ledger is whole again"
    sql("UPDATE ledger_head SET receipt_id = 'R000001'")
    assert not problems()["ok"]
    sql("DELETE FROM ledger WHERE receipt_id = ?", middle)
    assert middle in {p["receipt_id"] for p in problems()["problems"]} or not problems()["ok"]


def test_the_shared_ledger_cannot_be_edited(client):
    before = client.get("/api/ledger/verify").json()
    r = client.get("/api/ledger").json()["rows"][0]
    body = {"receipt_id": r["receipt_id"], "field": "m3", "value": 1}
    for headers in ({}, OP):
        no = client.post("/api/ledger/tamper", json=body, headers=headers)
        assert no.status_code == 403 and "own village" in no.json()["detail"]
        assert client.post("/api/ledger/restore", headers=headers).status_code == 403
    after = client.get("/api/ledger/verify").json()
    assert after["ok"] and after["head"] == before["head"]


@pytest.mark.parametrize("body,status", [
    ({"receipt_id": "R999999", "field": "m3", "value": 1}, 404),
    ({"receipt_id": "R000001", "field": "hash", "value": "0"}, 400),
    ({"receipt_id": "R000001", "field": "sig", "value": "0"}, 400),
    ({"receipt_id": "R000001", "field": "payload", "value": {}}, 400),
    ({"receipt_id": "R000001", "field": "m3 = 0; --", "value": 1}, 400),
    ({"receipt_id": "R000001", "field": "m3", "value": "lots"}, 400),
    ({"receipt_id": "R000001", "field": "m3", "value": True}, 400),
    ({"receipt_id": "R000001", "field": "m3"}, 400),
    ({"receipt_id": "R000001", "field": "start", "value": "yesterday"}, 400),
    ({"receipt_id": "R000001", "field": "tenant", "value": "yes"}, 400),
    ({"receipt_id": "R000001", "field": "farmer_ref", "value": "x" * 5000}, 400),
    ({"receipt_id": "R000001", "field": "kind", "value": "gold"}, 400),
    ({"field": "m3", "value": 1}, 422)])
def test_only_sensible_edits_are_taken(client, body, status):
    r = client.post("/api/ledger/tamper", json=body, headers=_in("cheatodd"))
    assert r.status_code == status, r.text
    assert client.get("/api/ledger/verify", headers=_in("cheatodd")).json()["ok"]


def test_a_cheat_survives_neither_reset_nor_a_new_day(client):
    h = _in("cheatreset")
    client.post("/api/demo/run_to", json={"hhmm": "12:00"}, headers=h)
    r = client.get("/api/ledger", params={"limit": 1}, headers=h).json()["rows"][0]
    client.post("/api/ledger/tamper", json={"receipt_id": r["receipt_id"], "field": "quantity", "value": 5}, headers=h)
    client.post("/api/demo/reset", headers=h)
    v = client.get("/api/ledger/verify", headers=h).json()
    assert v["ok"], v["problems"]
    assert client.post("/api/ledger/restore", headers=h).status_code == 200, "nothing left to undo is not an error"
    client.post("/api/demo/run_to", json={"hhmm": "17:30"}, headers=h)
    v = client.get("/api/ledger/verify", headers=h).json()
    assert v["ok"] and v["n_implausible"] == 0, v["implausible"]
    assert v["signed_head"]["receipt_id"] == client.get("/api/ledger", params={"limit": 1}, headers=h).json()["rows"][0]["receipt_id"]


def test_the_head_says_who_can_check_it(client):
    h = client.get("/api/ledger/head").json()
    assert h["count"] > 0 and len(h["hash"]) == 64 and len(h["sig"]) == 64
    assert "HMAC" in h["alg"] and "platform" in h["who_can_check"]
    wrong = client.get("/api/ledger/verify", params={"count": h["count"], "hash": "0" * 64}).json()
    assert not wrong["ok"] and "replaced" in wrong["your_head"]["what"]


# ---------------------------------------------------------------- acting for somebody else

def _booking_of_somebody(client, h):
    return next(b for b in client.get("/api/bookings", headers=h).json() if b["status"] in ("confirmed", "paid"))


def test_a_farmer_pays_and_cancels_only_their_own_booking(client):
    h = _in("cheatowner")
    b = _booking_of_somebody(client, h)
    other = "H01" if b["farmer_id"] != "H01" else "H02"
    for tool in ("cancel_slot", "record_payment"):
        for args in ({"booking_id": b["id"]}, {"booking_id": b["id"], "farmer_id": other}):
            r = client.post(f"/api/tools/{tool}", json={"args": args, "confirm": True}, headers=h)
            assert r.status_code == 400, f"{tool} {args}: {r.text}"
    now = next(x for x in client.get("/api/bookings", headers=h).json() if x["id"] == b["id"])
    assert (now["status"], now["paid"]) == (b["status"], b["paid"])
    mine = client.post("/api/tools/cancel_slot", json={"args": {"booking_id": b["id"], "farmer_id": b["farmer_id"]}, "confirm": True},
                       headers=h)
    assert mine.status_code == 200, mine.text


def test_the_operator_may_act_on_any_booking(client):
    h = _in("cheatoper", **OP)
    b = _booking_of_somebody(client, h)
    r = client.post("/api/tools/cancel_slot", json={"args": {"booking_id": b["id"]}, "confirm": True}, headers=h)
    assert r.status_code == 200, r.text


def test_in_the_shared_village_a_name_is_not_enough(client):
    b = _booking_of_somebody(client, {})
    body = {"args": {"booking_id": b["id"], "farmer_id": b["farmer_id"]}, "confirm": True}
    for tool in ("cancel_slot", "record_payment"):
        assert client.post(f"/api/tools/{tool}", json=body).status_code == 401
        bad = client.post(f"/api/tools/{tool}", json=body, headers={"X-Farmer-Token": f"{b['farmer_id']}.{'0' * 32}"})
        assert bad.status_code == 401
    assert next(x for x in client.get("/api/bookings").json() if x["id"] == b["id"])["status"] == b["status"]


def test_a_joined_phone_can_show_who_it_is_but_only_in_its_village(client):
    h = _in("cheattoken")
    me = client.post("/api/village/join", json={"device": "cheatphone"}, headers=h).json()
    body = {"args": {"farmer_id": "H01" if me["farmer_id"] != "H01" else "H02"}, "confirm": True}
    r = client.post("/api/tools/find_slots", json=body, headers={**h, "X-Farmer-Token": me["token"]})
    assert r.status_code == 400 and "own" in r.json()["detail"], "the token says who is asking, not the message"
    assert client.post("/api/tools/find_slots", json={"args": {}}, headers={**h, "X-Farmer-Token": me["token"]}).status_code == 200
    assert client.post("/api/tools/find_slots", json={"args": {}}, headers={"X-Farmer-Token": me["token"]}).status_code == 401


# ---------------------------------------------------------------- the operator's token

def test_a_rebuild_of_the_shared_village_needs_the_token(client, monkeypatch):
    from sinchai_api import seed

    ran = []
    monkeypatch.setattr(seed, "seed", lambda *a, **k: ran.append(1))
    assert client.post("/api/demo/reset", params={"reseed": True}).status_code == 401
    assert client.post("/api/demo/reset", params={"reseed": True}, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert not ran
    assert client.post("/api/demo/reset").status_code == 200, "the plain reset of the demo day stays open"


def test_in_production_the_printed_token_opens_nothing_shared(client, monkeypatch, caplog):
    from sinchai_api import main, settings

    s = settings.check(settings.Settings(app_env="production", api_token=settings.DEMO_TOKEN))
    assert s.api_token not in ("", settings.DEMO_TOKEN) and len(s.api_token) >= 32
    assert s.api_token not in caplog.text, "never print a secret"
    monkeypatch.setattr(main.S, "api_token", s.api_token)
    cash = {"json": {"args": {}}}
    assert client.post("/api/tools/cash_book", **cash, headers=OP).status_code == 401
    assert client.post("/api/tools/cash_book", **cash, headers={"Authorization": "Bearer "}).status_code == 401
    assert client.post("/api/tools/cash_book", **cash, headers=_in("cheatprod", **OP)).status_code == 200, "a visitor's own village"
    good = {"Authorization": f"Bearer {s.api_token}"}
    assert client.post("/api/tools/cash_book", **cash, headers=good).status_code == 200
