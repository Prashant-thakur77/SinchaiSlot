"""The electrical design holds, and the published design pack is the one the code gives."""

import json

from sinchai_devices import design as D
from sinchai_devices import step_one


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


def _without(ref_or_part: str) -> dict:
    kit = D.bom()
    left = [p for p in kit["parts"] if p["ref"] != ref_or_part and ref_or_part not in p["part"]]
    assert len(left) == len(kit["parts"]) - 1, f"{ref_or_part} is not one line of the parts list"
    return {**kit, "parts": left}


def test_the_factory_bridge_on_the_stop_input_is_taken_out_and_every_stop_is_tried():
    from sinchai_devices import commissioning

    text = D.markdown(D.pack())
    wiring = text.split("## Wiring")[1].split("## Checks")[0]
    assert "bridge between STO and P24" in wiring and "p.62" in wiring
    steps = " ".join(s["do"] for s in commissioning.steps())
    assert "bridge between STO and P24" in steps and all(s["do"] in text and s["page"] in text for s in commissioning.steps())
    sheet = commissioning.stop_test()
    qty = {p["ref"]: p["qty"] for p in D.bom()["parts"]}
    assert len([r for r in sheet if "button" in r["what"].lower()]) == qty["XB5AS542N"]
    assert len([r for r in sheet if "switch" in r["what"].lower()]) == qty["VCF01GE"]
    assert all(f"| {r['what']} |" in text for r in sheet)
    # With two ways to stop, the second one hides a bridge that is still in. So the drive's own word is asked for each time.
    assert "shows STO" in text and "after every work in the cabinet" in text


def test_mill_and_cutter_have_a_second_way_to_stop_that_waits_for_a_person(monkeypatch):
    text = D.markdown(D.pack())
    for ref in ("XPSUAF13AP", "XB5AA61N"):
        monkeypatch.undo()
        less = _without(ref)
        monkeypatch.setattr(D, "bom", lambda less=less: less)
        assert [c.name for c in D.checks() if not c.ok] == ["Second way to stop the mill and the cutter"], ref
    monkeypatch.undo()
    kit = D.bom()
    few = {**kit, "parts": [{**p, "qty": 5} if p["ref"] == "ZBE102N" else p for p in kit["parts"]]}
    monkeypatch.setattr(D, "bom", lambda: few)
    assert [c.name for c in D.checks() if not c.ok] == ["Second way to stop the mill and the cutter"], "two contacts in each of the three buttons"
    assert "shielded" in text and "PL d" in text and "](risk.md)" in text


def test_the_safety_relay_and_the_coils_are_in_the_sums_of_heat_and_24_volts():
    assert D.LOAD_24V["safety relay"] == 2.0 and D.LOAD_24V["one contactor coil"] == 5.4
    assert D.Site().other_heat_w > 34


def test_each_contactor_has_the_contacts_that_its_circuit_uses(monkeypatch):
    kit = D.bom()
    assert not any(p["ref"] == "LC1D12BL" for p in kit["parts"]), "its weak coil may not carry a block with four contacts"
    one = {**kit, "parts": [{**p, "qty": 1} if p["ref"] == "LADN04" else p for p in kit["parts"]]}
    monkeypatch.setattr(D, "bom", lambda: one)
    assert [c.name for c in D.checks() if not c.ok] == ["Closed-when-off contacts on each contactor"]


def test_the_limit_of_the_pump_motor_asks_for_a_sine_filter(monkeypatch):
    peak = next(c for c in D.checks() if c.name == "Voltage peaks at the pump motor")
    assert "908 V" in peak.value and "850 V" in peak.limit and "p.12" in peak.source
    less = _without("Sine filter")
    monkeypatch.setattr(D, "bom", lambda: less)
    assert [c.name for c in D.checks() if not c.ok] == [peak.name]


def test_the_risk_assessment_names_a_level_for_each_machine_and_says_who_has_to_sign():
    text = (D.ROOT / "docs" / "schneider" / "risk.md").read_text()
    # The risk graph of ISO 13849-1: severity, how often, whether one can get out of the way -> level
    graph = {"S1 F1 P1": "a", "S1 F1 P2": "b", "S1 F2 P1": "b", "S1 F2 P2": "c", "S2 F1 P1": "c", "S2 F1 P2": "d", "S2 F2 P1": "d", "S2 F2 P2": "e"}
    rows = [r for r in text.splitlines() if r.startswith("|") and any(k in r for k in graph)]
    assert len(rows) >= 5
    for r in rows:
        k = next(k for k in graph if k in r)
        assert f"**{graph[k]}**" in r, r
    for thing in ("mill", "cutter", "pump", "cabinet"):
        assert any(thing in r.lower() for r in text.splitlines() if r.startswith("|")), thing
    assert "competent person" in text and "NVE50467 p.25" in text and "SIL 2" in text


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


def test_the_step_one_sheet_is_the_one_the_code_gives_and_its_sum_is_the_published_price():
    sheet = step_one.markdown()
    assert (D.ROOT / "docs" / "schneider" / "step-one.md").read_text() == sheet, "run python -m sinchai_devices.design"
    k = step_one.parts()
    total = sum(p["qty"] * p["rs"] for p in k["parts"]) * (1 + k["gst"])
    said = json.loads((D.ROOT / "reports" / "proof.json").read_text())["bom"]["first"]["total_rs"]
    assert round(total) == said and D.inr(total) in sheet
    for p in k["parts"]:
        assert p["kind"] in ("listed", "allowance") and (p["kind"] == "allowance" or (p["source"].startswith("http") and p["seen"])), p["part"]


def test_the_step_one_supply_carries_its_load_and_the_shunt_the_panels():
    assert sum(step_one.LOAD_W.values()) < 0.85 * D.SUPPLY_W
    for panel, strings in ((D.Panel(), 2), (D.PANEL_550, 1)):
        assert strings * panel.isc * 1.25 < step_one.SHUNT_A


def test_limits_of_the_makers_stand_apart_from_our_own_rules():
    text = D.markdown(D.pack())
    limits, own = text.split("Against the limits in the makers' papers:")[1].split("## ")[0].split("And rules of our own")
    assert "Highest voltage from the panels" in limits and "design rule" not in limits
    assert "design rule" in own and "Highest voltage" not in own
    assert all(c.own or any(w in c.source for w in (D.MANUAL, "Schneider", "p.", "sum below", "our estimate", "data sheet")) for c in D.checks())


def test_a_few_milliamperes_run_over_gold_contacts():
    """An ordinary 10 A contact wants 100 mA. In a stop input and at the charger only a few flow."""
    first = {p["part"]: p["ref"] for p in step_one.parts()["parts"]}
    assert first["Relay 24 V DC with gold contacts and socket"].startswith("RXM4GB")
    assert any(p["ref"].startswith("RXM4GB") for p in D.bom()["parts"])
    assert not any(k.startswith("Emergency") for k in first), "that button only opens an input of another maker's controller"
    assert "3 mA" in step_one.markdown() and "oldIdle" in step_one.markdown() and "pumpM3h" in step_one.markdown()


def test_the_step_one_sheet_says_what_the_red_button_is_not():
    sheet = step_one.markdown()
    assert "no safety function" in sheet and "Open means stop" in sheet and "padlock" in sheet
    assert "Nothing here has run at a real pump yet" in sheet
