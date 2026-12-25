"""Anybody of the family can book, and it is noted who did; short answers on who pays, who brings the pipe and money back; and no
reply holds a double comma, a double space, a "None" or a brace that nobody filled."""

import re

import pytest
from sinchai_api import db, state, tools
from sinchai_api.agents import i18n, questions, runtime, saathi
from sinchai_api.agents.nlu import parse

ASKED = {
    "family": [
                "मेरे पति घर पर नहीं हैं, क्या मैं बुक कर सकती हूँ?",
                "मेरा बेटा बाहर है, मैं बुक करा सकती हूँ क्या?",
                "क्या औरतें भी फ़ोन कर सकती हैं?",
                "हमर घरबला परदेस मे छथि, हम बुक कऽ सकै छी?",
                "ओ घर पर नै छथि, हम हुनकर कनिया छी",
                "जनानी सब सेहो बुक करा सकैत अछि की?",
                "हमार मरद घरे नइखन, हम बुक कर सकीले?",
                "हम उनकर पतोह हईं, पानी ले सकीले का?",
                "मेहरारू लोग भी बुक कर सकेला का?",
                "My husband is not home, may I book?",
                "Can a woman book water?",
                "I am his wife, can I book?",
                "mere pati ghar par nahi hain, main book kar sakti hun kya"],
    "share_crop": [
                "खेत बटाई पर है, पानी का पैसा मालिक देगा या मैं?",
                "बटाई के खेत का पैसा कौन देगा?",
                "खेत का मालिक पैसा देगा या मैं दूँ?",
                "बटाइक खेत अछि, पानिक पाइ के देत?",
                "बटैया मे पाइ मालिक देतै कि हम?",
                "बटाई के खेत बा, पइसा के दी?",
                "अधिया पर खेती बा, पइसा केकरा देवे के बा?",
                "I farm on shares, who pays for the water, the landlord or me?",
                "The field is sharecropped, who pays?",
                "khet batai par hai, paisa kaun dega"],
    "pipe": [
                "पाइप कौन लाएगा?",
                "क्या पाइप मुझे लाना है?",
                "पाइप आप देंगे या मैं लाऊँ?",
                "पाइप के आनत?",
                "पाइप हमरा आनऽ पड़त की?",
                "पाइप के लगाओत?",
                "पाइप के ले आई?",
                "पाइप हमरे लगावे के बा का?",
                "पाइप केकर रही?",
                "Who brings the pipe?",
                "Do I have to bring my own pipe?",
                "Who will lay the pipe to my field?",
                "pipe kaun laega"],
    "money_back": [
                "पानी नहीं आया तो पैसा वापस मिलेगा क्या?",
                "अगर बादल आ गया तो पैसे लौटाओगे?",
                "पानि नै आयल तऽ पाइ घुरत?",
                "जँ पानि नै भेटल तऽ पाइ वापस हेतै?",
                "पानी ना आइल त पइसा लवटी?",
                "बादर हो गइल त पइसा वापस मिली का?",
                "Do I get my money back if no water comes?",
                "If the pump stops, will you return the money?",
                "paani nahi aaya to paisa wapas milega?"],
}
NOT_ASKED = ["बटाई का खेत है, पानी चाहिए", "पाइप फट गया है", "पाइप कितने इंच का है?", "मेरा बेटा बुक कर देगा", "हाँ भाई बुक करो", "my son is five years old"]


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


def say(farmer, text, opening=False):
    r = saathi.handle(f"home-{farmer}", farmer, text, channel="ivr", opening=opening)
    return r, r["reply_en"] or r["reply"]


def booking(farmer):
    with db.session() as s:
        return s.query(db.Booking).filter(db.Booking.farmer_id == farmer, db.Booking.day == state.get_state().day).one()


@pytest.mark.parametrize(("key", "text"), [(k, x) for k, xs in ASKED.items() for x in xs])
def test_it_is_answered_and_the_offer_stays(key, text):
    assert questions.heard(parse(text)) == key
    say("H01", "", opening=True)
    r, said = say("H01", text)
    assert said.startswith(i18n.T[key]["en"]) and r["pending"]["tool"] == "book_slot" and r["intent"] != "no"


@pytest.mark.parametrize("text", NOT_ASKED)
def test_other_sentences_keep_their_own_answer(text):
    assert questions.heard(parse(text)) is None


@pytest.mark.parametrize(("text", "who"), [("मेरे पति घर पर नहीं हैं, क्या मैं बुक कर सकती हूँ?", "wife"), ("ओ घर पर नै छथि, हम हुनकर बेटी छी", "daughter"), ("बाबूजी बाजार गइल बाड़न, हम बेटा हईं", "son"),
                                           ("क्या मैं बुक कर सकती हूँ?", "woman"), ("My husband is not home, may I book?", "wife"), ("How much is it?", None)])
