"""The machine stands still for a while: who hears it, and who gets the lost water back."""

import pytest
from fastapi.testclient import TestClient
from sinchai_api import main, villages


@pytest.fixture(scope="module")
def client(seeded):
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def day(client, request):
    """A visitor's own day at the pump, on the first half hour that belongs to a farmer who has paid."""
    h = {"X-Village": f"still{abs(hash(request.node.name)) % 10**6:06d}"}
    client.post("/api/demo/reset", headers=h)
    paid = {b["id"]: b for b in client.get("/api/bookings", headers=h).json() if b["paid"] and b["pump_id"] == "P1"}
    first = min((b for b in paid.values() if b["slot_start"]), key=lambda b: b["slot_start"])
    client.post("/api/demo/run_to", json={"hhmm": later(first["slot_start"], 10)}, headers=h)
    return client, h, first


def later(hhmm, minutes):
    m = int(hhmm[:2]) * 60 + int(hhmm[3:]) + minutes
    return f"{m // 60:02d}:{m % 60:02d}"


def calls(client, h, *kinds):
    return [c for c in client.get("/api/state", headers=h).json()["callbacks"] if c["change"]["kind"] in kinds]


def booking(client, h, bid):
    return next(b for b in client.get("/api/bookings", headers=h).json() if b["id"] == bid)


def test_stop_holds_and_the_farmer_gets_the_lost_water_back(day):
    client, h, first = day
    assert client.get("/api/drive", headers=h).json()["state"] == "operation_enabled"
    d = client.post("/api/drive/stop", headers=h).json()
    at = client.get("/api/state", headers=h).json()["clock"]
    assert d["held"] and d["state"] != "operation_enabled" and d["stood_since"] == at
    assert [c["name"] for c in calls(client, h, "stopped")] == [first["farmer"]], "the farmer in the field hears it, once"

    client.post("/api/demo/run_to", json={"hhmm": later(at, 45)}, headers=h)
    before = booking(client, h, first["id"])["m3_delivered"]
    d = client.get("/api/drive", headers=h).json()
    assert d["held"] and d["state"] != "operation_enabled", "the next half hour does not start it again"
    assert before < first["m3"] - 0.3

    d = client.post("/api/drive/reset", headers=h).json()
    assert not d["held"] and d["stood_since"] is None
    told = calls(client, h, "again", "tomorrow")
    assert first["farmer"] in [c["name"] for c in told], "and hears when the water comes after all"
    s = client.get("/api/state", headers=h).json()
    assert s["diffs"][-1]["reason"].startswith("stood still")
    assert any(x["booking_id"] == first["id"] and x["start"] >= at for x in s["slots"]), "there is sun left, so today"
    client.post("/api/demo/run_to", json={"hhmm": "17:55"}, headers=h)
    assert booking(client, h, first["id"])["m3_delivered"] > before + 1


def test_a_cleared_drive_fault_plans_the_day_again(day):
    client, h, first = day
    client.post("/api/drive/fault", json={"fault": "OHF"}, headers=h)
    at = client.get("/api/state", headers=h).json()["clock"]
    client.post("/api/demo/run_to", json={"hhmm": later(at, 40)}, headers=h)
    assert first["farmer"] in [c["name"] for c in calls(client, h, "stopped")]
    client.post("/api/drive/reset", headers=h)
    assert first["farmer"] in [c["name"] for c in calls(client, h, "again", "tomorrow")]
    assert client.get("/api/state", headers=h).json()["diffs"][-1]["reason"].startswith("stood still")


