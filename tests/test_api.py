"""Platform API tests: channels, confirmation gate, agents, ledger, guards and the demo scenario."""

import pytest
from fastapi.testclient import TestClient

OP = {"Authorization": "Bearer dev-operator-token"}  # the shared pump and its day are the operator's


@pytest.fixture(scope="module")
def client(seeded):
    from sinchai_api.main import app

    with TestClient(app) as c:
        c.post("/api/demo/reset", headers=OP)
        yield c


def test_health_and_state(client):
    assert client.get("/health").json()["ok"]
    s = client.get("/api/state").json()
    assert s["plan_version"] >= 1 and len(s["slots"]) == 24
    assert s["forecast"]["q10"][12] <= s["forecast"]["q50"][12] <= s["forecast"]["q90"][12]


def test_missed_call_booking_needs_confirmation(client):
    r = client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"}).json()
    assert r["pending"]["tool"] == "book_slot"
    assert not any(c["tool"] == "book_slot" and c["confirmed"] for c in r["tool_calls"])
    before = client.get("/api/farmers/H01").json()["bookings"]
    assert before == []
    r2 = client.post("/api/channels/ivr/say", json={"session_id": r["session_id"], "dtmf": "1"}).json()
    assert any(c["tool"] == "book_slot" and c["confirmed"] for c in r2["tool_calls"])
    after = client.get("/api/farmers/H01").json()["bookings"]
    assert len(after) == 1 and after[0]["m3"] > 0
    assert r2["closed"]


def test_decline_books_nothing(client):
    r = client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H07"}).json()
    if r["pending"] is None:
        pytest.skip("H07 has no water need today")
    r2 = client.post("/api/channels/ivr/say", json={"session_id": r["session_id"], "text": "नहीं"}).json()
    assert r2["intent"] == "no"
    assert client.get("/api/farmers/H07").json()["bookings"] == [] or all(
        b["status"] != "confirmed" or b["id"].startswith("B0224") for b in client.get("/api/farmers/H07").json()["bookings"])


def test_tool_confirm_gate_over_http(client):
    r = client.post("/api/tools/cancel_slot", json={"args": {"farmer_id": "H01"}}).json()
    assert r["needs_confirmation"] is True


def test_operator_tools_need_token(client):
    assert client.post("/api/tools/cash_book", json={"args": {}}).status_code == 401
    ok = client.post("/api/tools/cash_book", json={"args": {}}, headers={"Authorization": "Bearer dev-operator-token"})
    assert ok.status_code == 200 and "paid_rs" in ok.json()


def test_farmer_cannot_act_for_another(client):
    from sinchai_api import tools

    with pytest.raises(tools.ToolError):
        tools.call("my_bookings", {"farmer_id": "H09"}, tools.ToolContext(role="farmer", user_ref="H01"))


def test_whatsapp_and_ussd(client):
    r = client.post("/api/channels/whatsapp", json={"farmer_id": "H03", "text": "kitna lagega?"}).json()
    assert "रुपये" in r["reply"] or "Rs" in r["reply"] or "टाका" in r["reply"] or "रुपया" in r["reply"]
    d = client.post("/api/channels/ussd/dial", json={"farmer_id": "H03"}).json()
    assert "1" in d["screen"]
    p = client.post("/api/channels/ussd/press", json={"session_id": d["session_id"], "key": "3"}).json()
    assert len(p["screen"]) <= 182


def test_ledger_verify_csv_pdf_claim(client):
    v = client.get("/api/ledger/verify").json()
    assert v["ok"] and v["checked"] > 10
    assert client.get("/api/ledger/export.csv").text.startswith("receipt_id")
    assert client.get("/api/ledger/report.pdf").content[:4] == b"%PDF"
    c = client.get("/api/ledger/claim", params={"from_date": "2024-02-01", "to_date": "2024-02-29"}).json()
    assert c["totals"]["m3"] >= 0 and "merkle_root" in c["totals"]


