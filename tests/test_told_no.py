"""What happens after a no: the other pump can be asked, every question gets an answer, and the no is written down."""

import pytest

pytestmark = pytest.mark.usefixtures("fresh")

BIG = "H31"  # 50 kattha of wheat that needs its water by Tuesday, told on Saturday


@pytest.fixture()
def fresh(seeded):
    from sinchai_api import seed, state
    from sinchai_api.agents import runtime

    seed.restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()
    yield
    seed.restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()


def _ring(farmer: str, *said: str) -> list[dict]:
    from sinchai_api.agents import saathi

    out = [saathi.handle(f"no-{farmer}", farmer, "", channel="ivr", opening=True)]
    return out + [saathi.handle(f"no-{farmer}", farmer, x, channel="ivr") for x in said]


def _refusal(farmer: str) -> list[tuple[str, int]]:
    from sinchai_api import db

    with db.session() as s:
        return [(r.outcome, r.kattha) for r in s.query(db.Refusal).filter_by(farmer_id=farmer)]


def test_everyone_who_is_told_no_can_ask_for_the_other_pump():
    from sinchai_api import db, state

    with db.session() as s:
        told_no = [p.farmer_id for p in s.query(db.Plot).filter(db.Plot.id.in_(state.get_state().no_place))]
    assert len(told_no) >= 3 and BIG in told_no
    for farmer in told_no:
        first, then = _ring(farmer, "1")
        assert first["pending"]["tool"] == "book_seller" and then["pending"] is None
        assert "3600" in then["reply"] if farmer == BIG else True
        assert "less than or equal" not in then["reply"] and _refusal(farmer)[0][0] == "other pump"


def test_a_big_field_is_told_the_days_it_takes():
    first = _ring(BIG)[0]
    assert "30 घंटे, यानी लगभग 4 दिन" in first["reply"] and "मंगलवार तक पूरा पानी नहीं" in first["reply"]


@pytest.mark.parametrize("said", ["हाँ", "हाँ बोल दो", "उन्हें बोल दो", "yes, ask them", "haan bol do", "हँ, कहि दियनि"])
def test_yes_tell_them(said):
    assert _ring(BIG, said)[1]["pending"] is None and _refusal(BIG)[0][0] == "other pump"


@pytest.mark.parametrize("said", ["2", "नहीं", "जब जगह हो तब फोन करना", "call me when a place is free"])
def test_no_to_the_other_pump_keeps_the_place_in_the_queue(said):
    r = _ring(BIG, said)[1]
    assert r["pending"] is None and _refusal(BIG)[0][0] == "no water yet"


@pytest.mark.parametrize("said", ["2 बजे के बाद मिलत?", "at 2 o'clock?", "थोड़ा सा भी पानी नहीं मिलेगा?", "मुझे ही क्यों मना किया", "why can you not give it?"])
def test_a_question_is_answered_with_the_reason_and_the_offer_stays(said):
    r = _ring(BIG, said)[1]
    assert r["pending"]["tool"] == "book_seller"
    assert ("50" in r["reply"] and "46" in r["reply"]) and "3600" in r["reply"], r["reply"]


@pytest.mark.parametrize("said", ["कितना रुपया लगेगा?", "डीजल वाला महंगा है", "how much is it?"])
def test_the_price_after_a_no_is_the_price_of_the_other_pump(said):
    r = _ring(BIG, said)[1]
    assert r["pending"]["tool"] == "book_seller" and "3600" in r["reply"]
    assert "जगह नहीं" in r["reply"] or "no place" in r["reply"]


def test_paying_after_the_harvest_is_no_refusal():
    from sinchai_api.agents import saathi

    saathi.handle("mai-pay", "H01", "", channel="ivr", opening=True)
    r = saathi.handle("mai-pay", "H01", "अखन पाइ नै अछि, फसल के बाद देब", channel="ivr")
    assert r["pending"] is not None, r["reply"]


def test_an_hour_in_a_sentence_is_no_key():
    r = _ring("H01", "2 बजे के बाद मिलत?")[1]
    assert r["pending"] is not None and r["pending"]["tool"] == "book_slot"


@pytest.mark.parametrize("h, days, said", [(0.5, 1, "आधा घंटा"), (1, 1, "1 घंटा"), (1.5, 1, "डेढ़ घंटा"), (2.5, 1, "ढाई घंटे"), (5.5, 1, "साढ़े 5 घंटे"), (28, 4, "28 घंटे, यानी लगभग 4 दिन")])
def test_hours_as_people_say_them(h, days, said):
    from sinchai_api.agents import i18n

    assert str(i18n.hours(h, days, "hi")) == said


def test_a_word_all_three_languages_share_does_not_change_the_language():
    from sinchai_api.agents.nlu import detect_language

    assert detect_language("पटवन कब मिली?", "bho") == "bho" and detect_language("मेरा पानी कब मिलेगा, आप बताइए", "bho") == "hi"


def test_the_no_is_written_down_and_counted():
    from sinchai_api import db
    from sinchai_api.agents import hisaab

    with db.session() as s:
        rows = [(r.pump_id, r.kattha) for r in s.query(db.Refusal)]
    a = hisaab.answer("How many farmers were told no?")
    assert a["rows"][0][:2] == [len(rows), sum(k for _, k in rows)] and str(len(rows)) in a["answer"], a
    one = hisaab.answer("How many farmers were told no at pump P1?")
    assert one["rows"][0][0] == sum(p == "P1" for p, _ in rows)
    assert "मना" in hisaab.answer("कितने किसानों को मना किया गया?")["answer"]
    who = hisaab.answer("Who was told no today?")
    assert {r[0] for r in who["rows"]} >= {BIG, "P2H08"} and "Shanti" not in who["answer"]  # the number of the field, never a name
    assert "P2H08 (9 kattha, needs water by 26 February)" in who["answer"] and hisaab.answer("आज किसको मना किया गया?")["rows"] == who["rows"]
    assert hisaab.answer(f"Was {BIG} told no?")["sql"] is None
    assert hisaab.answer("told no because of the caste")["sql"] is None
    _ring(BIG, "1")
    assert hisaab.answer("How many farmers were told no?")["rows"][0][3] == 1


def test_a_new_day_forgets_what_came_of_yesterdays_no():
    from sinchai_api import seed

    _ring(BIG, "1")
    seed.restore_snapshot()
    assert _refusal(BIG)[0][0] == "no water yet"


def test_a_tool_that_is_called_wrongly_answers_in_a_sentence():
    from sinchai_api import tools

    r, _, err = tools.timed_call("book_seller", {"farmer_id": BIG, "seller_id": "S1", "hours": -3}, tools.ToolContext(role="farmer", user_ref=BIG))
    assert "error" in r and "\n" not in err and "pydantic" not in err
