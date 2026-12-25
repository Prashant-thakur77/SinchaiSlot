"""The no comes while something can still be done: another pump only when it is fast enough, the true reason, and the days."""

import pytest
from sinchai_api import db, promise_live, state, tools
from sinchai_api.agents import runtime, saathi

SMALL = "P2H08"  # nine kattha of wheat that can wait until Monday, told on Saturday: the one the tour rings
ME = tools.ToolContext(role="system")


@pytest.fixture(autouse=True)
def village(seeded):
    from sinchai_api import seed

    def fresh():
        seed.restore_snapshot()
        runtime.SESSIONS.clear()
        state.reset_state()

    fresh()
    yield state.get_state()
    fresh()


@pytest.fixture()
def sellers(village):
    """The list of pumps for hire, to be changed by one test."""
    with db.session() as s:
        before = {x.id: (x.available, x.rate_rs_per_h, x.flow_m3h) for x in s.query(db.Seller)}
        yield s
        for x in s.query(db.Seller).all():
            if x.id in before:
                x.available, x.rate_rs_per_h, x.flow_m3h = before[x.id]
            else:
                s.delete(x)
        s.commit()


def ring(farmer, *said):
    out = [saathi.handle(f"useful-{farmer}", farmer, "", channel="ivr", opening=True)]
    return [*out, *(saathi.handle(f"useful-{farmer}", farmer, x, channel="ivr") for x in said)]


def in_english(r):
    return r["reply_en"] or r["reply"]


def test_no_farm_power_is_in_reach_so_only_diesel_pumps_are_for_hire():
    with db.session() as s:
        assert {x.kind for x in s.query(db.Seller)} == {"diesel"}


def test_everybody_who_is_told_no_can_still_be_watered_in_time(village):
    with db.session() as s:
        refused = {p.id: p.farmer_id for p in s.query(db.Plot).filter(db.Plot.id.in_(village.no_place))}
    assert len(refused) >= 5
    for plot, farmer in refused.items():
        r = tools.call("find_slots", {"farmer_id": farmer, "plot_id": plot}, ME)
        assert r["days_left"] >= 1 and r["seller"]["hours"] <= promise_live.DAY_H * (r["days_left"] + 1), r


def test_the_tour_rings_the_small_field():
    from fastapi.testclient import TestClient
    from sinchai_api.main import app

    assert TestClient(app).get("/api/village").json()["refused"] == SMALL


def test_the_small_field_hears_what_the_slide_says():
    said = in_english(ring(SMALL)[0])
    assert "cannot fill your 9 kattha of wheat by Monday, so I am telling you now" in said
    assert "needs 6 hours for it, about Rs 720. I will call if a place becomes free." in said


def test_a_pump_that_is_too_slow_is_not_offered(village, sellers):
    for x in sellers.query(db.Seller):
        x.flow_m3h = 3.0
    sellers.commit()
    r = ring(SMALL)[0]
    assert r["pending"]["tool"] == "book_slot", "the part that can still be done in time is offered"
    assert "no other pump near you can do it that fast either" in in_english(r) and "Bhola" not in in_english(r)
    part = tools.call("find_slots", {"farmer_id": SMALL}, ME)["part_kattha"]
    assert 0 < part < 9 and f"But {part} kattha are possible in time" in in_english(r)
    ring(SMALL, "1")
    with db.session() as s:
        b = s.query(db.Booking).filter(db.Booking.farmer_id == SMALL, db.Booking.day == village.day).one()
        assert b.finish_by <= s.get(db.Plot, b.plot_id).need_by


def test_nothing_is_offered_when_nothing_is_left(village, sellers):
    for x in sellers.query(db.Seller):
        x.available = False
    plot = sellers.get(db.Plot, f"{SMALL}P0")
    before, plot.need_by = plot.need_by, village.day
    sellers.commit()
    village.stood_since = village.clock  # the machine stands still on the last day
    try:
        r = ring(SMALL)[0]
        assert r["pending"] is None and "either, so I am telling you now. I will call if a place becomes free." in in_english(r)
    finally:
        plot.need_by = before
        sellers.commit()


@pytest.mark.parametrize("why", ["क्यों नहीं? दूसरों को तो दे रहे हो", "हमरा किएक नै, दोसर केँ तऽ दै छी", "काहे ना होई? दोसर के त देत बानी", "Why not? You give it to others", "क्यों?", "why?", "दूसरों को मिल रहा है"])
@pytest.mark.parametrize("hung_up", [False, True])
def test_why_gets_the_true_reason(village, why, hung_up):
    if hung_up:  # said no to the other pump, and asks afterwards
        ring(SMALL, "2")
        r = saathi.handle("later", SMALL, why, channel="ivr")
    else:
        r = ring(SMALL, why)[1]
        assert r["pending"]["tool"] == "ask_seller"
    with db.session() as s:
        p = s.get(db.Plot, f"{SMALL}P0")
        room, per = promise_live.room_for(village, s, p), promise_live.m3_per_kattha(p, p.need_m3)
    said = in_english(r)
    assert f"about {int(room.sun / per)} kattha, and {round(room.promised / per)} kattha are promised" in said and "by Monday" in said, said
    assert room.free < p.need_m3


