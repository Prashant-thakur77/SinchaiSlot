"""Today's real sky: the numbers hold together, and nothing the weather services do can hurt a page."""

import json
import threading
import time

import numpy as np
import pandas as pd
import pytest
from sinchai_planner import today as T

MODEL = json.loads(T.MODEL.read_text())
SERVICES = ("sun_a", "sun_b", "sun_c")


def hours(days=3, share=(1.0, 0.9, 0.8), start="2026-11-20"):
    index = pd.date_range(start, periods=24 * days, freq="h", tz="Asia/Kolkata")
    clear = T._clear(index)
    df = pd.DataFrame({s: clear * k for s, k in zip(SERVICES, share, strict=True)}, index=index)
    return df.assign(temp_c=24.0)


def test_more_sun_is_more_water_and_a_clear_day_is_the_most():
    dim, bright = T.hours_to_days(hours(share=(0.3,) * 3)), T.hours_to_days(hours(share=(0.9,) * 3))
    assert (dim["sun_a"] < bright["sun_a"]).all() and (bright["sun_a"] < bright["clear"]).all()


def test_low_middle_high_are_in_order_even_for_a_black_sky():
    for share in ((0, 0, 0), (1, 0.1, 0.5), (1.1, 1.1, 1.1)):
        p = T.predict(T.hours_to_days(hours(share=share)), MODEL["lines"])
        assert (p["low"] <= p["mid"]).all() and (p["mid"] <= p["high"]).all() and (p["low"] >= 0).all()


def test_an_impossible_reading_is_unknown_and_a_day_with_holes_is_not_judged():
    h = hours()
    h["seen"] = h["sun_a"] * 0.7
    h.iloc[12, h.columns.get_loc("seen")] = 7282.5  # really came from the satellite service, January 2025
    h.iloc[24 + 9 : 24 + 14, h.columns.get_loc("seen")] = np.nan
    d = T.hours_to_days(h)
    whole = T.hours_to_days(h.assign(seen=h["sun_a"] * 0.7))["seen"]
    assert d["seen"].iloc[0] == pytest.approx(whole.iloc[0], rel=0.12)
    assert np.isnan(d["seen"].iloc[1]) and d["seen"].iloc[2] == pytest.approx(whole.iloc[2])


def test_one_silent_service_is_fine_and_two_are_an_error():
    past = hours(days=5)
    past["seen"] = past["sun_a"] * 0.8
    one = hours(days=1).assign(sun_a=np.nan)
    out = T.report(past, one, MODEL)
    json.dumps(out, allow_nan=False)
    assert out["days_known"] == 5 and 0 < out["water"]["low"] <= out["water"]["high"]
    with pytest.raises(ValueError):
        T.report(past, one.assign(sun_b=np.nan), MODEL)


def test_the_fit_was_tested_on_days_it_had_not_seen():
    assert MODEL["test"]["from"] > MODEL["fitted_on"]["to"]
    assert MODEL["test"]["at_least_low"] > 0.85 and MODEL["test"]["off_by_m3"] < MODEL["test"]["yesterday_off_by_m3"]


@pytest.fixture()
def sky(monkeypatch):
    from sinchai_api import sky as s
    from sinchai_api.settings import settings

    monkeypatch.setattr(settings(), "live_sky", True)
    monkeypatch.setattr(s, "_last", None)
    monkeypatch.setattr(s, "_next_try", 0.0)
    monkeypatch.setattr(s, "_worker", None)
    return s


def test_nobody_waits_for_a_slow_weather_service(sky, monkeypatch):
    calls, go = [], threading.Event()

    def slow():
        calls.append(1)
        go.wait(5)
        return {"date": "2026-12-25", "as_of": "now"}

    monkeypatch.setattr(sky, "fetch", slow)
    t0 = time.monotonic()
    answers = [sky.latest() for _ in range(50)]
    assert time.monotonic() - t0 < 1 and all(a["date"] for a in answers) and len(calls) == 1
    go.set()
    sky._worker.join(5)
    assert sky.latest()["date"] == "2026-12-25" and len(calls) == 1, "a fresh answer is kept, not asked for again"


def test_a_dead_weather_service_leaves_the_last_answer(sky, monkeypatch):
    def dead():
        raise OSError("no route to host")

    monkeypatch.setattr(sky, "fetch", dead)
    before = sky.latest()
    sky._worker.join(5)
    assert sky.latest() == before and before["days"]


def test_the_page_gets_a_plain_answer_when_there_is_nothing_at_all(sky, monkeypatch, tmp_path, seeded):
    from fastapi.testclient import TestClient
    from sinchai_api.main import app

    monkeypatch.setattr(sky, "COPY", tmp_path / "missing.json")
    monkeypatch.setattr(sky, "fetch", lambda: 1 / 0)
    with TestClient(app) as c:
        r = c.get("/api/today")
        assert r.status_code == 404 and "try again" in r.json()["detail"]
        monkeypatch.setattr(sky, "COPY", T.SNAP / "today_last.json")
        assert c.get("/api/today").json()["water"]["mid"] > 0
