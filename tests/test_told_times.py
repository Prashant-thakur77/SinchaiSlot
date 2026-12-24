"""One booking, one story: the times on the phone page, in the calls and on the village page say the same thing."""

import pytest
from sinchai_api import db, state, tools
from sinchai_api.agents import i18n, runtime, saathi
from sinchai_schemas import constants as C


@pytest.fixture(scope="module")
def played(seeded):
    """The demo day until the evening, with what the pages showed each time the plan changed."""
    from fastapi.testclient import TestClient
    from sinchai_api.main import app
    from sinchai_api.seed import restore_snapshot

    client = TestClient(app)
    restore_snapshot()
    runtime.SESSIONS.clear()
    st = state.reset_state()
    offer = tools.call("find_slots", {"farmer_id": "H01"}, tools.ToolContext())
    bid = tools.call("book_slot", {"farmer_id": "H01", "offer_token": offer["offer_token"]}, tools.ToolContext())["booking_id"]
    tools.call("record_payment", {"booking_id": bid, "method": "cash"}, tools.ToolContext(role="operator"))
    seen, version = [], 0
    while st.clock.hour < 17:
        if st.plan_version != version:
            version = st.plan_version
            seen.append({"at": st.clock.strftime("%H:%M"), "pumps": client.get("/api/cluster").json()["pumps"],
                         "booking": next(b for b in client.get("/api/bookings").json() if b["id"] == bid)})
        st.advance(5)
    yield {"seen": seen, "calls": [c for c in st.callbacks if c["change"].get("subject") == bid], "times": st.times[bid]}
    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()


def test_no_pump_ever_gives_more_than_was_asked_for(played):
    """After the cloud /cluster said 113 of 110 m3: past hours counted with what they were planned to give."""
    assert len(played["seen"]) >= 3
    for x in played["seen"]:
        for p in x["pumps"]:
            assert 0 < p["water_m3_p50"] <= p["requested_m3"], (x["at"], p["pump_id"], p["water_m3_p50"], p["requested_m3"])
    first, last = (next(p for p in x["pumps"] if p["live"]) for x in (played["seen"][0], played["seen"][-1]))
    assert last["water_m3_p50"] == pytest.approx(first["requested_m3"], abs=1.5), "every field was filled"


def test_the_booking_keeps_every_time_its_farmer_was_told(played):
    times = played["times"]
    assert times[0]["kind"] == "booked" and [t["at"] for t in times[1:]] == [c["at"] for c in played["calls"]]
    assert len(times) >= 3 and times[1]["start"] < times[0]["start"], "called forward, then the cloud"
    for t, c in zip(times[1:], played["calls"], strict=True):
        if t["end"]:
            assert t["end"] in (c["text_en"] or c["text"]), (t, c)
    after_the_cloud = next(x["booking"] for x in played["seen"] if x["at"] >= times[2]["at"])
    assert after_the_cloud["times"][:3] == times[:3]


def test_what_is_ahead_starts_now_and_ends_with_the_card(played):
    for x in played["seen"]:
        b = x["booking"]
        if b["status"] == "completed":
            assert b["ahead"] is None
        else:
            assert b["ahead"]["start"] >= max(x["at"], b["slot_start"]) and b["ahead"]["end"] == b["slot_end"]


def test_a_field_that_has_water_hears_only_the_new_end(played):
    """The time from now on does not fit the start it was told an hour ago, so the call leaves the start out."""
    running = [c for c in played["calls"] if c["change"]["cause"] == "weather"]
    assert running, "no cloud came"
    for c in running:
        assert "now runs until" in (c["text_en"] or c["text"]) and "moved from" not in (c["text_en"] or c["text"])


@pytest.mark.parametrize("lang", ["hi", "mai", "bho", "en"])
def test_a_field_that_waits_still_hears_both_times(lang):
    f = db.Farmer(language=lang, display_name="Ramesh Sahni")
    c = {"kind": "moved", "cause": "weather", "old_slots": ["13:00", "13:30"], "new_slots": ["13:00", "13:30", "14:00"], "today_kattha": 6, "rest_kattha": 0}
    before, during = (str(saathi.callback_message(f, c, now, "2024-02-24")) for now in ("11:30", "13:10"))
    assert before != during
    assert i18n.english(saathi.callback_message(f, c, "13:10", "2024-02-24")) == (
        "Hello Ramesh. Because of cloud, your water now runs until 14:30, not 14:00. You still get the same water.")
    assert "13:00-14:30" in i18n.english(saathi.callback_message(f, c, "11:30", "2024-02-24"))
    assert "until 14:30" in i18n.english(i18n.Line(saathi.why_message(c, "13:10", lang), saathi.why_message(c, "13:10", "en")))


def test_a_neighbour_counts_with_its_morning_plan(played):
    """Nothing here says what the other pumps gave, so their water does not melt away as the day passes."""
    for pid in ("P2", "P3"):
        got = {next(p["water_m3_p50"] for p in x["pumps"] if p["pump_id"] == pid) for x in played["seen"]}
        assert len(got) == 1 and got.pop() > C.get("pump_rated_flow_m3h")


def test_nobody_is_called_to_the_field_without_time_to_walk_there(played):
    """The first version rang at 10:09 for water at 10:09."""
    forward = [(c["at"], t["start"]) for t, c in zip(played["times"][1:], played["calls"], strict=True) if t["start"] and c["change"]["kind"] in ("moved", "added")]
    assert forward
    for at, start in forward:
        ahead = int(start[:2]) * 60 + int(start[3:]) - int(at[:2]) * 60 - int(at[3:])
        assert ahead >= state.NOTICE_MIN or ahead <= 0, (at, start)  # 0 or less: the field already had water
