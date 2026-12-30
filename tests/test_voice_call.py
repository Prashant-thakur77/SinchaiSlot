"""The missed call with a real voice: Saathi is heard, the farmer's voice becomes an answer, and the yes stays as strict as before."""

import base64
import json

import pytest
from fake_sarvam import KEY, FakeSarvam, tone
from fastapi.testclient import TestClient
from sinchai_speech.sarvam import Sarvam, SpeechError, for_voice

OP = {"Authorization": "Bearer dev-operator-token"}


@pytest.fixture
def cloud():
    fake = FakeSarvam()
    yield fake
    fake.server.shutdown()


@pytest.fixture
def client(seeded, cloud, tmp_path, monkeypatch):
    from sinchai_api import main

    monkeypatch.setattr(main, "VOICE", Sarvam(KEY, keep_in=tmp_path, base_url=cloud.url))
    with TestClient(main.app) as c:
        c.post("/api/demo/reset", headers=OP)
        yield c


def ring(client, farmer="H01"):
    return client.post("/api/channels/ivr/missed_call", json={"farmer_id": farmer}).json()


def hear(client, call, mime="audio/webm;codecs=opus"):
    return client.post("/api/channels/ivr/hear", json={"session_id": call["session_id"], "audio_b64": base64.b64encode(tone()).decode(), "mime": mime})


def test_a_farmer_books_with_the_voice_alone(client, cloud):
    call = ring(client)
    line = len(call["transcript"]) - 1
    sound = client.get(f"/api/channels/ivr/{call['session_id']}/voice/{line}")
    assert sound.status_code == 200 and sound.content[:4] == b"RIFF"
    assert cloud.spoken[0]["language_code"] == "hi-IN" and "कट्ठा" in cloud.spoken[0]["text"]  # Ramesh speaks Maithili, a Hindi voice reads it
    cloud.answers = ["हँ, बुक करू।"]
    r = hear(client, call).json()
    assert r["heard"] == "हँ, बुक करू।" and r["closed"]
    assert any(c["tool"] == "book_slot" and c["confirmed"] for c in r["tool_calls"])
    assert len(client.get("/api/farmers/H01").json()["bookings"]) == 1
    assert (cloud.heard[0]["language_code"], cloud.heard[0]["mime"], cloud.heard[0]["name"]) == ("mai-IN", "audio/webm", "answer.webm")
    assert cloud.heard[0]["audio"] == tone() and "keyterms" not in cloud.heard[0]  # no word is whispered to the recogniser


def test_half_heard_words_book_nothing(client, cloud):
    for said in ("हम सोचब", "एक।", "काल्हि देखब", "के बाजि रहल छी?"):
        call = ring(client)
        cloud.answers = [said]
        r = hear(client, call).json()
        assert not any(c["tool"] == "book_slot" and c["confirmed"] for c in r["tool_calls"]), said
    assert client.get("/api/farmers/H01").json()["bookings"] == []


def test_silence_is_no_answer_and_takes_no_turn(client, cloud):
    call = ring(client)
    for nothing in ("", " ", "।", "..."):
        cloud.answers = [nothing]
        r = hear(client, call).json()
        assert r["heard"] == "" and len(r["transcript"]) == len(call["transcript"])
    cloud.answers = ["हँ"]
    assert hear(client, call).json()["closed"]


def test_what_was_said_once_is_not_paid_for_twice(client, cloud):
    call = ring(client)
    path = f"/api/channels/ivr/{call['session_id']}/voice/{len(call['transcript']) - 1}"
    assert client.get(path).content == client.get(path).content
    assert len(cloud.spoken) == 1
    cloud.server.shutdown()
    assert client.get(path).status_code == 200, "a rehearsed line is there without the network"


def test_the_stand_in_never_leaves_its_beeps_for_the_real_voice(cloud, tmp_path):
    Sarvam(KEY, keep_in=tmp_path, base_url=cloud.url).speak("हाँ")
    assert not Sarvam(KEY, keep_in=tmp_path)._kept(json.loads(json.dumps(cloud.spoken[0]))).exists()


