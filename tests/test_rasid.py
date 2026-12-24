from datetime import date

import pytest
from sinchai_rasid.audit import audit
from sinchai_rasid.ledger import Ledger, make_water_receipt, merkle_proof, merkle_root, verify_proof
from sinchai_rasid.reports import claim_pack, summarise, to_csv, write_pdf
from sinchai_schemas import constants as C


def _r(i, m3=30.0, kwh=3.7, meter=None, drive=None, hour=10):
    return make_water_receipt(f"R{i}", f"B{i}", "P1", f"plot{i}", f"F{i % 7}", i % 2 == 0,
                              f"2024-12-{1 + i % 28:02d}T{hour:02d}:00", f"2024-12-{1 + i % 28:02d}T{hour + 1:02d}:00",
                              kwh, m3, 3.0, m3_meter=meter, m3_drive=drive)


def test_diesel_and_co2_from_constants():
    r = _r(0, m3=30.0)
    hours = 30.0 / C.get("diesel_pump_flow_m3h")  # a diesel pump would have run this long
    litres = hours * C.get("diesel_l_per_hour_5hp")
    assert 0.5 < litres < 3 and r.diesel_l_avoided == pytest.approx(litres, abs=1e-4)
    assert r.co2_kg_avoided == pytest.approx(litres * C.get("co2_kg_per_l_diesel"), abs=1e-3)
    assert r.amount_rs == pytest.approx(90.0)


def test_a_claim_states_the_diesel_pump_its_receipts_were_written_with():
    old, new = _r(0), _r(1)
    old.diesel_l_avoided *= 0.5  # as if written while the pump was taken to deliver twice as much
    flow = C.get("diesel_pump_flow_m3h")

    def basis(*rs):
        return claim_pack(list(rs), "a funder", date(2024, 12, 1), date(2024, 12, 31))["method"]["diesel_counterfactual"]

    assert basis(new).endswith(f" {flow:g} m3/h") and basis().endswith(f" {flow:g} m3/h")
    assert basis(old).endswith(f" {2 * flow:g} m3/h") and basis(old, new).endswith(f" {flow:g} to {2 * flow:g} m3/h")


def test_hash_chain_detects_tampering(tmp_path):
    led = Ledger(path=tmp_path / "l.jsonl")
    for i in range(10):
        led.append(_r(i))
    assert led.verify() == (True, None)
    reloaded = Ledger.load(tmp_path / "l.jsonl")
    assert reloaded.verify() == (True, None)
    reloaded.receipts[4].m3 = 999
    ok, idx = reloaded.verify()
    assert not ok and idx == 4


def test_merkle_proof_roundtrip():
    hs = [_r(i).compute_hash() for i in range(7)]
    root = merkle_root(hs)
    for i in range(7):
        assert verify_proof(hs[i], merkle_proof(hs, i), root)
    assert not verify_proof(hs[0], merkle_proof(hs, 1), root)


def test_audit_rules():
    rs = [_r(i) for i in range(60)]
    rs.append(_r(100, m3=200.0, kwh=1.0))  # impossible water
    rs.append(_r(101, m3=20.0, kwh=0.0))  # water without energy
    rs.append(_r(102, m3=15.0, kwh=3.7, meter=15.0, drive=30.0))  # meter disagreement
    rs.append(_r(103, m3=30.0, kwh=3.7, meter=30.0, drive=29.1))  # as far apart as two good meters may be
    f = audit(rs, pump_energy_slots=[("2024-12-05T15:00", 2.0)])
    rules = {(x.rule, x.receipt_id) for x in f}
    assert ("R1", "R100") in rules
    assert ("R3", "R101") in rules
    assert [r for rule, r in rules if rule == "R4"] == ["R102"]
    assert any(x.rule == "R2" for x in f)


def test_reports(tmp_path):
    led = Ledger()
    for i in range(30):
        led.append(_r(i))
    s = summarise(led.receipts)
    assert s["m3"] == pytest.approx(900.0)
    assert to_csv(led.receipts).count("\n") == 31
    cp = claim_pack(led.receipts, "CSR funder", date(2024, 12, 1), date(2024, 12, 31))
    assert len(cp["receipt_hashes"]) == 30
    assert write_pdf(led.receipts, tmp_path / "r.pdf").stat().st_size > 1000