def test_hisaab_sql_guard(client):
    from sinchai_api.agents.hisaab import run_readonly_sql

    for bad in ("DELETE FROM ledger", "SELECT * FROM farmers", "SELECT 1; DROP TABLE ledger",
                "SELECT * FROM ledger -- x", "WITH x AS (SELECT 1) UPDATE ledger SET m3=0"):
        assert run_readonly_sql(bad).get("rejected"), bad
    ok = run_readonly_sql("SELECT kind, count(*) FROM ledger GROUP BY kind")
    assert ok["row_count"] >= 1
    ask = lambda q: client.post("/api/agents/hisaab", json={"text": q}).json()["answer"]  # noqa: E731
    assert "litres of diesel not burned" in ask("How much diesel did we avoid in all?")
    assert "डीज़ल बचा" in ask("कितना डीज़ल बचा?")
    # A month without receipts is said in words: a sum over nothing is empty, not a number.
    assert ask("How much diesel did we avoid in July 2031?") == "No solar water was given in July 2031, so there are no receipts to add up."
    for q in ("Water to tenants and landholders", "Revenue by service", "Mill and battery energy", "Daily water", "How many farmers were served?"):
        assert "None" not in ask(q) and "rows." not in ask(q), q


def test_copilot_guided_fault_fix(client):
    client.post("/api/drive/fault", json={"fault": "OHF"}, headers=OP)
    assert client.get("/api/drive").json()["fault"] == "OHF"
    r = client.post("/api/agents/copilot", json={"text": "drive par OHF fault", "session_id": "cp"}).json()
    assert r["diagnosis"]["fault"] == "OHF" and r["diagnosis"]["step"] == 0
    last = None
    for k in range(1, 10):
        last = client.post("/api/agents/copilot", json={"text": "OHF fault", "session_id": "cp", "step": k}).json()
        if last["diagnosis"]["done"]:
            break
    assert last["diagnosis"]["done"]
    client.post("/api/agents/copilot", json={"text": "haan", "session_id": "cp"})
    assert client.get("/api/drive").json()["fault"] is None


def test_cloud_scenario_replans_and_calls_back(client):
    client.post("/api/demo/reset", headers=OP)
    s0 = client.get("/api/state").json()
    s = client.post("/api/demo/run_to", json={"hhmm": "14:10"}, headers=OP).json()
    assert s["cloud_applied"]
    assert s["plan_version"] > s0["plan_version"]
    assert any(d["reason"].startswith("cloud") for d in s["diffs"])
    ev = client.get("/api/events/recent", params={"kind": "nowcast"}).json()
    assert ev
    receipts = client.get("/api/events/recent", params={"kind": "receipt"}).json()
    assert receipts, "water slots before 14:00 should have produced verified receipts"
    assert client.get("/api/ledger/verify").json()["ok"]


def test_every_spoken_line_carries_its_english(client):
    from sinchai_api.agents import i18n

    assert not [key for key, table in i18n.T.items() if "en" not in table]
    client.post("/api/demo/reset", headers=OP)
    call = client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"}).json()
    said = call["transcript"][-1]
    assert said["text"] == call["reply"] and "गहूम" in said["text"]
    assert said["en"].startswith("Hello Ramesh") and "wheat" in said["en"] and "गहूम" not in said["en"]
    client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "2"})
    client.post("/api/demo/reset", headers=OP)


def _day_receipts(client):
    from sinchai_api import state

    rows = client.get("/api/ledger", params={"limit": 200, "kind": "water"}).json()["rows"]
    return [r for r in rows if r["start"][:10] == state.get_state().day and r["pump_id"] == "P1"]


