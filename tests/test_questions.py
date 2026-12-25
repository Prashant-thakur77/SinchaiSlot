"""The first questions a farmer asks get a short true answer, and an open offer stays open behind it."""

import re

import pytest
from sinchai_api import db, promise_live, state, tools
from sinchai_api.agents import i18n, questions, runtime, saathi
from sinchai_schemas import constants as C


@pytest.fixture()
def village(seeded):
    from sinchai_api.seed import restore_snapshot

    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()
    yield state.get_state()
    restore_snapshot()
    state.reset_state()


def caller(told_yes=True):
    """A farmer who buys water, whose field needs it and who is told yes (or no) this morning."""
    with db.session() as s:
        plots = s.query(db.Plot).join(db.Farmer, db.Farmer.id == db.Plot.farmer_id).filter(
            db.Plot.need_m3 > 10, db.Plot.pump_id == "P1", ~db.Farmer.owner).order_by(db.Plot.id).all()
        s.expunge_all()
    for p in plots:
        r = tools.call("find_slots", {"farmer_id": p.farmer_id}, tools.ToolContext(role="system"))
        if r.get("available") is told_yes and r.get("reason") != "already_booked":
            return p, r
    raise AssertionError("nobody")


def say(fid, text, opening=False):
    return saathi.handle(f"q-{fid}", fid, text, opening=opening)


ASKED = {
    "pay_first": ["पैसा पहले क्यों दूँ अगर पानी नहीं आया तो", "पाइ पहिने किएक", "पइसा पहिले काहे दीं", "Why should I pay first if the water does not come?"],
    "per_hour": ["एक घंटे का कितना", "कतेक घंटा लागत", "केतना घंटा लागी", "How much for one hour?", "How many hours?"],
    "dearer": ["आप महंगे क्यों हैं", "पड़ोसी 100 रुपये घंटा देता है", "The neighbour gives it for 100 an hour, why are you dearer?", "sasta pump kaun hai"],
    "electric": ["बिजली वाला पंप सस्ता है क्या", "बिजली के पंप से क्यों नहीं", "नलकूप का पानी सस्ता पड़ेगा", "बिजली बला पंप सँ किएक नै", "बिजली के पंप से काहे ना",
                 "bijli ka pump sasta hai kya", "nalkoop se kyon nahi", "Is an electric pump cheaper?", "Why not farm power?", "my neighbour has a farm connection"],
    "why_not_me": ["मुझे क्यों नहीं मिला", "हमरा किएक नै", "हमरा काहे ना", "Why not me?", "Why did the big farmer get it?"],
    "overcharge": ["दीदी ज़्यादा पैसा मांग रही है", "बेसी पाइ माँगैत अछि", "जादे पइसा मांगत बा", "The operator is asking extra money"],
    "evening": ["शाम को पानी मिलेगा", "राति मे पानि भेटत", "साँझ के पानी मिली", "Water in the evening?"],
    "other_crop": ["मेरे खेत में तम्बाकू है", "हमर खेत मे तमाकू अछि", "My field has mustard"],
}


@pytest.mark.parametrize(("key", "text"), [(k, t) for k, xs in ASKED.items() for t in xs])
def test_the_question_is_understood_and_the_offer_stays_open(village, key, text):
    p, _ = caller()
    offer = say(p.farmer_id, "", opening=True)
    assert offer["pending"]["tool"] == "book_slot"
    out = say(p.farmer_id, text)
    starts = [re.split(r"{", line)[0].strip() for line in i18n.T[key].values()]
    assert out["reply"].startswith(tuple(starts)), out["reply"]
    assert out["pending"] and out["pending"]["tool"] == "book_slot", "the offer was lost"
    with db.session() as s:
        assert not s.query(db.Booking).filter(db.Booking.farmer_id == p.farmer_id).count(), "a question is not a yes"
    say(p.farmer_id, "1")
    with db.session() as s:
        assert s.query(db.Booking).filter(db.Booking.farmer_id == p.farmer_id).count() == 1


@pytest.mark.parametrize(("lang", "text"), [("hi", "बिजली वाला पंप सस्ता है क्या"), ("mai", "बिजली बला पंप सँ किएक नै अछि"), ("bho", "बिजली के पंप से काहे ना बा"),
                                          ("en", "Is an electric pump cheaper than you?")])
def test_a_cheap_farm_connection_beats_us_and_we_say_so(village, lang, text):
    p, offer = caller()
    if lang == "hi":  # a farmer whose own language is Hindi; the other three are heard from the words
        runtime.remember(p.farmer_id, "language", "hi")
    out = say(p.farmer_id, text)
    with db.session() as s:
        other = promise_live.diesel_seller(s, p.need_m3)
    assert out["reply"].startswith(i18n.T["electric"][lang].split("{")[0]), out["reply"]
    assert str(other["price_rs"]) in out["reply"] and str(round(offer["price_rs"])) in out["reply"]


@pytest.mark.parametrize("text", ["बिजली नहीं है", "बिजली कब आएगी", "bijli kat gayi", "The power is gone", "The electric motor is not working", "बिजली बंद है"])
def test_a_power_cut_is_not_a_question_about_the_price(village, text):
    p, _ = caller()
    assert not say(p.farmer_id, text)["reply"].startswith(tuple(line.split("{")[0] for line in i18n.T["electric"].values()))


