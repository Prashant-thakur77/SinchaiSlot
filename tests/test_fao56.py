import numpy as np
import pandas as pd
import pytest
from sinchai_planner import fao56


def test_et0_matches_fao56_example_18():
    # FAO-56 Example 18 (Brussels, 6 July): tmax 21.5, tmin 12.3, RHmean derived,
    # u2 2.078 m/s, Rs 22.07 MJ/m2/day, lat 50.80 N, elevation 100 m -> ET0 = 3.9 mm/day.
    # The example gives ea = 1.409 kPa; with es = 1.997 kPa that is RHmean ~= 70.6 %.
    et0 = fao56.et0_penman_monteith(
        np.array([21.5]), np.array([12.3]), np.array([70.6]), np.array([2.078]),
        np.array([22.07]), np.array([187]), 50.80, 100.0,
    )
    assert et0[0] == pytest.approx(3.9, abs=0.15)


def test_extraterrestrial_radiation_example_8():
    # FAO-56 Example 8: 20 S on 3 September (doy 246) -> Ra = 32.2 MJ/m2/day.
    ra = fao56.extraterrestrial_radiation(-20.0, np.array([246]))
    assert ra[0] == pytest.approx(32.2, abs=0.2)


def test_kc_curve_shape():
    w = fao56.CROPS["wheat"]
    assert w.kc(0) == w.kc_ini
    i, d, m, _ = w.stages
    assert w.kc(i + d + 1) == w.kc_mid
    assert w.kc(w.length - 1) < w.kc_mid
    assert w.kc(w.length + 5) == 0.0


def _dry_daily(start: str, days: int, et0: float = 4.0) -> pd.DataFrame:
    idx = pd.date_range(start, periods=days, freq="D")
    return pd.DataFrame({"et0": et0, "rain_mm": 0.0}, index=idx)


def test_wheat_needs_several_irrigations_when_dry():
    daily = _dry_daily("2023-11-01", 200, et0=3.0)
    ev = fao56.simulate_plot(fao56.CROPS["wheat"], daily, 2023)
    assert 3 <= len(ev) <= 10
    taw = fao56.TAW_MM_PER_M * fao56.CROPS["wheat"].root_depth_m
    assert all(0 < e.net_mm <= taw for e in ev)


def test_rain_reduces_irrigation():
    dry = _dry_daily("2023-11-01", 200, et0=3.0)
    wet = dry.copy()
    wet["rain_mm"] = 3.0
    w = fao56.CROPS["wheat"]
    assert len(fao56.simulate_plot(w, wet, 2023)) < len(fao56.simulate_plot(w, dry, 2023))


def test_awd_saves_water_on_paddy():
    daily = _dry_daily("2023-06-20", 180, et0=4.0)
    p = fao56.CROPS["paddy"]
    cf = sum(e.net_mm for e in fao56.simulate_plot(p, daily, 2023, awd=False))
    awd = sum(e.net_mm for e in fao56.simulate_plot(p, daily, 2023, awd=True))
    assert awd < cf


def test_gross_m3():
    assert fao56.gross_m3(50, 0.2, 0.5) == pytest.approx(200.0)


# ---- a buyer's waterings ----

@pytest.fixture(scope="module")
def weather():
    from sinchai_sim import data
    return data.daily_weather()


def _buyer(crop: str, daily, year: int, every: bool = False):
    from sinchai_sim.village import habit
    return fao56.simulate_plot(fao56.CROPS[crop], daily, year, habit=habit(every), efficiency=0.65)


@pytest.mark.parametrize("crop", list(fao56.CROPS))
@pytest.mark.parametrize("year", [2018, 2022, 2023, 2024])
def test_no_watering_is_deeper_than_the_soil_lacks(crop, year, weather):
    c, events = fao56.CROPS[crop], _buyer(crop, weather, year, every=True)
    for e in events:
        das = (e.day - c.sowing_date(year)).days
        room = fao56.PADDY_POND_TARGET_MM + 300 if c.is_paddy else fao56.TAW_MM_PER_M * fao56.root_depth(c, das)
        assert 0 < e.net_mm <= min(room, 65 * 0.65) + 1e-6
    # and all of them together no more than the crop and the ground took, less the rain, plus what the soil held at sowing
    if not c.is_paddy:
        season = weather.loc[pd.Timestamp(c.sowing_date(year)):].iloc[: c.length]
        used = sum(c.kc(i) * x for i, x in enumerate(season["et0"].to_numpy()))
        assert sum(e.net_mm for e in events) <= used + 0.3 * fao56.TAW_MM_PER_M * c.root_depth_m


def test_wheat_gets_its_first_watering_when_the_crown_roots_form(weather):
    for year in (2018, 2022, 2023, 2024):
        first = _buyer("wheat", weather, year)[0]
        assert (first.day - fao56.CROPS["wheat"].sowing_date(year)).days == 21


@pytest.mark.parametrize("crop,most", [("potato", 4), ("maize", 4), ("veg_summer", 6)])
def test_the_waterings_somebody_buys_are_spread_over_the_season(crop, most, weather):
    every, bought = _buyer(crop, weather, 2023, every=True), _buyer(crop, weather, 2023)
    assert len(bought) <= most
    if len(every) > most:  # not the first few and then nothing
        span = (every[-1].day - every[0].day).days
        assert (bought[-1].day - bought[0].day).days >= 0.5 * span


def test_a_seedling_has_short_roots_and_a_grown_crop_all_of_them():
    w = fao56.CROPS["wheat"]
    assert fao56.root_depth(w, -1) == fao56.SEED_ROOT_M
    assert fao56.root_depth(w, w.stages[0] + w.stages[1]) == fao56.root_depth(w, 200) == w.root_depth_m


def test_the_live_village_and_the_comparison_water_by_the_same_rule(weather, monkeypatch):
    """Both must go through the one soil-water code with a buyer's habit; an old copy of the rule once told another story."""
    from datetime import date

    from sinchai_sim import field, village
    asked = []
    real = fao56.simulate_plot
    monkeypatch.setattr(fao56, "simulate_plot", lambda *a, **k: asked.append(k["habit"]) or real(*a, **k))
    field._SEASONS.clear()
    span = (date(2024, 2, 1), date(2024, 3, 15))
    village.demand_trace(village.make_village(1), weather, *span)
    live = len(asked)
    field.field_demand(field.field_village(0, (2023, 2024)), weather, *span, share=0.3)
    assert 0 < live < len(asked)
    assert {(h.depth_mm, h.patience, tuple(h.first_day.items())) for h in asked} == {(65, asked[0].patience, (("wheat", 21),))}
