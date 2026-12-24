"""How much of the field: people say "five kattha", not "5 kattha". A yes afterwards must never buy more than was asked for."""

import pytest
from sinchai_api.agents.nlu import amount, detect_language, parse
from sinchai_schemas import constants as C

HOME = "H01"


@pytest.mark.parametrize(("text", "kattha"), [
    ("पाँच कट्ठा", 5), ("5 कट्ठा", 5), ("५ कट्ठा", 5), ("खाली पाँच कट्ठा पटावे के बा", 5), ("हमरा पाँच कट्ठा पटेबाक अछि", 5), ("five kattha", 5), ("paanch kattha", 5),
    ("only five kattha please", 5), ("डेढ़ कट्ठा", 2), ("साढ़े तीन कट्ठा", 4), ("dhai kattha", 3), ("5.4 kattha", 5), ("दस कट्ठे में", 10), ("एगारह कट्ठाक", 11),
    ("एक बीघा", 20), ("do bigha", 40), ("5 kattha 10 dhur", 6), ("कर दो 5 कट्ठा", 5), ("book kar do paanch kattha", 5), ("नहीं, पाँच कट्ठा", 5),
    ("5 kattha nahi, 10 kattha", 10), ("पाँच नहीं दस कट्ठा", 10), ("मेरा एक 5 कट्ठा का खेत", 5), ("पाँच गो कट्ठा", 5), ("पच्चीस कट्ठा", 25),
    ("My field is 13 kattha, not 6", 13), ("not 5 kattha, 10 kattha", 10)])
def test_an_amount_is_heard_in_words_and_in_figures(text, kattha):
    assert amount(text) == (kattha, None, False), text


def test_an_acre_is_counted_in_kattha():
    assert amount("one acre")[0] == int(0.404686 * C.get("katha_per_ha") + 0.5)


@pytest.mark.parametrize("text", ["0 kattha", "give me 0 kattha", "शून्य कट्ठा", "minus 5 kattha", "-5 kattha", "पाँच छह कट्ठा", "3-5 kattha", "5 से 6 कट्ठा 7 कट्ठा", "आधा कट्ठा", "half a kattha", "10 dhur"])
def test_an_amount_that_cannot_be_used_is_asked_for_again(text):
    assert amount(text) == (None, None, True), text


@pytest.mark.parametrize("text", ["half the field", "आधा खेत", "आधे खेत में पानी", "खेत के आधा", "adha khet", "half of my field"])
def test_half_the_field(text):
    assert amount(text) == (None, 0.5, False), text


@pytest.mark.parametrize("text", ["हाँ", "कट्ठा के कितना", "per kattha rate", "आधे दाम में दो", "पाँच बजे", "खेत का आधा दाम", "3 घंटा", "एक कट्ठा का कितना लगेगा"])
def test_no_amount_where_none_was_said(text):
    p = parse(text)
    assert (p.kattha, p.share, p.which_amount) == (None, None, False), text


@pytest.mark.parametrize(("text", "intent"), [
    ("हँ बाकी पइसा ना देब", {"no", "yes", "unknown"}), ("मेरा बाकी कितना है", {"balance"}), ("baki batao", {"balance"}), ("हमर कतेक बाकी अछि", {"balance"}),
    ("गेहूँ का भाव क्या है आज", {"advice"}), ("what is the price of wheat today", {"advice"}), ("गेहूँ का दाम कितना लगेगा", {"price"}), ("पानी का दाम", {"price"}),
    ("पाइप कितने इंच का है?", {"unknown"}), ("how deep is the well?", {"unknown", "price"}), ("can I pay in rice?", {"unknown"}), ("धान में दे दूँ पेमेंट?", {"unknown"}), ("how do I pay?", {"pay"})])
def test_a_word_with_two_meanings_is_read_from_its_neighbours(text, intent):
    assert parse(text).intent in intent, (text, parse(text).intent)


def test_one_yes_does_not_change_the_language_of_a_call():
    for own in ("bho", "hi", "mai"):
        assert detect_language("हँ बाकिर काल्ह", own) == own
        assert detect_language("हँ", own) == own


# ---- The same in a call ----
@pytest.fixture()
def say(seeded):
    from sinchai_api import state
    from sinchai_api.agents import runtime, saathi
    from sinchai_api.seed import restore_snapshot

    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()

    def turn(text, opening=False, call="amount"):
        return saathi.handle(call, HOME, text, channel="eval", opening=opening)

    yield turn
    restore_snapshot()
    state.reset_state()


def offered():
    from sinchai_api.agents import runtime

    return next(x for k, x in runtime.SESSIONS.items() if "amount" in str(k)).pending.summary


@pytest.mark.parametrize("text", ["पाँच कट्ठा", "five kattha", "खाली पाँच कट्ठा पटावे के बा", "हमरा पाँच कट्ठा पटेबाक अछि", "हाँ पाँच कट्ठा"])
def test_who_asks_for_five_kattha_buys_five(say, text):
    whole = say("", opening=True) and offered()
    assert whole["kattha"] > 5
    out = say(text)
    assert offered()["kattha"] == 5 and "5" in out["reply"]
    assert offered()["price_rs"] == pytest.approx(whole["price_rs"] * 5 / whole["kattha"], rel=0.1)
    price = offered()["price_rs"]
    assert say("हाँ")["intent"] == "yes"
    from sinchai_api import db
    with db.session() as s:
        assert s.query(db.Booking).filter(db.Booking.farmer_id == HOME).order_by(db.Booking.id.desc()).first().price_rs == pytest.approx(price, abs=1)


@pytest.mark.parametrize("text", ["give me 0 kattha", "minus 5 kattha", "पाँच छह कट्ठा"])
def test_a_yes_after_an_amount_we_did_not_get_books_nothing(say, text):
    say("", opening=True)
    out = say(text)
    assert out["pending"] is None and "कट्ठ" in out["reply"] + "कट्ठ" * ("kattha" in out["reply"])
    out = say("हाँ")
    assert out["pending"]["tool"] == "book_slot", "the whole field is read out first"


def test_every_repeated_question_names_the_size_of_the_field(say):
    say("", opening=True)
    k = offered()["kattha"]
    for text in ("मोर बोले आकाश", "पहले पैसा क्यों दें?", "how many inches is the pipe?"):
        out = say(text)
        assert out["pending"] and f"{k} " in out["reply"], (text, out["reply"])


def test_an_empty_field_is_called_empty(seeded):
    from sinchai_api import db
    from sinchai_api.agents import saathi

    with db.session() as s:
        fid = next(p.farmer_id for p in s.query(db.Plot).filter(db.Plot.crop == "fallow") if s.query(db.Plot).filter(db.Plot.farmer_id == p.farmer_id).count() == 1)
        s.get(db.Farmer, fid).language = "en"
        s.commit()
    assert "nothing is sown" in saathi.handle("empty", fid, "", channel="eval", opening=True)["reply"]
