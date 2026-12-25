"""Too little water, the wrong field, abuse, silence: it is written down, a person rings back, and a longer sentence is no "no"."""

import pytest
from sinchai_api import db, state, tools
from sinchai_api.agents import runtime, saathi

from evals import bad_day

ME = bad_day.FARMER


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
def client():
    from fastapi.testclient import TestClient
    from sinchai_api.main import app

    return TestClient(app)


def say(farmer, text, opening=False):
    r = saathi.handle(f"bad-{farmer}", farmer, text, channel="ivr", opening=opening)
    return r, r["reply_en"] or r["reply"]


def issues(farmer):
    with db.session() as s:
        return s.query(db.Issue).filter(db.Issue.farmer_id == farmer).order_by(db.Issue.id).all()


@pytest.mark.parametrize("name", bad_day.SETS)
def test_nothing_is_booked_nobody_is_brushed_off_and_no_complaint_is_lost(name):
    now = bad_day.score(name)
    assert now["booked"] == 0 and now["brushed_off"] == 0
    assert now["right"] >= 0.95 * now["sentences"], now["missed"]


SHORT = ["पानी पूरा नहीं आया", "मेरा खेत पूरा नहीं भरा, पैसा पूरा लिया", "खेत आधे भरल, पाइ पूरा लेलहुँ", "हमार खेत पूरा ना भरल", "My field is not full", "I paid the full money and the water did not all come"]


@pytest.mark.parametrize("text", SHORT)
def test_the_evening_after_a_paid_run_the_complaint_is_written_down(village, client, text):
    village.advance(12 * 60)  # H21's water ran this morning and the meter counted all of it
    r, said = say("H21", text)
    i = issues("H21")[0]
    assert (i.kind, i.booking_id, i.note) == ("short_water", "B0224001", text) and r["intent"] != "no"
    assert f"complaint number {i.id}" in said and "The meter counted the water for all your 4 kattha" in said and "Sunita will phone you" in said
    for where in ("/api/issues", "/api/issues?owner=1"):  # the operator and the owner both see it
        seen = client.get(where).json()[0]
        assert seen["note"] == text and seen["booking_id"] == "B0224001" and seen["farmer"], where


def test_the_farmer_hears_what_the_meter_counted():
    bid = bad_day.water_was_paid_for()
    assert "for all your 6 kattha" in say(ME, SHORT[0])[1]
    with db.session() as s:
        b = s.get(db.Booking, bid)
        b.m3_delivered, b.status = b.m3_requested / 2, "paid"
        s.commit()
    assert "for 3 of your 6 kattha. The rest is owed to you" in say(ME, SHORT[0])[1]
    with db.session() as s:
        s.get(db.Booking, bid).m3_delivered = 0.0
        s.commit()
    assert "your water has not started yet. Your time: today" in say(ME, SHORT[0])[1]


def test_a_watering_of_last_week_is_found_in_the_receipts():
    w = tools.last_water("H02")
    assert w["day"] < "2024-02-24" and w["came_kattha"] == w["kattha"] > 5
    say("H02", "पानी पूरा नहीं आया")
    assert issues("H02")[0].booking_id == w["booking_id"]


def test_a_plain_no_to_an_open_question_stays_a_no(village):
    for no in ("नहीं", "नै", "ना", "2", "नहीं चाहिए", "no thank you", "नहीं भाई, कल देखेंगे"):
        runtime.SESSIONS.clear()
        say(ME, "", opening=True)
        r, said = say(ME, no)
        assert r["pending"] is None and "nothing booked" in said and not issues(ME), no


@pytest.mark.parametrize("text", ["मेरे ससुर यह सब नहीं समझते", "हमर घरक लोक ई सब नै बुझैत अछि", "ई बात हमरा तनिको ना बुझाइल", "The boy did not tell us about this thing"])
def test_a_longer_sentence_with_a_not_in_it_goes_to_a_person_and_the_offer_stays(text):
    say(ME, "", opening=True)
    r, _ = say(ME, text)
    assert r["pending"]["tool"] == "book_slot" and r["intent"] != "no" and text in issues(ME)[0].note


