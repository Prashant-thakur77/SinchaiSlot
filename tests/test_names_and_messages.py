"""Two farmers with one name, or a code in a language the farmer does not read, and the water goes to the wrong field."""

import re

import pytest
from sinchai_api import db, seed, state, tools

pytestmark = pytest.mark.usefixtures("seeded")


@pytest.fixture(autouse=True)
def fresh(seeded):
    seed.restore_snapshot()
    state.reset_state()
    yield
    seed.restore_snapshot()
    state.reset_state()


def test_no_two_people_of_the_village_share_a_name():
    from sinchai_api.agents import i18n

    with db.session() as s:
        names = [f.display_name for f in s.query(db.Farmer)]
        operators = {p.operator.split(" (")[0].split()[0] for p in s.query(db.Pump)}
    assert len(set(names)) == len(names) and len(operators) == 3
    assert not operators & {n.split()[0] for n in names}, "the operator is nobody's namesake"
    assert all(not re.search("[A-Za-z]", i18n.person(n, "hi")) for n in names), "every name can be read out"


@pytest.mark.parametrize("farmer", ["H01", "H42", "P2H08"])
def test_the_code_comes_in_the_language_of_the_farmer(farmer):
    with db.session() as s:
        f = s.get(db.Farmer, farmer)
        b = s.query(db.Booking).filter_by(farmer_id=farmer).first()
    if b is None:
        o = tools.call("find_slots", {"farmer_id": farmer, "kattha": 2}, tools.ToolContext())
        b_id = tools.call("book_slot", {"farmer_id": farmer, "offer_token": o["offer_token"]}, tools.ToolContext())["booking_id"]
    else:
        b_id = b.id
    r = tools.call("record_payment", {"booking_id": b_id}, tools.ToolContext(role="system"))
    assert r["unlock_code"] in r["sms"] and r["unlock_code"] in r["sms_en"] and b_id in r["sms"]
    word = {"mai": "भेटि गेल", "bho": "मिल गइल", "hi": "मिल गए"}[f.language]
    assert word in r["sms"] and "received" in r["sms_en"], r["sms"]


def test_the_operator_sees_kattha_and_where_the_field_lies():
    from fastapi.testclient import TestClient
    from sinchai_api.main import app

    rows = TestClient(app).get("/api/bookings").json()
    assert rows and all(b["kattha"] >= 1 and 0 < b["place"]["m"] < 2000 and b["place"]["way"] for b in rows), rows
