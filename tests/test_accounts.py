"""The accounts answer what was asked, for the days they name, or give no number."""

import re
from datetime import date, datetime

import pytest
from sinchai_schemas import constants as C

pytestmark = pytest.mark.usefixtures("seeded")


def _ask(q: str) -> dict:
    from sinchai_api.agents import hisaab

    return hisaab.answer(q)


def _receipts() -> list:
    from sinchai_api import db, ledger_service

    with db.session() as s:
        return ledger_service.receipts(s)


def _of(kind: str, a: str, b: str, pump: str | None = None) -> list:
    return [r for r in _receipts() if a <= r.start[:10] <= b and (kind == "all" or r.kind == kind) and pump in (None, r.pump_id)]


@pytest.mark.parametrize("q", [
    "Who took the most water last month?", "How much water did Ramesh take in February?", "Which farmer paid the most?",
    "water to H05", "water per farmer", "What is the name of the biggest buyer?", "रमेश ने फ़रवरी में कितना पानी लिया?",
    "सबसे ज़्यादा पानी किसने लिया?", "sabse zyada paani kisne liya", "How much water in the monsoon?", "water before January",
    "water between January and March", "water on 31 February 2024", "What will we earn next month?", "What did pump P9 earn?",
    "How much did we save?", "How much water did the owner use?", "What did the diesel cost?", "most water", "is the water safe?",
    "profit of the mill", "income per m3", "asdf", "", "12"])
def test_a_question_it_does_not_understand_gets_no_number(q):
    r = _ask(q)
    assert r["sql"] is None and not r.get("rows"), (q, r)
    before_the_example = re.split("Try:|जैसे:", r["answer"])[0].replace("CO2", "")
    assert not re.search(r"\d{3}", before_the_example), r["answer"]


@pytest.mark.parametrize("q, a, b, said", [
    ("How much water in January 2024?", "2024-01-01", "2024-01-31", "in January 2024"),
    ("water last month", "2024-01-01", "2024-01-31", "in January 2024 (last month, counted from 24 February 2024)"),
    ("water in December", "2023-12-01", "2023-12-31", "in December 2023"),
    ("water last week", "2024-02-12", "2024-02-18", "from 12 to 18 February 2024 (last week, counted from 24 February 2024)"),
    ("water in 2023", "2023-01-01", "2023-12-31", "in 2023 (receipts from "),
    ("water in the last 30 days", "2024-01-26", "2024-02-24", "from 26 January to "),
    ("How much water did pump P1 give in January 2024?", "2024-01-01", "2024-01-31", "at pump P1 in January 2024")])
def test_the_sum_is_over_the_days_it_names(q, a, b, said):
    r = _ask(q)
    rows = _of("water", a, b, "P1" if "P1" in q else None)
    assert r["rows"][0][2] == len(rows) and abs(r["rows"][0][0] - sum(x.m3 for x in rows)) < 0.1, r
    assert said in r["answer"], r["answer"]


def test_every_answer_names_its_days():
    for q in ("water", "diesel in all", "co2", "tenants", "revenue", "mill energy", "per day", "water by month", "farmers served",
              "how many receipts", "What does the owner keep?", "What did P1 and P2 earn?"):
        assert re.search(r"from \d+ \w+ 2023 to \d+ February 2024", _ask(q)["answer"]), _ask(q)["answer"]
    assert "से 2" in _ask("कितना डीज़ल बचा?")["answer"] and " तक " in _ask("कितना डीज़ल बचा?")["answer"]


@pytest.mark.parametrize("pump", ["P1", "P2", "P3"])
def test_what_the_owner_keeps_follows_the_cost_rule(pump):
    r = _ask(f"What does the owner of pump {pump} keep after costs in January 2024?")
    rows = _of("all", "2024-01-01", "2024-01-31", pump)
    hours = sum((datetime.fromisoformat(x.end) - datetime.fromisoformat(x.start)).seconds for x in rows if x.kind == "water") / 3600
    taken, machines = sum(x.amount_rs for x in rows), sum(x.amount_rs for x in rows if x.kind != "water")
    kept = (taken - (C.get("om_fixed_rs_per_year") + 12 * C.get("platform_fee_rs_per_month")) * 31 / 365
            - C.get("om_rs_per_hour") * hours - C.get("machine_cost_share") * machines)
    got = dict(zip(r["columns"], r["rows"][0], strict=True))
    assert len(r["rows"]) == 1 and got["pump_id"] == pump
    assert abs(got["kept_rs"] - kept) <= 1 and abs(got["taken_in_rs"] - taken) <= 1, (got, kept)
    assert f"{abs(kept):,.0f}"[:-1] in r["answer"] and "in January 2024" in r["answer"]


