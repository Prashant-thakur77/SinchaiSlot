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
        assert first["pending"]["tool"] == "ask_seller" and then["pending"] is None
        assert "3600" in then["reply"] if farmer == BIG else True
        assert "less than or equal" not in then["reply"] and _refusal(farmer)[0][0] == "asked other"
        assert "पूछ" in then["reply"] or "पुछ" in then["reply"]


def test_a_big_field_is_told_the_days_it_takes():
    first = _ring(BIG)[0]
    assert "30 घंटे, यानी लगभग 4 दिन" in first["reply"] and "मंगलवार तक पूरा पानी नहीं" in first["reply"]


@pytest.mark.parametrize("said", ["हाँ", "हाँ बोल दो", "उन्हें बोल दो", "yes, ask them", "haan bol do", "हँ, कहि दियनि", "भोला को बोल दो", "हाँ, दूसरे पंप को बोल दीजिए", "ठीक है, पूछ लीजिए", "1"])
def test_yes_ask_them(said):
    assert _ring(BIG, said)[1]["pending"] is None and _refusal(BIG)[0][0] == "asked other"


# Each of these holds a word that books water elsewhere: write, give, take, do it, book, ok.
@pytest.mark.parametrize("said", ["मेरा नाम लिख लीजिए", "हमर नाम लिखि लिअ", "हाँ, मेरा नाम लिख लो", "हमार नाम लिख लीं", "write my name", "please put my name down", "mera naam likh lo", "सूची में रख लीजिए",
                                  "जब जगह हो तब फोन करना", "call me when a place is free", "मैं इंतजार कर लूँगा"])
def test_write_my_name_down_is_the_waiting_list_and_hires_nobody(said):
    from sinchai_api import state

    r = _ring(BIG, said)[1]
    assert r["pending"] is None and _refusal(BIG)[0][0] == "no water yet" and "सूची" in r["reply"] + "सूची" * (r["reply_en"] is None), r["reply"]
    assert not any(c["tool"] == "ask_seller" and c["confirmed"] for c in r["tool_calls"])
    assert f"{BIG}P0" in state.get_state().no_place


@pytest.mark.parametrize("said", ["पानी दे दो", "ठीक है", "बुक कर दो", "ok", "ले लो", "दे दीजिए", "book it", "हाँ, पानी चाहिए", "बताइए", "करो", "give me water", "yes, solar water", "लिख लो", "अच्छा ठीक है भाई"])
def test_words_that_book_water_do_not_hire_a_diesel_pump(said):
    r = _ring(BIG, said)[1]
    assert _refusal(BIG)[0][0] == "no water yet" and not any(c["tool"] == "ask_seller" and c["confirmed"] for c in r["tool_calls"]), r["reply"]


def _open_question(farmer: str) -> int:
    from sinchai_api import db

    with db.session() as s:
        return s.query(db.Issue).filter_by(farmer_id=farmer, kind="ask_pump", status="open").one().id


def _last_call(farmer: str) -> str:
    from sinchai_api import state

    return next(c["text_en"] or c["text"] for c in reversed(state.get_state().callbacks) if c["farmer_id"] == farmer)


def test_the_operator_asks_and_the_farmer_is_rung_with_the_answer():
    from sinchai_api import db, state, tools

    me = tools.ToolContext(role="operator")
    _ring(BIG, "1")
    plot, waiting = f"{BIG}P0", state.get_state().no_place
    assert plot in waiting, "nobody has said yes, so the farmer still waits for solar water too"
    first = tools.call("seller_answer", {"issue_id": _open_question(BIG), "free": False}, me)
    assert plot in waiting and _refusal(BIG)[0][0] == "no water yet" and first["next"]["name"] != "Bhola Yadav"
    assert "Bhola Yadav cannot come today." in _last_call(BIG) and first["next"]["name"] in _last_call(BIG)
    again = _ring(BIG)[0]
    assert "Bhola" not in again["reply_en"] and first["next"]["name"] in again["reply_en"], "who cannot come is not offered again"
    _ring(BIG, "1")
    done = tools.call("seller_answer", {"issue_id": _open_question(BIG), "free": True}, me)
    assert plot not in waiting and _refusal(BIG)[0][0] == "other pump" and "will come and water your field" in _last_call(BIG)
    with db.session() as s:
        i = s.get(db.Issue, done["issue_id"])
        assert i.status == "done" and s.get(db.Seller, i.ask["seller_id"]).agent_bookings == 1
    assert tools.call("seller_answer", {"issue_id": done["issue_id"], "free": False}, me)["already"], "an answer is written down once"


