from datetime import date

import pytest
from sinchai_jal.budget import DryRunGuard, WaterBudget, awd_irrigate, season_of


def test_budget_from_constants():
    b = WaterBudget.for_cluster()
    # 234 mm over 18 ha = 42,120 m3
    assert b.annual_m3 == pytest.approx(42_120)


def test_budget_never_exceeded():
    b = WaterBudget(annual_m3=1000)
    d = date(2024, 12, 1)
    cap = b.season_cap("rabi")
    b.record(d, cap - 1)
    with pytest.raises(ValueError):
        b.record(d, 5)
    assert b.remaining(d) == pytest.approx(1)


def test_alert_at_80_percent():
    b = WaterBudget(annual_m3=1000)
    d = date(2024, 4, 1)
    b.record(d, 0.81 * b.season_cap("zaid"))
    assert len(b.alerts) == 1 and b.alerts[0].scope == "zaid"
    b.record(d, 1)
    assert len(b.alerts) == 1


def test_category_scales_budget():
    assert WaterBudget.for_cluster(category="Critical").annual_m3 < WaterBudget.for_cluster(category="Safe").annual_m3


def test_solar_water_may_replace_last_years_water_but_not_come_on_top():
    ground = WaterBudget.for_cluster(10.0, "Safe")
    more, less = {"rabi": 20_000.0, "zaid": 5_000.0, "kharif": 0.0}, {"rabi": 100.0, "zaid": 100.0, "kharif": 100.0}
    safe = WaterBudget.for_cluster(10.0, "Safe", drawn_before=more)
    assert safe.season_cap("rabi") == pytest.approx(20_000)  # those fields drew this much with diesel pumps already
    assert safe.season_cap("zaid") == pytest.approx(ground.season_cap("zaid"))  # and here the ground can give more
    assert WaterBudget.for_cluster(10.0, "Safe", drawn_before=less).annual_m3 == pytest.approx(ground.annual_m3)
    semi = WaterBudget.for_cluster(10.0, "Semi-critical", drawn_before=more)
    assert semi.annual_m3 == pytest.approx(25_000) and semi.remaining(date(2024, 8, 1)) == 0
    for stressed in ("Critical", "Over-exploited"):  # no pump of ours starts there; an old one never gets more than a part
        assert WaterBudget.for_cluster(10.0, stressed, drawn_before=more).annual_m3 < ground.annual_m3
    assert WaterBudget.for_cluster(10.0, "Semi-critical", drawn_before=dict.fromkeys(more, 0.0)).remaining(date(2024, 1, 1)) == 0


def test_seasons():
    assert season_of(date(2024, 1, 5)) == "rabi"
    assert season_of(date(2024, 5, 5)) == "zaid"
    assert season_of(date(2024, 8, 5)) == "kharif"


def test_dry_run_and_awd():
    g = DryRunGuard()
    assert g.underloaded(3.0, 1.0)
    assert not g.underloaded(3.0, 2.8)
    assert not g.underloaded(0.1, 0.0)
    assert awd_irrigate(-160, "mid") and not awd_irrigate(-100, "mid")
    assert awd_irrigate(-10, "initial")