def test_only_lines_of_saathi_are_spoken(client, cloud):
    call = ring(client)
    for turn in (0, 99, -1):  # the note that a call came in, and lines that are not there
        assert client.get(f"/api/channels/ivr/{call['session_id']}/voice/{turn}").status_code == 404
    assert client.get("/api/channels/ivr/ivr-unknown/voice/0").status_code == 404
    assert client.get("/api/channels/callbacks/voice?farmer_id=H01&at=10:00").status_code == 404
    assert cloud.spoken == []


def test_a_call_that_is_over_is_not_sent_to_the_recogniser(client, cloud):
    call = ring(client)
    client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "2"})
    r = hear(client, call)
    assert r.status_code == 200 and r.json()["closed"] and cloud.heard == []


def test_the_call_about_the_cloud_can_be_heard(client, cloud):
    call = ring(client)
    client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"})
    b = client.get("/api/farmers/H01").json()["bookings"][0]
    client.post("/api/tools/record_payment", json={"args": {"booking_id": b["id"], "method": "upi", "farmer_id": "H01"}, "confirm": True}, headers=OP)
    client.post("/api/demo/run_to", json={"hhmm": "11:40"}, headers=OP)
    news = [c for c in client.get("/api/state").json()["callbacks"] if c["farmer_id"] == "H01"][-1]
    assert client.get("/api/channels/callbacks/voice", params={"farmer_id": "H01", "at": news["at"]}).status_code == 200
    assert "मेघक" in cloud.spoken[-1]["text"]


@pytest.mark.parametrize("codes, says", [([403], "SARVAM_API_KEY"), ([402], "credits"), ([500, 500], "could not")])
def test_a_service_that_refuses_says_why_and_the_keys_still_book(client, cloud, codes, says):
    call = ring(client)
    cloud.fail = codes
    r = hear(client, call)
    assert r.status_code == 503 and says in r.json()["detail"] and KEY not in r.text
    assert says in client.get("/api/voice").json()["trouble"]
    assert client.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "dtmf": "1"}).json()["closed"]


def test_a_busy_service_is_asked_once_more(client, cloud):
    cloud.fail, cloud.answers = [429], ["नै"]
    r = hear(client, ring(client)).json()
    assert r["heard"] == "नै" and r["intent"] == "no" and client.get("/api/voice").json()["trouble"] is None


def test_odd_recordings_are_refused_in_a_sentence(client, cloud):
    call = ring(client)
    for body in ({"audio_b64": "not base64!"}, {"audio_b64": ""}, {"audio_b64": "AAAA", "mime": "text/html"}, {"audio_b64": "A" * 3_000_000}):
        assert client.post("/api/channels/ivr/hear", json={"session_id": call["session_id"], **body}).status_code in (400, 422)
    assert cloud.heard == []


def test_without_a_key_the_call_stays_in_writing(seeded, monkeypatch):
    from sinchai_api import main

    monkeypatch.setattr(main, "VOICE", None)
    with TestClient(main.app) as c:
        assert c.get("/api/voice").json()["on"] is False
        call = ring(c)
        assert c.get(f"/api/channels/ivr/{call['session_id']}/voice/1").status_code == 503


def test_a_bhojpuri_yes_counts_as_the_hindi_recogniser_writes_it():
    from sinchai_api.agents.consent import consent

    assert consent("हाँ, बुक कर दें।", "book_slot") == "yes"
    for no_yes in ("कल कर दें", "बुक मत कर दें", "पहले पैसा दें?", "क्या बुक कर दें?", "सोच के बता दें"):
        assert consent(no_yes, "book_slot") != "yes", no_yes


def test_numbers_are_read_as_people_say_them():
    assert for_voice("Booking B0224001, today 11:30 to 15:00, Rs 284.", "en") == "Booking B 0 2 2 4 0 0 1, today 11:30 am to 3 pm, 284 rupees."
    assert for_voice("moved from 11:30-15:00", "en") == "moved from 11:30 am to 3 pm"
    assert for_voice("कोड 482913057, दाम 284 टाका", "mai") == "कोड 4 8 2 9 1 3 0 5 7, दाम 284 टाका"


def test_an_unreachable_service_is_said_plainly():
    with pytest.raises(SpeechError, match="internet"):
        Sarvam(KEY, base_url="http://127.0.0.1:9").speak("हाँ")