@pytest.mark.parametrize("text", ["पानी पूरा आ गया, धन्यवाद", "अगली बार पानी कब मिलेगा?", "मेरी बुकिंग बताइए", "मेरा हिसाब बताओ", "मुझे दूसरे खेत में पानी चाहिए", "Can I get water again next week?",
                                  "अगर पानी नहीं आया तो पैसा वापस मिलेगा?", "पानि नै आयल तऽ पाइ घुरत?", "बिजली नहीं है"])
def test_not_everything_after_a_watering_is_a_complaint(text):
    bad_day.water_was_paid_for()
    say(ME, text)
    assert not [i for i in issues(ME) if i.kind == "short_water"]


def test_a_stranger_books_nothing():
    say(ME, "", opening=True)
    r, _ = say(ME, "गलत नंबर है")
    assert r["pending"] is None
    assert say(ME, "नहीं")[0]["pending"] is None


def test_silence_is_asked_again_and_then_a_person_rings():
    say(ME, "", opening=True)
    for _ in range(2):
        r, said = say(ME, "")
        assert said.startswith("I will say it again.") and r["pending"]
    r, said = say(ME, "")
    assert r["pending"] is None and "Sunita will call you back" in said and issues(ME)[0].note.endswith("silence")


def test_a_smoking_motor_is_dangerous():
    assert say(ME, "मोटर से धुआँ निकल रहा है")[1].startswith("Keep away from the motor and the wires.")
    assert issues(ME)[0].kind == "machine"


@pytest.mark.parametrize("text", ["मुझे पानी चाहिए", "हमर खेत लेल पानि लिखि दिअ", "are sunat bani, patwan ke baad gehu piyar hot ba", "Why is my wheat turning yellow after the water?"])
def test_who_rings_again_after_a_watering_is_asked_whether_it_all_came(text):
    """Never only "your field has enough": the meter counts what left the pump, and not what reached the field."""
    for key, heard in (("1", "I have written it down, complaint number"), ("2", "Good to hear.")):
        runtime.SESSIONS.clear()
        state.reset_state()
        with db.session() as s:
            s.query(db.Issue).delete()
            s.query(db.Booking).filter(db.Booking.farmer_id == ME).delete()
            s.commit()
        bid = bad_day.water_was_paid_for()
        r, said = say(ME, text)
        assert "for all your 6 kattha" in said and "Is a part of the field still dry?" in said and r["pending"]["tool"] == "report_issue" and not issues(ME)
        assert heard in say(ME, key)[1]
        assert [(i.kind, i.booking_id, i.note) for i in issues(ME)] == ([("short_water", bid, text)] if key == "1" else [])


def test_the_missed_call_after_a_watering_is_asked_the_same():
    bad_day.water_was_paid_for()
    assert "Is a part of the field still dry?" in say(ME, "", opening=True)[1]
    say(ME, "1")
    assert issues(ME)[0].kind == "short_water" and "<" not in issues(ME)[0].note


@pytest.mark.parametrize("text,answer", [
    ("कोई शिकायत नहीं, खेत लबालब भर गया", "Good to hear."), ("No complaint, water reached till the last corner and the field is full", "Good to hear."),
    ("खेत भर गइल, कवनो दिक्कत नइखे", "Good to hear."), ("कल नकद पैसा दिया था, चढ़ गया कि नहीं?", "You owe Rs 0"), ("This meter, how does it count the water?", "The meter in the pipe counts the water"),
    ("When is my next turn?", "enough soil moisture"), ("नहीं, अभी नहीं चाहिए", "nothing booked"), ("पाँच कट्ठा का कितना लगेगा?", "Rs 47 a kattha")])
def test_words_that_sound_like_a_complaint_get_their_own_answer(text, answer):
    bad_day.water_was_paid_for()
    assert answer in say(ME, text)[1] and not issues(ME)


def test_a_time_that_never_moved_has_no_earlier_time():
    say(ME, "", opening=True)
    say(ME, "1")
    said = say(ME, "मेरा समय क्यों बदला?")[1]
    assert said.startswith("You got this time at") and "- " not in said
