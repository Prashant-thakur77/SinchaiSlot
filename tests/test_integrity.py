"""Every change to the ledger is found and named: which receipt, which field, what it says, what it should say."""

import copy
import json
import random
import time
from contextlib import contextmanager, nullcontext
from dataclasses import asdict
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from sinchai_rasid.audit import rules, sun_times
from sinchai_rasid.integrity import COLUMNS, Head, check, fingerprint, seal
from sinchai_rasid.ledger import GENESIS, Receipt, make_load_receipt, make_water_receipt
from sinchai_schemas import constants as C

KEY = b"the platform's key"
RATES = ("sinchaislot_tariff_rs_per_m3", "diesel_pump_flow_m3h", "diesel_l_per_hour_5hp", "co2_kg_per_l_diesel", "mill_kwh_per_kg",
         "mill_rs_per_kg", "chaff_cutter_kw", "chaff_cutter_rs_per_hour", "battery_pack_kwh", "battery_pack_rs_per_charge")
CHANGED_AT = 36  # up to this receipt every price and factor was another one than today's


@contextmanager
def earlier_rates():
    """The constants as they might have been before somebody changed them, whatever they are today."""
    today = C.get
    with patch.object(C, "get", lambda k: round(today(k) * (1.2 + 0.1 * RATES.index(k)), 2) if k in RATES else today(k)):
        yield