def test_a_farmer_cannot_answer_for_the_other_pump():
    from sinchai_api import tools

    _ring(BIG, "1")
    r, _, err = tools.timed_call("seller_answer", {"issue_id": _open_question(BIG), "free": True}, tools.ToolContext(role="farmer", user_ref=BIG))
    assert "may not call" in err


@pytest.mark.parametrize("said", ["उनसे झगड़ा है", "कोई और है क्या?", "हुनका सँ हमर झगड़ा अछि", "केहू और बा?", "we have a quarrel with him", "anyone else?"])
def test_somebody_else_can_be_asked(said):
    from sinchai_api.agents import saathi

    r = _ring(BIG, said)[1]
    assert r["pending"]["tool"] == "choose_seller" and "भोला" not in r["reply"] and "Bhola" not in (r["reply_en"] or r["reply"])
    said_en = r["reply_en"] or r["reply"]
    assert "press 1" in said_en and "press 2" in said_en and "press 0" in said_en
    picked = saathi.handle(f"no-{BIG}", BIG, "2", channel="ivr")
    assert picked["pending"] is None and _refusal(BIG)[0][0] == "asked other", "two is the second pump here, not a no"


def test_a_pump_is_picked_by_its_owners_name():
    r = _ring(BIG, "गोपाल पासवान को बोल दीजिए")[1]
    assert r["pending"]["tool"] == "ask_seller" and "गोपाल" in r["reply"], "the hours and the price of this pump are read out before anybody is asked"
    assert _refusal(BIG)[0][0] == "no water yet"
    r = _ring(BIG, "कोई और है क्या?", "राजू को बोलो")[2]
    assert r["pending"] is None and "राजू" in r["reply"] and _refusal(BIG)[0][0] == "asked other"
    assert _ring(BIG, "कोई और है क्या?", "0")[2]["pending"] is None


@pytest.mark.parametrize("said", ["3", "जितना हो सके उतना ही दे दो", "जतेक भऽ सकय ओतबे दऽ दिअ", "as much as you can", "थोड़ा ही सही"])
def test_the_part_that_fits_is_offered_with_its_price(said):
    first, r = _ring(BIG, said)
    assert "उसके लिए 3" in first["reply"] and r["pending"]["tool"] == "book_slot", r["reply"]
    assert "42 " in r["reply"] and "50 " not in r["reply"]  # 42 of the 50 kattha are possible by Tuesday
    assert _refusal(BIG)[0][0] == "no water yet", "nothing is booked before a yes"


@pytest.mark.parametrize("said", ["तो फिर मैं क्या करूँ? कहाँ से पानी लूँ?", "तखन हमर खेत तँ सुखि जायत, की करी?", "what should I do now?", "त अब हम का करीं?"])
def test_what_shall_i_do_now_gets_the_ways_that_are_left(said):
    r = _ring(BIG, said)[1]
    en = r["reply_en"] or r["reply"]
    assert r["pending"]["tool"] == "ask_seller" and "press 1 and I ask" in en and "press 2" in en and "press 3" in en, en


@pytest.mark.parametrize("said", ["वह पंप कितनी दूर है?", "ओ पंप कतेक दूर अछि?", "how far is that pump?", "भोला का पंप कहाँ है?"])
def test_how_far_the_other_pump_is(said):
    r = _ring(BIG, said)[1]
    assert "from your field" in (r["reply_en"] or r["reply"]) and r["pending"]["tool"] == "ask_seller"


