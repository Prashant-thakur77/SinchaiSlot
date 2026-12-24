"""Which fields can be promised: only those the sun can finish before their crop needs the water.

A field that gets half its water still needs a diesel pump for the rest, so sharing a little with everyone helps nobody.
This picks the largest number of fields that can be finished in time (Moore's rule: go by date, and when the days are
full, leave out the biggest). The farmers left out are told so at once, while they can still hire a pump; they stay on
standby for spare sun, and whoever was left out last time is not left out again if it can be avoided.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    id: str
    m3: float  # water it still needs
    days_left: int  # 0 = must be finished today
    promised: bool = False  # already told yes: never taken back here
    left_out_before: bool = False


def promises(fields: Sequence[Field], day_m3: Sequence[float]) -> set[str]:
    """Ids to promise. `day_m3` is the water the sun can pump today, tomorrow and so on; the last value repeats."""
    if not day_m3:
        return {f.id for f in fields if f.promised}

    def room(days: int) -> float:
        known = min(days + 1, len(day_m3))
        return sum(day_m3[:known]) + (days + 1 - known) * day_m3[-1]

    chosen = [f for f in fields if f.promised]
    rest = sorted((f for f in fields if not f.promised), key=lambda f: (f.days_left, f.m3, f.id))
    for f in rest:
        chosen.append(f)
        while not _fits(chosen, room):
            loose = [c for c in chosen if not c.promised]
            if not loose:
                break
            chosen.remove(max(loose, key=lambda c: (not c.left_out_before, c.m3, c.id)))
    return {c.id for c in chosen}


def _fits(chosen: list[Field], room) -> bool:
    for days in {c.days_left for c in chosen}:
        if sum(c.m3 for c in chosen if c.days_left <= days) > room(days) + 1e-6:
            return False
    return True