def test_who_booked_is_kept_with_the_booking(text, who):
    say("H42", "", opening=True)
    say("H42", text)
    say("H42", "1")
    assert booking("H42").booked_by == who


def test_a_question_from_the_family_leads_to_the_offer():
    r, said = say("H42", "मेरे पति घर पर नहीं हैं, क्या मैं बुक कर सकती हूँ?")
    assert said.startswith("Yes, anybody of the family can book") and r["pending"]["tool"] == "book_slot" and "Shall I book it?" in said


def test_the_operator_can_note_who_booked():
    bid = tools.call("book_slot", {"farmer_id": "H42"}, tools.ToolContext(role="system"))["booking_id"]
    operator = tools.ToolContext(role="operator")
    tools.call("who_booked", {"booking_id": bid, "booked_by": "mother"}, operator)
    assert booking("H42").booked_by == "mother"
    tools.call("who_booked", {"booking_id": bid, "booked_by": None}, operator)
    assert booking("H42").booked_by is None
    with pytest.raises(Exception):  # noqa: B017 - a farmer does not write this list, and only the known words are kept
        tools.call("who_booked", {"booking_id": bid, "booked_by": "mother"}, tools.ToolContext(role="farmer", user_ref="H42"))
    with pytest.raises(Exception):  # noqa: B017
        tools.call("who_booked", {"booking_id": bid, "booked_by": "boss"}, operator)


def test_the_accounts_count_the_bookings_women_made():
    from sinchai_api.agents import hisaab

    ask = "How many bookings did women make?"
    before = hisaab.answer(ask)
    assert before["answer"].startswith("I cannot say yet: for none of the") and before["rows"][0][1] == 0
    say("H42", "", opening=True)
    say("H42", "My husband is not home, may I book?")
    say("H42", "1")
    after = hisaab.answer(ask)
    assert after["answer"].startswith("Women made 1 of the 1 booking for which it is noted who booked.") and after["rows"][0][:2] == [1, 1]
    assert after["rows"][0][2] == before["rows"][0][2] + 1
    assert "1 औरतों ने" in hisaab.answer("औरतों ने कितनी बुकिंग की?")["answer"]
    assert hisaab.answer("How much did women with red shirts book?")["sql"] is None


def test_the_accounts_say_who_still_owes_after_the_harvest():
    from sinchai_api.agents import hisaab

    ask = "Who still owes after the harvest?"
    assert "Nobody owes money after the harvest" in hisaab.answer(ask)["answer"]
    with db.session() as s:
        c = s.query(db.Credit).filter(db.Credit.farmer_id == "H02").order_by(db.Credit.id.desc()).first()
        paid, c.paid_on = c.paid_on, None
        s.commit()
        try:
            said = hisaab.answer(ask)
            assert said["rows"][0][0] == "H02" and "are still owed after the harvest: H02 Rs" in said["answer"]
            assert "H02" in hisaab.answer("फसल के बाद किसका पैसा बाकी है?")["answer"]
        finally:
            c.paid_on = paid
            s.commit()


# ---------------------------------------------------------------- every sentence that is read out

WRONG = re.compile(r",\s*,|  |None|[{}]|\s[,.।?]|\.\.|।\s*।|\bnan\b")


def test_every_fixed_sentence_is_clean_and_there_in_four_languages():
    for key, lines in i18n.T.items():
        assert set(lines) == {"hi", "mai", "bho", "en"}, key
        for lang, line in lines.items():
            assert not WRONG.search(re.sub(r"{\w+}", "x", line)), (key, lang)
        holes = {frozenset(re.findall(r"{(\w+)}", line)) - {"tariff"} for line in lines.values()}
        assert len(holes) == 1, (key, holes)


def test_a_hundred_generated_replies_are_clean(village):
    said = ["", "पानी चाहिए", "कितना लगेगा?", "क्यों नहीं? दूसरों को तो दे रहे हो", "काल्हि भेटत?", "काहे महंगा बा?", "Is an electric pump cheaper?", "1", "हमर बुकिंग", "my balance", "पानी पूरा नहीं आया", "हम बेमार बानी, हमार तबीयत खराब बा"]
    farmers = ["H01", "H20", "H31", "P2H08", "P2H28", "P3H01", "P3H08", "H02", "H21", "H00", "H11"]
    replies = []
    for f in farmers:
        for k, x in enumerate(said):
            r, en = say(f, x, opening=k == 0)
            replies += [(f, x, r["reply"]), (f, x, en)]
    assert len(replies) >= 200
    dirty = [x for x in replies if not x[2].strip() or WRONG.search(x[2])]
    assert not dirty, dirty[:5]


def test_the_days_of_a_long_job_read_well():
    r, _ = say("H31", "", opening=True)
    _, said = say("H31", "1")
    assert re.search(r"30 hours, so about 4 days, about Rs 3600, paid to", said), said