def ledger(n: int = 60) -> tuple[list[dict], Head]:
    """n sealed rows as they come out of the database."""
    rows: list[dict] = []
    prev, t = GENESIS, datetime(2024, 1, 5, 9, 0)
    for k in range(1, n + 1):
        a, b = t.isoformat(timespec="minutes"), (t + timedelta(minutes=50)).isoformat(timespec="minutes")
        with earlier_rates() if k <= CHANGED_AT else nullcontext():
            if k % 5:
                r = make_water_receipt("", f"B{k}", f"P{1 + k % 3}", f"plot{k % 9}", f"H{k % 7:02d}", k % 2 == 0, a, b,
                                       2.4 + k % 4 / 10, 20.0 + k % 3 + k / 77, C.get("sinchaislot_tariff_rs_per_m3"))
            else:
                r = make_load_receipt("", ("battery", "chaff", "mill")[k // 5 % 3], "P1", a, b, 1.2 + k / 77)
        r.receipt_id, r.prev_hash = f"R{k:06d}", prev
        r.hash = prev = r.compute_hash()
        rows.append(as_row(r, k))
        t += timedelta(hours=1) if k % 6 else timedelta(hours=19)
    return rows, Head(rows[-1]["receipt_id"], rows[-1]["hash"], rows[-1]["sig"])


def as_row(r: Receipt, seq: int, key: bytes = KEY) -> dict:
    p = json.loads(json.dumps(asdict(r)))
    return {"seq": seq, "payload": p, "hash": r.hash, "sig": seal(key, r.receipt_id, r.hash), **{c: p[c] for c in COLUMNS}}


ROWS, HEAD = ledger()
OTHER = {"receipt_id": "R000099", "kind": "mill", "booking_id": "B999", "pump_id": "P3x", "plot_id": "plotX", "farmer_ref": "H99",
         "tenant": None, "start": "2024-01-05T03:00", "end": "2024-01-05T23:00", "kwh": 0.5, "m3": 999.5, "amount_rs": 1.0,
         "diesel_l_avoided": 88.0, "co2_kg_avoided": 77.0, "prev_hash": "ab" * 32, "method": "guess", "quantity": 12.5, "tariff_rs": 9.0,
         "m3_meter": 5.0, "m3_drive": 6.0}


@pytest.fixture
def rows():
    return copy.deepcopy(ROWS)


def found(rows, head=HEAD):
    return [(p.receipt_id, p.field, p.said, p.should) for p in check(rows, head, (KEY,))]


def test_an_untouched_ledger_has_no_problem(rows):
    assert check(rows, HEAD, (KEY,)) == []
    assert check([], None, (KEY,)) == []
    assert all(fingerprint(r["payload"]) == Receipt(**r["payload"]).compute_hash() for r in rows)


@pytest.mark.parametrize("at", [0, 16, 19, 59])
@pytest.mark.parametrize("field", COLUMNS)
def test_a_changed_column_is_named_with_both_values(rows, field, at):
    right = rows[at][field]
    if right == OTHER[field]:  # a machine's receipt has no tenant to change
        rows[at][field], right = True, None
        assert found(rows) == [(f"R{at + 1:06d}", field, True, None)]
        return
    rows[at][field] = OTHER[field]
    shown = OTHER["receipt_id"] if field == "receipt_id" else f"R{at + 1:06d}"
    assert found(rows) == [(shown, field, OTHER[field], right)]


@pytest.mark.parametrize("field", ["method", "quantity", "tariff_rs", "m3_meter", "m3", "farmer_ref", "start", "kwh", "prev_hash"])
@pytest.mark.parametrize("at", [16, 19, 41, 44])
def test_a_change_inside_the_stored_payload_is_named_too(rows, field, at):
    right = rows[at]["payload"][field]
    rows[at]["payload"][field] = OTHER[field]
    assert found(rows) == [(f"R{at + 1:06d}", field, OTHER[field], right)]


# The first and last receipts under each set of prices, so the neighbours on one side were written under the other.
WATER_AT = [0, 16, CHANGED_AT - 1, CHANGED_AT, 41, 58]
MACHINES_AT = [4, 9, 14, 19, 34, 39, 44, 49, 54, 59]


@pytest.mark.parametrize("field, at", [
    *((f, at) for at in WATER_AT for f in ("m3", "amount_rs", "diesel_l_avoided", "co2_kg_avoided", "tariff_rs", "tenant", "farmer_ref", "pump_id", "kind")),
    *((f, at) for at in MACHINES_AT for f in ("amount_rs", "quantity", "pump_id", "kind"))])
def test_changing_column_and_payload_together_does_not_hide_what_it_was(rows, field, at):
    """Also for receipts written under earlier prices and factors than today's constants."""
    right = rows[at]["payload"][field]
    fake = {"tenant": not rows[at]["tenant"], "kind": "chaff" if right != "chaff" else "water"}.get(field, OTHER[field])
    rows[at]["payload"][field] = fake
    if field in COLUMNS:
        rows[at][field] = fake
    assert (f"R{at + 1:06d}", field, fake, right) in found(rows)


def test_a_receipt_with_no_neighbour_left_is_explained_by_itself_or_by_the_constants():
    rows, head = ledger(CHANGED_AT + 1)
    for at in (0, CHANGED_AT):  # one written under earlier prices, one under today's
        alone = copy.deepcopy(rows)
        right = alone[at]["m3"]
        alone[at]["m3"] = alone[at]["payload"]["m3"] = 999.5
        for r in alone[:at] + alone[at + 1:]:
            r["payload"]["start"] = "1999-01-01T00:00"
        assert (f"R{at + 1:06d}", "m3", 999.5, right) in found(alone, head)


def test_a_value_halfway_between_two_roundings_is_not_skipped():
    from sinchai_rasid.integrity import _around

    assert 21.013 in _around([100.86 / 4.8], 3, 1)
    for k in range(2000):
        got = sorted(_around([k / 2000 + 7], 3, 2))
        assert len(got) == 5 and all(b - a < 0.0011 for a, b in zip(got, got[1:], strict=False)), "no gap"


def test_a_value_that_cannot_be_worked_out_is_still_found(rows):
    rows[16]["start"] = rows[16]["payload"]["start"] = "2024-01-05T07:00"
    (p,) = check(rows, HEAD, (KEY,))
    assert (p.receipt_id, p.field) == ("R000017", "payload") and p.should == rows[16]["hash"]


def test_a_recomputed_fingerprint_does_not_help_without_the_key(rows):
    r = rows[16]
    r["m3"] = r["payload"]["m3"] = 999.0
    r["hash"] = r["payload"]["hash"] = fingerprint(r["payload"])
    assert [x[:2] for x in found(rows)] == [("R000017", "sig")]


def test_rebuilding_the_whole_chain_from_one_receipt_on_names_where_it_starts(rows):
    rows[30]["m3"] = rows[30]["payload"]["m3"] = 999.0
    prev = rows[29]["hash"]
    for r in rows[30:]:
        r["prev_hash"] = r["payload"]["prev_hash"] = prev
        r["hash"] = r["payload"]["hash"] = prev = fingerprint(r["payload"])
    got = found(rows)
    assert got[0][:2] == ("R000031", "sig") and len(got) >= 30


def test_deleted_receipts_are_named(rows):
    want = rows[20]["hash"]
    del rows[40], rows[20]
    assert found(rows) == [("R000021", "row", "missing", want), ("R000041", "row", "missing", ROWS[40]["hash"])]


@pytest.mark.parametrize("cut", [1, 12, 60])
def test_receipts_cut_off_the_end_are_named(rows, cut):
    del rows[60 - cut:]
    problems = check(rows, HEAD, (KEY,))
    assert [p.receipt_id for p in problems] == [f"R{n:06d}" for n in range(61 - cut, 61)]
    assert problems[-1].what == "this receipt was cut off the end"


def test_an_inserted_receipt_is_named(rows):
    r = make_water_receipt("R000061", "B1", "P1", "plot1", "H01", True, "2024-02-05T10:00", "2024-02-05T11:00", 3.0, 20.0, 3.0)
    r.prev_hash = HEAD.hash
    r.hash = r.compute_hash()
    assert [x[:2] for x in found([*rows, as_row(r, 61, key=b"a guess")])] == [("R000061", "sig")]
    middle = copy.deepcopy(rows)
    middle.insert(25, as_row(r, 26, key=b"a guess"))
    assert [x[:2] for x in found(middle)] == [("R000061", "sig")]
    copied = {**copy.deepcopy(rows[3]), "receipt_id": "R000061", "seq": 61}
    assert [x[:3] for x in found([*rows, copied])] == [("R000061", "row", "a copy")]


@pytest.mark.parametrize("a, b", [(10, 11), (3, 44), (0, 59)])
def test_swapped_receipts_are_both_named(rows, a, b):
    rows[a], rows[b] = {**rows[b], "seq": rows[a]["seq"]}, {**rows[a], "seq": rows[b]["seq"]}
    assert {(x[0], x[1]) for x in found(rows)} == {(f"R{a + 1:06d}", "position"), (f"R{b + 1:06d}", "position")}


def test_one_moved_receipt_does_not_blame_the_others(rows):
    rows.append(rows.pop(5))
    assert [x[:2] for x in found(rows)] == [("R000006", "position")]


def test_the_head_itself_is_checked(rows):
    assert [x[:2] for x in found(rows, None)] == [(None, "head")]
    forged = Head(rows[49]["receipt_id"], rows[49]["hash"], "00" * 32)
    assert (None, "head") in [x[:2] for x in found(rows[:50], forged)]
    old = Head(rows[49]["receipt_id"], rows[49]["hash"], rows[49]["sig"])  # an earlier, genuine head put back
    assert [x[0] for x in found(rows, old)] == [f"R{n:06d}" for n in range(51, 61)]


def test_a_receipt_from_an_earlier_run_of_the_day_does_not_fit(rows):
    """Both runs were sealed by the platform; only one of them is the ledger."""
    p = {**rows[-1]["payload"], "m3": 5.0, "prev_hash": "cd" * 32}
    p["hash"] = fingerprint(p)
    rows[-1] = {"seq": 60, "payload": p, "hash": p["hash"], "sig": seal(KEY, p["receipt_id"], p["hash"]), **{c: p[c] for c in COLUMNS}}
    assert {x[1] for x in found(rows)} == {"prev_hash", "hash"}


@pytest.mark.parametrize("junk", [None, [], "x", {}, {"receipt_id": 5}, {"m3": "a lot"}])
def test_a_ruined_payload_is_named_not_a_crash(rows, junk):
    rows[16]["payload"] = junk
    assert found(rows)[0][0] == "R000017"


def test_random_edits_never_pass():
    rng = random.Random(5)
    for _ in range(300):
        rows = copy.deepcopy(ROWS)
        r = rng.choice(rows)
        f = rng.choice([*COLUMNS, "hash", "sig"])
        v = r[f]
        r[f] = (not v) if isinstance(v, bool) else v + rng.choice([-0.01, 0.01, 5]) if isinstance(v, float) else f"{v}x"
        assert found(rows), f


def test_three_thousand_receipts_are_checked_in_under_a_second():
    rows, head = ledger(3000)
    t0 = time.perf_counter()
    assert check(rows, head, (KEY,)) == []
    clean = time.perf_counter() - t0
    for r in rows[::10]:
        r["amount_rs"] *= 10
        r["payload"]["start"] = "2024-01-01T00:00"
    t0 = time.perf_counter()
    assert len({p.receipt_id for p in check(rows, head, (KEY,))}) == 300
    assert clean < 0.5 and time.perf_counter() - t0 < 1.0


# ---------------------------------------------------------------- could it be true at all

def _w(rid="R1", booking="B1", start="10:00", end="11:00", kwh=3.0, m3=25.0, pump="P1", day="2024-03-02"):
    return make_water_receipt(rid, booking, pump, "plot1", "H01", True, f"{day}T{start}", f"{day}T{end}", kwh, m3, 3.0)


def _rules(*rs):
    return {(f.receipt_id, f.rule) for f in rules(list(rs))}


def test_a_plausible_day_has_no_finding():
    assert _rules(_w(), _w("R2", "B2", "11:00", "12:00"), _w("R3", "B3", "10:00", "11:00", pump="P2"),
                  make_load_receipt("R4", "mill", "P1", "2024-03-02T12:00", "2024-03-02T13:00", 3.2)) == set()


@pytest.mark.parametrize("rule, receipts", [
    ("R5", [_w(kwh=78.0)]),  # 78 kW from a 3.7 kW drive
    ("R5", [make_load_receipt("R1", "mill", "P1", "2024-03-02T12:00", "2024-03-02T12:10", 3.0)]),
    ("R1", [_w(kwh=1.0, m3=30.0)]), ("R1", [_w(start="10:00", end="10:10", kwh=0.6, m3=8.0)]),
    ("R6", [_w("R2"), _w("R1", "B2", "10:30", "11:30")]),
    ("R7", [_w(start="04:00", end="05:00")]), ("R7", [_w(start="18:30", end="19:30")]),
    ("R8", [_w(kwh=-1.0)]), ("R8", [_w(start="11:00", end="10:00")]),
    ("R8", [_w("R2"), _w("R1", "B1", "10:30", "11:30", pump="P2")]), ("R3", [_w(kwh=0.0, m3=5.0)])])
def test_an_impossible_receipt_is_found(rule, receipts):
    assert ("R1", rule) in _rules(*receipts)


def test_the_sun_is_where_it_should_be():
    rise, sets = sun_times(datetime(2024, 3, 2).date())
    assert (rise.hour, sets.hour) == (6, 17) and 11.4 < (sets - rise).total_seconds() / 3600 < 11.9
    june, dec = (sun_times(datetime(2024, m, 21).date()) for m in (6, 12))
    assert (june[1] - june[0]) - (dec[1] - dec[0]) > timedelta(hours=3)