def test_receipts_of_the_day_add_up(client):
    """Each receipt carries its own water, energy and time: not running totals, not guessed start times."""
    from sinchai_api import state

    client.post("/api/demo/reset", headers=OP)
    client.post("/api/demo/run_to", json={"hhmm": "17:30"}, headers=OP)
    rows = sorted(_day_receipts(client), key=lambda r: r["start"])
    st = state.get_state()
    assert rows
    for bid in {r["booking_id"] for r in rows}:
        mine = [r for r in rows if r["booking_id"] == bid]
        assert sum(r["m3"] for r in mine) == pytest.approx(st.edge.delivered_m3[bid], abs=0.02)
        assert sum(r["kwh"] for r in mine) == pytest.approx(st.edge.kwh_by_booking[bid], abs=0.01)
    for r in rows:
        assert 0.05 < r["kwh"] / r["m3"] < 0.25, f"{r['receipt_id']}: {r['kwh']} kWh for {r['m3']} m3"
    for a, b in zip(rows, rows[1:], strict=False):
        assert a["end"] <= b["start"], "one pump cannot fill two plots at once"


def test_api_restart_begins_a_clean_day(client):
    from fastapi.testclient import TestClient as TC
    from sinchai_api import state
    from sinchai_api.main import app

    client.post("/api/demo/reset", headers=OP)
    client.post("/api/demo/run_to", json={"hhmm": "12:00"}, headers=OP)
    assert _day_receipts(client)
    state._STATE = None  # what a redeploy does: memory gone, database kept
    with TC(app) as fresh:
        assert fresh.get("/api/state").json()["clock"] == "06:00"
        assert _day_receipts(fresh) == []
        assert fresh.get("/api/ledger/verify").json()["ok"]


def test_traces_recorded(client):
    t = client.get("/api/traces", params={"limit": 20}).json()
    assert t and any(x["tool_calls"] for x in t)


def test_planner_and_auditor_agents(client):
    r = client.post("/api/agents/planner", json={"text": "what if cloud 13-15 50%"}).json()
    assert "water" in r["reply"]
    a = client.post("/api/agents/auditor", json={"text": "audit"}).json()
    assert a["verify"]["ok"]


def test_canonical_numbers_and_changeover_endpoints(client):
    n = client.get("/api/numbers").json()["numbers"]
    from sinchai_schemas import constants as C

    assert n["price_solar"]["value"] == C.get("sinchaislot_tariff_rs_per_m3") < n["price_diesel"]["value"]
    assert all(v["source"] and v["text"] for v in n.values())
    co = client.get("/api/drive/changeover").json()
    assert [s["key"] for s in co["steps"]][:3] == ["stop", "zero", "open"]
    assert "battery" not in co["loads"] and "battery" in co["dc_side"]
    assert co["today"]["changeovers"] >= 0
    run = client.post("/api/drive/changeover", json={"start": "pump", "to": "mill"}, headers=OP).json()
    assert run["ok"] and run["config"] == 1 and run["contactors"] == {"K1": False, "K2": True, "K3": False}
    bad = client.post("/api/drive/changeover", json={"start": "mill", "to": "chaff", "fault": "stuck_closed"}, headers=OP).json()
    assert not bad["ok"] and "K2 stuck closed" in bad["log"][-1]["detail"]
    assert client.post("/api/drive/changeover", json={"start": "pump", "to": "battery"}, headers=OP).status_code == 400
    assert len(client.get("/api/retrofit").json()["rows"]) >= 8


@pytest.mark.parametrize("name", ["firmware", "design", "doctor", "scale", "numbers", "pilot"])
def test_result_files_are_served_and_a_missing_one_is_a_404(client, name, tmp_path, monkeypatch):
    from sinchai_api import main

    ok = client.get(f"/api/{name}")
    assert ok.status_code == 200 and ok.json()
    monkeypatch.setattr(main, "ROOT", tmp_path)
    gone = client.get(f"/api/{name}")
    assert gone.status_code == 404 and name in gone.json()["detail"]
    (tmp_path / "reports").mkdir()
    for text in ("", '{"half": ', "[1, 2]", '{"x": NaN}', "\x00"):  # for example while it is being written
        (tmp_path / "reports" / f"{name}.json").write_text(text)
        assert client.get(f"/api/{name}").status_code == 404, text


def test_the_server_image_carries_every_result_file_it_serves():
    import re

    from sinchai_api.settings import ROOT

    served = set(re.findall(r'_report\("(\w+)"\)', (ROOT / "services/api/sinchai_api/main.py").read_text()))
    copied = set(re.findall(r"reports/(\w+)\.json", (ROOT / "services/Dockerfile").read_text()))
    assert len(served) >= 7 and served <= copied, served - copied


