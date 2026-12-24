"""The pilot plan's numbers: bands that hold what they should, and an honest answer to "how many pumps?"."""

import json
from pathlib import Path

import numpy as np
from sinchai_sim import pilot

ROOT = Path(__file__).resolve().parents[1]


def test_a_real_difference_is_seen_and_no_difference_is_not():
    rng = np.random.default_rng(1)
    same = rng.normal(0.7, 0.1, 200)
    assert pilot.chance_to_see(same + 0.5, same, 5) > 0.95
    assert pilot.chance_to_see(same, same, 5) < 0.12, "a false alarm stays near the 5% it is allowed"


def test_a_pump_compared_with_itself():
    def village(share):
        return {k: [round(share * 20), 20] for k in range(6)}

    better = [(village(0.9), village(0.6)), (village(0.8), village(0.6)), (village(0.7), village(0.5))]
    assert pilot.chance_with_itself(better, 6) == 1.0
    rng = np.random.default_rng(2)
    noise = [tuple({k: [int(rng.binomial(20, 0.7)), 20] for k in range(6)} for _ in range(2)) for _ in range(60)]
    assert pilot.chance_with_itself(noise, 6) < 0.12


def test_an_empty_side_is_no_evidence():
    assert pilot.chance_with_itself([({0: [3, 3]}, {0: [1, 3]})], 5) == 0.0


def test_the_published_bands_are_in_order():
    out = json.loads((ROOT / "reports" / "pilot.json").read_text())
    for k in pilot.SHOWN:
        b = out["expected"][k]
        assert b["low"] <= b["middle"] <= b["high"], k
    assert out["village_years"] == 28
    months = sum(out["expected"][f"pump_h_{m}"]["middle"] for m in (3, 4, 5))
    assert abs(months - out["expected"]["pump_h"]["middle"]) < 0.1 * months
