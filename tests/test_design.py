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
    assert "Air inside the cabinet on the hottest day, under a shade roof" in [c.name for c in D.checks(site=D.Site(fan_m3h=20)) if not c.ok]


def test_the_low_voltage_of_the_hottest_noon_is_in_the_sum():
    n = D.hot_noon(D.Panel(), D.Drive(), D.Site(), 15)
    assert 320 < n.volts < 322 and n.full_load_a > D.Drive().out_a, "full load at that voltage is more than the drive gives"
    assert n.kw_by_current < n.kw_by_sun < D.Site().motor_kw and n.m3h_by_current / n.m3h_by_sun > 0.95


def test_the_cabinet_needs_its_shade_roof():
    (shade, a), (sun, b) = D.cabinet(D.Drive(), D.Site()), D.cabinet(D.Drive(), D.Site(), roof=False)
    assert sun - shade > 4 and b < 0.93 * D.Drive().out_a < a
    assert any("roof" in p["part"].lower() for p in D.bom()["parts"])


def test_the_text_and_the_parts_agree():
    parts = {p["ref"]: p["qty"] for p in D.bom()["parts"]}
    assert parts["LAD9V2"] == 1 and "chaff cutter's contactor has none" in D.markdown(D.pack())
    for thing in ("insulation monitor", "horn", "keypad", "clock chip", "ready button", "shade roof", "water meter"):
        assert any(thing in p["part"].lower() for p in D.bom()["parts"]) and thing in D.markdown(D.pack()).lower()


def test_a_stop_is_within_reach_at_both_machines_that_are_fed_by_hand(monkeypatch):
    from sinchai_edge import controller

    assert D.READY_MIN * 60 == controller.READY_S
    kit = D.bom()
    for ref in ("XALK01", "VCF01GE", "VZ7"):
        less = {**kit, "parts": [{**p, "qty": 1} if p["ref"] == ref else p for p in kit["parts"]]}
        monkeypatch.setattr(D, "bom", lambda less=less: less)
        assert [c.name for c in D.checks() if not c.ok] == ["Stops at the machines that are fed by hand"], ref


def test_the_plate_decides_which_drive_is_ordered():
    site = D.Site()
    assert D.largest_plate_a(D.Drive(), site) == 9.3 and D.largest_plate_a(D.BIGGER, site) == 13.6
    assert [D.drive_for(a, site) for _, a, _, _ in D.MOTORS] == [
        D.Drive().ref, D.BIGGER.ref, D.BIGGER.ref, D.BIGGER.ref, D.Drive().ref]
    assert "ask" in D.drive_for(14.0, site)
    assert [c.name for c in D.checks(site=D.Site(plate_a=10.0)) if not c.ok][0].startswith("Pump motor current")


def test_twelve_to_fourteen_of_todays_panels_fit():
    volts = ("Highest voltage", "Working voltage", "Current from the panels")
    fits = [n for n in range(8, 18) if all(c.ok for c in D.checks(panel=D.PANEL_550, panels=n) if c.name.startswith(volts))]
    assert fits == [12, 13, 14]


def test_the_design_pack_has_every_setting_of_the_drive():
    from sinchai_devices import commissioning

    text = D.markdown(D.pack())
    assert len(commissioning.settings()) > 20 and all(f"({s['set']})" in text for s in commissioning.settings())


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
        assert p["kind"] in ("listed", "allowance") and (p["source"].startswith("https://") and p["seen"] or p["kind"] == "allowance")