def test_nobody_hears_that_it_runs_before_it_has_run_for_a_minute(day):
    client, h, first = day
    st = villages.get(h["X-Village"]).state
    client.post("/api/drive/fault", json={"fault": "OHF"}, headers=h)
    client.post("/api/demo/run_to", json={"hhmm": later(client.get("/api/state", headers=h).json()["clock"], 40)}, headers=h)
    st._at_controller(st.edge.acknowledge)
    st.advance(0.5)
    assert calls(client, h, "again", "tomorrow") == [] and st.stood_since is not None
    st.model.inject_fault("OHF")  # the heat was still there: it trips again before the minute is over
    st.advance(5)
    assert calls(client, h, "again", "tomorrow") == [] and st.stood_since is not None
    client.post("/api/drive/reset", headers=h)
    assert [c["name"] for c in calls(client, h, "again", "tomorrow")].count(first["farmer"]) == 1


def test_a_stop_until_the_evening_promises_tomorrow(day):
    client, h, first = day
    client.post("/api/drive/stop", headers=h)
    client.post("/api/demo/run_to", json={"hhmm": "18:00"}, headers=h)
    assert first["farmer"] in [c["name"] for c in calls(client, h, "tomorrow")]
    assert client.post("/api/drive/reset", headers=h).status_code == 200


def test_the_order_of_stop_and_start_does_not_matter(client):
    """Pressed twice, before the day begins, with nothing running: never an error, never a second call."""
    h = {"X-Village": "stilltwice"}
    client.post("/api/demo/reset", headers=h)
    for path in ("reset", "stop", "stop", "reset", "reset", "stop", "reset"):
        assert client.post(f"/api/drive/{path}", headers=h).status_code == 200
    assert calls(client, h, "stopped", "again", "tomorrow") == []
    assert villages.get("stilltwice").state.stood_since is None


def test_stopped_and_started_in_the_same_minute(day):
    client, h, first = day
    client.post("/api/drive/stop", headers=h)
    client.post("/api/drive/reset", headers=h)
    assert [c["name"] for c in calls(client, h, "stopped", "again")] == [first["farmer"]] * 2, "nobody is left waiting for a call"


def test_the_operator_can_say_it(day):
    client, h, _ = day
    r = client.post("/api/agents/copilot", json={"text": "मशीन रोको", "session_id": "st"}, headers=h).json()
    assert r["result"]["held"], "no second question before a stop"
    assert client.get("/api/drive", headers=h).json()["held"]


def test_a_contactor_that_falls_open_is_a_standstill_too(client):
    """Nothing runs until a person has looked at it, so the farmer in the field hears it like after any other stop."""
    h = {"X-Village": "stillstuck"}
    client.post("/api/demo/reset", headers=h)
    paid = [b for b in client.get("/api/bookings", headers=h).json() if b["paid"] and b["pump_id"] == "P1" and b["slot_start"]]
    first = min(paid, key=lambda b: b["slot_start"])
    client.post("/api/demo/run_to", json={"hhmm": later(first["slot_start"], 10)}, headers=h)
    st = villages.get(h["X-Village"]).state
    st.edge.output.contactors.set("K1", False)  # it falls open under its running motor
    st.advance(2)
    assert st.edge.tripped == "changeover" and st.stood_since is not None
    assert [c["name"] for c in calls(client, h, "stopped")] == [first["farmer"]]
    st.advance(30)
    client.post("/api/drive/reset", headers=h)
    assert first["farmer"] in [c["name"] for c in calls(client, h, "again", "tomorrow")]


def test_a_drive_that_is_not_set_up_is_a_standstill_too(client):
    h = {"X-Village": "stillsetup"}
    client.post("/api/demo/reset", headers=h)
    paid = [b for b in client.get("/api/bookings", headers=h).json() if b["paid"] and b["pump_id"] == "P1" and b["slot_start"]]
    first = min(paid, key=lambda b: b["slot_start"])
    client.post("/api/demo/run_to", json={"hhmm": later(first["slot_start"], -5)}, headers=h)
    st = villages.get(h["X-Village"]).state
    st.model.set_by_hand("ULT", 0, 0)
    client.post("/api/demo/run_to", json={"hhmm": later(first["slot_start"], 10)}, headers=h)
    assert st.edge.tripped == "drive_setup" and st.stood_since is not None
    assert [c["name"] for c in calls(client, h, "stopped")] == [first["farmer"]]