def test_the_first_start_of_the_server_image_does_not_train_the_forecast():
    from sinchai_api.settings import ROOT
    from sinchai_planner.forecast import _lgb

    steps = (ROOT / "services/Dockerfile").read_text()
    assert "ensure_forecasts()" in steps.split("RUN uv sync")[1], "train it while the image is built"
    assert "LICENSE" in steps.split("COPY pyproject.toml")[1].splitlines()[0], "the build needs the licence file"
    assert _lgb(0.5).n_jobs == 1, "more threads make these small models slower"


# ---------------------------------------------------------------- private villages

def _in(code):
    return {"X-Village": code}


def test_two_visitors_do_not_move_each_others_clock(client):
    a, b = _in("visitora"), _in("visitorb")
    client.post("/api/demo/reset", headers=OP)
    client.post("/api/demo/run_to", json={"hhmm": "14:00"}, headers=a)
    assert client.get("/api/state", headers=a).json()["clock"] == "14:00"
    assert client.get("/api/state", headers=b).json()["clock"] == "06:00"
    assert client.get("/api/state").json()["clock"] == "06:00"
    call = client.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"}, headers=b).json()
    client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"}, headers=b)
    assert len(client.get("/api/farmers/H01", headers=b).json()["bookings"]) == 1
    assert client.get("/api/farmers/H01", headers=a).json()["bookings"] == []
    assert client.get("/api/farmers/H01").json()["bookings"] == []


def test_a_phone_joins_by_code_and_reset_stays_private(client):
    client.post("/api/demo/run_to", json={"hhmm": "09:00"}, headers=_in("visitorc"))
    assert client.get("/api/state?village=visitorc").json()["clock"] == "09:00"
    client.cookies.set("village", "visitorc")
    assert client.get("/api/village/mine").json() == {"code": "visitorc", "private": True, "clock": "09:00", "screens": 0, "phones": 0}
    client.cookies.clear()
    client.post("/api/demo/run_to", json={"hhmm": "10:00"}, headers=_in("visitord"))
    client.post("/api/demo/reset", headers=_in("visitorc"))
    assert client.get("/api/state", headers=_in("visitorc")).json()["clock"] == "06:00"
    assert client.get("/api/state", headers=_in("visitord")).json()["clock"] == "10:00"


def test_private_ledger_verifies_and_a_bad_code_falls_back(client):
    h = _in("visitore")
    base = client.get("/api/ledger/verify").json()
    client.post("/api/demo/run_to", json={"hhmm": "12:00"}, headers=h)
    v = client.get("/api/ledger/verify", headers=h).json()
    day = client.get("/api/state", headers=h).json()
    told = [e for e in client.get("/api/events/recent", params={"limit": 200}, headers=h).json() if e["kind"] != "telemetry"]
    assert v["ok"] and v["checked"] > base["checked"], (day["clock"], day["edge"], [x["action"] for x in day["slots"]], told)
    assert client.get("/api/ledger/verify").json()["checked"] == base["checked"]
    assert client.get("/api/village/mine", headers=_in("../../etc")).json()["private"] is False


def test_open_screens_survive_a_reset(client):
    import asyncio

    from sinchai_api import state, tools, villages

    client.get("/api/state", headers=_in("visitorf"))
    with villages.inside("visitorf"):
        screen = state.Subscriber(asyncio.new_event_loop())
        state.get_state().bus.subscribers.append(screen)
        client.post("/api/demo/reset", headers=_in("visitorf"))
        assert state.get_state().bus.subscribers == [screen]
        offer = tools.call("find_slots", {"farmer_id": "H01"}, tools.ToolContext())
        b = tools.call("book_slot", {"farmer_id": "H01", "offer_token": offer["offer_token"]}, tools.ToolContext())
        tools.call("record_payment", {"booking_id": b["booking_id"]}, tools.ToolContext())
        client.post("/api/demo/run_to", json={"hhmm": "17:30"}, headers=_in("visitorf"))
        recent = client.get("/api/events/recent", headers=_in("visitorf")).json()
    got = [e.kind for e in screen.drain()]
    assert {"edge", "receipt", "nowcast", "plan", "callback"} <= set(got), "a long jump must not drop what happened"
    assert got.count("telemetry") == 1 and got[-1] == "telemetry"
    assert {"receipt", "edge"} <= {e["kind"] for e in recent}, "the event's kind, not the receipt's own (water, mill)"
    assert [e["kind"] for e in recent][0] == "plan" and not any(e["kind"] == "telemetry" for e in recent)