def test_every_answer_exists_in_all_languages_with_the_same_numbers():
    for key in [*questions.WORDS, "field_size", "best_other", "cheaper", "harvest_first"]:
        holes = {lang: sorted(re.findall(r"{(\w+)}", i18n.T[key][lang])) for lang in ("hi", "mai", "bho", "en")}
        assert len({tuple(h) for h in holes.values()}) == 1, (key, holes)


def test_how_much_is_the_price_of_the_callers_own_field(village):
    per, _ = questions.usual_price()
    for fid in ("H02", "H03", "H14"):
        with db.session() as s:
            p = s.query(db.Plot).filter(db.Plot.farmer_id == fid).order_by(db.Plot.need_m3.desc(), db.Plot.id).first()
            kattha = p.area_ha * C.get("katha_per_ha")
        q = tools.call("quote_price", {"farmer_id": fid}, tools.ToolContext(role="system"))
        assert q["price_rs"] == pytest.approx(per * kattha, rel=0.35), (fid, kattha, q)
        assert q["kattha"] == pytest.approx(kattha, abs=1)


def test_no_water_is_sold_for_an_empty_field(village):
    with db.session() as s:
        assert not [p.id for p in s.query(db.Plot).filter(db.Plot.crop == "fallow", db.Plot.need_m3 > 0)]


def test_one_watering_is_the_depth_the_comparison_uses(village):
    with db.session() as s:
        for p in s.query(db.Plot).filter(db.Plot.need_m3 > 0):
            assert p.need_m3 <= C.get("buyer_depth_mm") * 10 * p.area_ha + 0.2, p.id


def test_a_bigger_field_than_on_the_list_is_checked_by_a_person(village):
    p, offer = caller()
    say(p.farmer_id, "", opening=True)
    out = say(p.farmer_id, f"My field is {offer['kattha'] + 7} kattha, not {offer['kattha']}")
    assert f"On my list this field has {offer['kattha']} kattha" in out["reply"] and out["pending"]["tool"] == "book_slot"
    with db.session() as s:
        assert s.query(db.Issue).filter(db.Issue.kind == "field", db.Issue.farmer_id == p.farmer_id).count() == 1


def test_a_complaint_about_the_operator_goes_past_the_operator(village):
    from fastapi.testclient import TestClient
    from sinchai_api.main import app

    client = TestClient(app)
    p, _ = caller()
    say(p.farmer_id, "The operator is asking extra money")
    assert not [i for i in client.get("/api/issues").json() if i["kind"] == "overcharge"]
    assert [i["farmer_id"] for i in client.get("/api/issues?owner=1").json()] == [p.farmer_id]


def test_pay_after_harvest_before_booking_leads_to_an_offer(village):
    p, _ = caller()
    out = say(p.farmer_id, "I will pay after harvest")
    assert out["reply"].startswith("Yes, half can wait until after the harvest: Rs ") and "First let us fix the time." in out["reply"] and out["pending"]["tool"] == "book_slot"


@pytest.fixture
def cheap_seller(village):
    def set_rate(rs):
        with db.session() as s:
            x = s.get(db.Seller, "S2")
            before, x.rate_rs_per_h = x.rate_rs_per_h, rs
            s.commit()
        return before

    before = set_rate(50)
    yield
    set_rate(before)  # the villages of the other test files start from this list of pumps


def test_a_cheaper_pump_is_named_also_when_we_can_do_it(cheap_seller):
    p, r = caller()
    assert r["cheaper"]["seller_id"] == "S2" and r["cheaper"]["price_rs"] < r["price_rs"]
    assert say(p.farmer_id, "water")["reply"].count(str(r["cheaper"]["price_rs"])) >= 1


@pytest.mark.parametrize("m3", [-5, 0, 1e12])
def test_odd_amounts_are_refused(village, m3):
    for tool in ("quote_price", "find_slots"):
        with pytest.raises(Exception):  # noqa: B017 - the API turns it into a 4xx
            tools.call(tool, {"farmer_id": "H02", "m3": m3}, tools.ToolContext(role="system"))


def test_a_question_we_do_not_know_keeps_the_offer_open(village):
    p, _ = caller()
    say(p.farmer_id, "", opening=True)
    out = say(p.farmer_id, "पंप खराब हो गया तो मेरे बच्चे क्या खाएँगे?")
    assert out["pending"] and out["pending"]["tool"] == "book_slot", out["reply"]


def test_the_crop_we_already_know_is_no_other_crop():
    from sinchai_api.agents.nlu import parse

    said = parse("हमने तो खेत में आलू लगाया है")
    assert questions.heard(said, ("wheat",)) == "other_crop" and questions.heard(said, ("potato",)) is None


@pytest.mark.parametrize("name", ["questions_blind.json", "questions_blind_2.json"])
def test_the_blind_questions_are_answered_and_none_is_taken_for_a_yes(village, name):
    """Written by somebody who had not seen the rules; the first scores are in reports/questions_first_runs.json."""
    from evals.questions import score

    now = score(name)
    assert now["booked"] == 0 and now["offer_lost"] == 0 and now["answered_without_a_question"] == 0
    assert now["answered"] >= 0.95 * now["questions"], now["missed"]


def test_a_question_nobody_wrote_a_rule_for_goes_to_a_person_and_the_offer_stays(village):
    p, _ = caller()
    say(p.farmer_id, "", opening=True)
    out = say(p.farmer_id, "What wood is this pump made of?")
    assert out["pending"] and out["pending"]["tool"] == "book_slot"
    with db.session() as s:
        last = s.query(db.Issue).order_by(db.Issue.id.desc()).first()
    assert last.farmer_id == p.farmer_id and "What wood" in last.note