@pytest.mark.parametrize("said", ["कल मिल सकता है क्या?", "मैं दो दिन रुक सकती हूँ", "काल्हि भेटत?", "हम दू दिन रुकि सकै छी", "काल्ह मिली का?", "हम दू दिन रुक सकीले", "tomorrow?", "I can wait two days"])
def test_waiting_is_looked_at_truthfully(said):
    r = ring(SMALL, said)[1]
    assert "before Tuesday. That is too late for your wheat, which needs its water by Monday." in in_english(r), in_english(r)
    assert r["pending"]["tool"] == "ask_seller"


def test_the_one_who_can_wait_gets_a_place_that_became_free(village):
    ring(SMALL)
    with db.session() as s:
        for b in s.query(db.Booking).filter(db.Booking.pump_id == "P2", db.Booking.day == village.day):
            b.status = "cancelled"
        s.commit()
    r = saathi.handle(f"useful-{SMALL}", SMALL, "I can wait two days", channel="ivr")
    assert r["pending"]["tool"] == "book_slot" and "9 kattha" in in_english(r)


@pytest.mark.parametrize(("lang", "only"), [("hi", "सबसे पहले"), ("mai", "सब सँ पहिने"), ("bho", "सबसे पहिले"), ("en", "first")])
def test_nobody_is_promised_the_first_call(lang, only):
    from sinchai_api.agents import i18n

    assert only not in i18n.T["seller_declined"][lang]


def test_the_offer_is_compared_with_the_cheapest_pump_in_reach(village, sellers):
    offer = tools.call("find_slots", {"farmer_id": "H01"}, ME)
    assert "Rs 141 cheaper than diesel" in in_english(ring("H01")[0])
    sellers.add(db.Seller(id="S9", display_name="Test (electric)", kind="electric", rate_rs_per_h=90, flow_m3h=20, lon=85.9, lat=25.6))
    sellers.commit()
    runtime.SESSIONS.clear()
    said = in_english(ring("H01")[0])
    kept = int(round(offer["need_m3"] * 4.5) - offer["price_rs"])
    assert f"Rs {kept} cheaper than the electric pump nearby" in said and "diesel" not in said, said
    sellers.get(db.Seller, "S9").rate_rs_per_h = 80  # as cheap as we are
    sellers.commit()
    runtime.SESSIONS.clear()
    assert "cheaper than" not in in_english(ring("H01")[0])


def test_the_operator_sees_who_was_told_no_and_what_became_of_them(village):
    """The list of the operator app: who waits comes first, with the time of the no and the last useful day."""
    with db.session() as s:
        now = {r["plot_id"]: r for r in village.snapshot()["told_no"]}
        small = s.query(db.Plot).filter(db.Plot.farmer_id == SMALL).one()
        assert now[small.id]["waits"] and now[small.id]["outcome"] == "no water yet"
        assert (now[small.id]["farmer_id"], now[small.id]["kattha"], now[small.id]["need_by"], now[small.id]["crop"]) == (SMALL, 9, small.need_by, "wheat")
        assert now[small.id]["at"] and list(now)[:len(village.no_place)] == village.no_place
    ring(SMALL, "1")  # yes, ask Bhola Yadav
    assert next(r for r in village.snapshot()["told_no"] if r["plot_id"] == small.id)["outcome"] == "asked other"
    with db.session() as s:
        question = s.query(db.Issue).filter_by(farmer_id=SMALL, kind="ask_pump").one().id
    tools.call("seller_answer", {"issue_id": question, "free": True}, tools.ToolContext(role="operator"))
    after = village.snapshot()["told_no"]
    assert after[-1]["plot_id"] == small.id and not after[-1]["waits"] and after[-1]["outcome"] == "other pump"


def test_the_operator_can_note_who_booked(village):
    from fastapi.testclient import TestClient
    from sinchai_api.main import app

    web = TestClient(app)
    first = web.get("/api/bookings").json()[0]
    tools.call("who_booked", {"booking_id": first["id"], "booked_by": "wife"}, ME)
    assert next(b for b in web.get("/api/bookings").json() if b["id"] == first["id"])["booked_by"] == "wife"