def test_what_a_pump_earned_is_only_its_own():
    r = _ask("What did pump P1 earn in January 2024?")
    assert sum(x[1] for x in r["rows"]) == pytest.approx(sum(x.amount_rs for x in _of("all", "2024-01-01", "2024-01-31", "P1")), abs=2)
    assert "at pump P1" in r["answer"] and "before costs" in r["answer"]
    both = _ask("What did P1 and P2 earn in January?")
    assert [x[0] for x in both["rows"]] == ["P1", "P2"]


def test_kinds_without_receipts_are_named():
    assert "no receipts from the battery packs" in _ask("Mill and battery energy")["answer"]
    assert "no receipts from the flour mill at pump P2" in _ask("What did P2 earn from the mill?")["answer"]


def test_a_hindi_question_gets_a_hindi_answer():
    for q in ("पानी कितना दिया?", "P1 की कमाई कितनी हुई?", "मालिक के पास कितना पैसा बचा?", "बटाईदारों को कितना पानी मिला?", "हर महीने कितना पानी दिया?",
              "चक्की की कमाई", "कितने किसानों को पानी मिला?", "जुलाई 2031 में कितना पानी दिया?", "कुल कितनी रसीदें हैं?"):
        r = _ask(q)
        assert r["sql"], (q, r)
        assert set(re.findall(r"[A-Za-z]+\d?", r["answer"])) <= {"Rs", "P1", "P2", "P3", "CO2"}, r["answer"]


def test_only_the_first_pump_has_machines():
    """The demo day runs the mill at P1 alone; the past must say the same, or three pumps show one receipt each for one hour."""
    from sinchai_api.seed import MACHINES_AT

    assert {r.pump_id for r in _receipts() if r.kind != "water"} == {MACHINES_AT}
    seen = [(r.start, r.end, r.kind) for r in _receipts() if r.kind != "water"]
    assert len(seen) == len(set(seen))
    assert date.fromisoformat(max(r.start for r in _receipts())[:10]) < date(2024, 2, 24)


def test_the_owners_own_field_saves_no_diesel():
    from sinchai_api import db, ledger_service, tools

    with db.session() as s:
        owners = {f.id for f in s.query(db.Farmer).filter(db.Farmer.owner)}
        rows = [r for r in ledger_service.receipts(s) if r.kind == "water"]
    own = [r for r in rows if r.farmer_ref in owners]
    assert own and not any(r.diesel_l_avoided or r.co2_kg_avoided for r in own)
    assert all(r.diesel_l_avoided > 0 for r in rows if r.farmer_ref not in owners and r.m3 >= 0.1)
    total = tools.call("ledger_summary", {}, tools.ToolContext())
    assert total["own_field_m3"] == pytest.approx(sum(r.m3 for r in own), abs=0.1)
    said = _ask("How much diesel did we avoid in all?")
    assert said["rows"][0][0] == pytest.approx(total["diesel_l_avoided"], abs=0.2) and "own fields" in said["answer"]
    claim = tools.call("claim_pack", {"from_date": "2024-01-01", "to_date": "2024-01-31"}, tools.ToolContext())
    assert claim["label"].startswith("SIMULATED") and claim["totals"]["own_field_m3"] >= 0
    assert claim["method"]["water"].startswith("Water counted by the water meter")


def test_the_owner_pays_nothing_for_the_own_field_on_the_phone_too():
    """As on the receipts and in the yearly comparison. Nothing to pay, so the code comes with the booking."""
    from fastapi.testclient import TestClient
    from sinchai_api import db, main

    h = {"X-Village": "ownfield"}
    with db.session() as s:
        fid = s.query(db.Plot).join(db.Farmer, db.Farmer.id == db.Plot.farmer_id).filter(
            db.Farmer.owner, db.Plot.pump_id == "P1", db.Plot.need_m3 > 10).first().farmer_id
    with TestClient(main.app, headers=h) as c:
        c.post("/api/demo/reset")
        call = c.post("/api/channels/ivr/missed_call", json={"farmer_id": fid}).json()
        c.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"}).raise_for_status()
        mine = [b for b in c.get("/api/bookings").json() if b["farmer_id"] == fid]
        assert len(mine) == 1 and mine[0]["paid"] and mine[0]["price_rs"] == 0
        c.post("/api/demo/run_to", json={"hhmm": "17:55"})
        rows = [r for r in c.get("/api/ledger?limit=40&kind=water").json()["rows"] if r["booking_id"] == mine[0]["id"]]
    assert rows and all(r["amount_rs"] == 0 and r["diesel_l_avoided"] == 0 for r in rows)