def test_new_village_has_example_traces_and_nobody_elses(client):
    client.post("/api/agents/hisaab", json={"text": "my private question about March"})
    t = client.get("/api/traces", headers=_in("visitorg")).json()
    assert {x["agent"] for x in t} == {"saathi", "surya_planner", "hisaab"} and any(x["tool_calls"] for x in t)
    assert "private question" not in str(t)
    assert not any(b["farmer_id"] == "H03" and b["channel"] == "whatsapp" and b["id"].startswith("BK")
                   for b in client.get("/api/bookings", headers=_in("visitorg")).json())


def test_phones_join_book_pay_and_get_water(client):
    """The finale flow: visitors scan the code, each plays one farmer, books, pays and is watered."""
    h = _in("visitorh")
    a = client.post("/api/village/join", json={"device": "phoneaaa"}, headers=h).json()
    b = client.post("/api/village/join", json={"device": "phonebbb", "language": "hi"}, headers=h).json()
    assert a["farmer_id"] != b["farmer_id"] and a["language"] == "en" and b["language"] == "hi"
    again = client.post("/api/village/join", json={"device": "phoneaaa"}, headers=h).json()
    assert again["farmer_id"] == a["farmer_id"] and again["phones"] == 2
    call = client.post("/api/channels/ivr/missed_call", json={"farmer_id": a["farmer_id"]}, headers=h).json()
    assert "kattha" in call["reply"] and "m3" not in call["reply"], "in the farmer's own measure"
    client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"}, headers=h)
    mine = client.get(f"/api/farmers/{a['farmer_id']}", headers=h).json()["bookings"][0]
    pay = {"args": {"booking_id": mine["id"], "method": "upi", "farmer_id": a["farmer_id"]}, "confirm": True}
    assert len(client.post("/api/tools/record_payment", json=pay, headers=h).json()["unlock_code"]) == 9
    pay["args"]["farmer_id"] = b["farmer_id"]
    assert client.post("/api/tools/record_payment", json=pay, headers=h).status_code == 400, "not your booking"
    client.post("/api/demo/run_to", json={"hhmm": "17:30"}, headers=h)
    rows = client.get("/api/ledger", params={"kind": "water", "limit": 20}, headers=h).json()["rows"]
    got = sum(r["m3"] for r in rows if r["booking_id"] == mine["id"])
    assert got > 0.6 * mine["m3"], f"{got} of {mine['m3']} m3"
    everyone = [client.post("/api/village/join", json={"device": f"phone{k:03d}"}, headers=_in("visitori")) for k in range(60)]
    got = [r.status_code for r in everyone]
    assert got.count(200) >= 20 and got[-1] == 409, "a room full of phones, until nobody is left who needs water"
    assert len({r.json()["farmer_id"] for r in everyone if r.status_code == 200}) == got.count(200)


def test_old_villages_are_dropped_not_kept_forever(client, monkeypatch):
    from sinchai_api import villages
    from sinchai_api.settings import settings

    monkeypatch.setattr(settings(), "max_villages", 3)
    villages.close_all()
    for k in range(5):
        assert client.get("/api/state", headers=_in(f"visitor{k}{k}")).status_code == 200
    assert [v.code for v in villages.all_open()] == ["visitor22", "visitor33", "visitor44"]
    assert len(list(villages._dir.glob("visitor*.db"))) == 3