@pytest.mark.parametrize("said", ["अभी पैसा नहीं है, फसल बेचकर दूँगा", "आधा पैसा बाद में दूँ तो चलेगा?", "गहूँ कटलाक बाद देब", "अबहीं पइसा नइखे", "I have no money now, can I pay when I sell the wheat?"])
def test_paying_after_the_harvest_is_heard_before_the_booking(said):
    """The terms are read out first, and offered again as soon as something is booked: a debt needs a yes of its own."""
    first, r, booked = _ring("H03", said, "1")
    en = r["reply_en"] or r["reply"]
    assert "half can wait until after the harvest: Rs" in en and r["pending"]["tool"] == "book_slot", en
    assert booked["pending"]["tool"] == "pay_after_harvest" and "after harvest" in (booked["reply_en"] or booked["reply"])


def test_the_offer_keeps_its_two_days_when_it_is_said_again():
    split = _ring("H14", "मीटर का हिसाब कैसे होता है?")
    if "by" not in (split[0]["reply_en"] or ""):
        pytest.skip("the whole field fits today")
    assert "today from" in split[1]["reply_en"] and "and the other" in split[1]["reply_en"], split[1]["reply_en"]


@pytest.mark.parametrize("said", ["मेरी फसल तो पानी के बिना सूख कर मर गई", "हमर फसल पानि बिना सुखि गेल, मरि गेल"])
def test_nobody_sells_water_for_a_dead_crop(said):
    r = _ring("H03", said)[1]
    assert r["pending"] is None and "1 दबा" not in r["reply"] and "1800-180-1551" in r["reply"]


@pytest.mark.parametrize("said, words", [("पानी पीने लायक है क्या?", "not been tested for drinking"), ("ई पानि पीबाक जोग अछि?", "not been tested for drinking"), ("मेरा गेहूँ कितने दिन रुक सकता है?", "needs its water by"),
                                         ("खेत के मालिक से पूछना पड़ेगा क्या?", "do not have to ask the owner"), ("नकद दे दूँ तो चलेगा?", "cash is fine"), ("केहू आदमी से बात कराईं", "will phone you"),
                                         ("नुकसान कौन भरेगा?", "The pump cannot pay for the crop"), ("सबेरे से बइठल बानी, केहू ना आइल", "will phone you")])
def test_plain_questions_have_plain_answers(said, words):
    r = _ring("H03", said)[1]
    assert words in (r["reply_en"] or r["reply"]), r["reply_en"] or r["reply"]


@pytest.mark.parametrize("said", ["2", "नहीं", "जब जगह हो तब फोन करना", "call me when a place is free"])
def test_no_to_the_other_pump_keeps_the_place_in_the_queue(said):
    r = _ring(BIG, said)[1]
    assert r["pending"] is None and _refusal(BIG)[0][0] == "no water yet"


@pytest.mark.parametrize("said", ["2 बजे के बाद मिलत?", "at 2 o'clock?", "थोड़ा सा भी पानी नहीं मिलेगा?", "मुझे ही क्यों मना किया", "why can you not give it?"])
def test_a_question_is_answered_with_the_reason_and_the_offer_stays(said):
    r = _ring(BIG, said)[1]
    assert r["pending"]["tool"] == "ask_seller"
    assert ("50" in r["reply"] and "46" in r["reply"]) and "3600" in r["reply"], r["reply"]


@pytest.mark.parametrize("said", ["कितना रुपया लगेगा?", "डीजल वाला महंगा है", "how much is it?"])
def test_the_price_after_a_no_is_the_price_of_the_other_pump(said):
    r = _ring(BIG, said)[1]
    assert r["pending"]["tool"] == "ask_seller" and "3600" in r["reply"]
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
    from sinchai_api import db, tools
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
    tools.call("seller_answer", {"issue_id": _open_question(BIG), "free": True}, tools.ToolContext(role="operator"))
    assert hisaab.answer("How many farmers were told no?")["rows"][0][3] == 1


def test_a_new_day_forgets_what_came_of_yesterdays_no():
    from sinchai_api import seed

    _ring(BIG, "1")
    seed.restore_snapshot()
    assert _refusal(BIG)[0][0] == "no water yet"


def test_a_tool_that_is_called_wrongly_answers_in_a_sentence():
    from sinchai_api import tools

    r, _, err = tools.timed_call("ask_seller", {"farmer_id": BIG, "seller_id": "S1", "hours": -3}, tools.ToolContext(role="farmer", user_ref=BIG))
    assert "error" in r and "\n" not in err and "pydantic" not in err
