"""The published numbers: the strongest rival stands in the table, and no figure is better than what it was made from."""

import json
from pathlib import Path

import pytest
from sinchai_schemas import constants as C

ROOT = Path(__file__).resolve().parents[1]
CANON = json.loads((ROOT / "reports" / "numbers.json").read_text())
PROOF = json.loads((ROOT / "reports" / "proof.json").read_text())


def test_the_notebook_stands_beside_us_in_the_table():
    ways = CANON["same_machines"]["ways"]
    assert set(ways) == {"B+loads", "C+loads", "N", "D"}
    rows = {r["label"]: r for r in CANON["same_machines"]["rows"]}
    keeps = rows["The owner keeps, running the pump"]
    assert keeps["N"]["value"] > keeps["D"]["value"], "the notebook has no fee, and the table says so"


def test_the_hours_of_the_first_year_follow_from_what_the_paper_prints():
    """Each owner's spending is Rs 20 an hour and Rs 10,000 (Table 6). The second year's logs give the same sum."""
    first_year = [20_394, 19_731, 27_327, 20_610, 25_903]
    assert [int((rs - 10_000) / 20 + 0.5) for rs in first_year] == C.get("owner_run_pump_hours_2016_17")
    second_year = [25_812, 27_741, 38_365, 31_666, 32_482, 26_270]
    for rs, pump in zip(second_year, C.get("field_pumps"), strict=False):
        assert (rs - 10_000) / 20 == pytest.approx(pump["hours"], abs=0.1)


def test_step_one_with_fewer_buyers_is_never_told_better_than_with_all():
    rows = PROOF["money"]["slow_start"]
    assert [r["buyers"] for r in rows] == ["every buyer", "70% of the buyers", "half of the buyers"]
    for who in ("owner", "hired"):
        cash = [r[f"{who}_cash_rs"] for r in rows]
        assert cash == sorted(cash, reverse=True)
    paid = {r["key"]: r for r in PROOF["money"]["payback"]}
    assert (rows[0]["owner_cash_rs"], rows[0]["owner_years"]) == (paid["first"]["cash_rs"], paid["first"]["years"])
    assert rows[0]["hired_cash_rs"] == paid["first_hired"]["cash_rs"]


def test_the_worth_of_the_wheat_is_not_more_than_the_wheat():
    n = CANON["numbers"]["wheat_worth"]
    per_ha = C.get("wheat_t_per_ha_for_one_more_watering") * 10 * C.get("wheat_rs_per_quintal_2018")
    more_ha = PROOF["gains"]["finished_wheat_ha_D_vs_B"]["p50"]
    assert n["value"] == pytest.approx(more_ha * per_ha, abs=1) and "at most" in n["text"]
    assert more_ha <= PROOF["policies"]["D"]["finished_wheat_ha"]["p50"]
