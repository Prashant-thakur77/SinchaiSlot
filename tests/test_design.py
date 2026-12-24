"""The electrical design holds, and the published design pack is the one the code gives."""

import json

from sinchai_devices import design as D


def test_every_check_of_the_published_design_holds():
    assert [c.name for c in D.checks() if not c.ok] == []


def test_one_panel_more_would_be_too_much_on_a_cold_morning():
    assert D.longest_string(D.Panel(), D.Drive(), D.Site()) == 15
    bad = [c.name for c in D.checks(panels=16) if not c.ok]
    assert bad == ["Highest voltage from the panels, coldest morning"]


def test_too_few_panels_a_long_cable_and_a_small_fan_are_caught():
    assert "Working voltage, hottest noon" in [c.name for c in D.checks(panels=12) if not c.ok]
    assert "Longest motor cable" in [c.name for c in D.checks(site=D.Site(pump_cable_m=80)) if not c.ok]
    assert "Air inside the cabinet on the hottest day" in [c.name for c in D.checks(site=D.Site(fan_m3h=20)) if not c.ok]


def test_the_temperatures_are_the_ones_in_the_weather_record():
    from sinchai_sim import data
    o = data.observations_ist()
    day = o[o["ghi"] > 50]["temp_c"]
    assert abs(day.min() - D.Site().coldest_c) < 0.2 and abs(day.max() - D.Site().hottest_c) < 0.2


def test_the_published_files_match_the_code():
    d = D.pack()
    assert json.loads((D.ROOT / "reports" / "design.json").read_text()) == d
    assert (D.ROOT / "docs" / "schneider" / "design-pack.md").read_text() == D.markdown(d)


def test_every_part_has_a_price_and_listed_ones_have_a_source():
    for p in D.bom()["parts"]:
        assert p["rs"] > 0 and p["qty"] > 0
        assert p["kind"] in ("listed", "allowance") and (p["source"].startswith("https://") or p["kind"] == "allowance")
