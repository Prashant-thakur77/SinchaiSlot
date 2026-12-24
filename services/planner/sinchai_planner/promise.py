"""Which fields can be promised: only those the sun can finish before their crop needs the water.

A field that gets half its water still needs a diesel pump for the rest, so sharing a little with everyone helps nobody.
This picks the largest number of fields that can be finished in time (Moore's rule: go by date, and when the days are
full, leave out the biggest). The farmers left out are told so at once, while they can still hire a pump; they stay on
standby for spare sun, and whoever was left out last time is not left out again if it can be avoided.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

SURE = 0.8  # the share of the expected water that is promised; chosen on 2022-23 weather (sinchai_sim.tuning)


@dataclass(frozen=True)
class Field:
    id: str
    m3: float  # water it still needs
    days_left: int  # 0 = must be finished today
    promised: bool = False  # already told yes: never taken back here
    left_out_before: bool = False


def promises(fields: Sequence[Field], day_m3: Sequence[float], cap_m3: float = math.inf) -> set[str]:
    """Ids to promise. `day_m3` is the water the sun can pump today, tomorrow and so on; the last value repeats.
    `cap_m3` is what the groundwater cap still allows, however much sun there is."""
    if not day_m3:
        return {f.id for f in fields if f.promised}
    chosen = [f for f in fields if f.promised]
    rest = sorted((f for f in fields if not f.promised), key=lambda f: (f.days_left, f.m3, f.id))
    for f in rest:
        chosen.append(f)
        while not _fits(chosen, day_m3, cap_m3):
            loose = [c for c in chosen if not c.promised]
            if not loose:
                break
            chosen.remove(max(loose, key=lambda c: (not c.left_out_before, c.m3, c.id)))
    return {c.id for c in chosen}


def ready_in(field: Field, promised: Sequence[Field], day_m3: Sequence[float]) -> int | None:
    """In how many days this field is full at the latest (0 = today) when the fields that dry out sooner go first.
    None: not before its crop needs the water."""
    first = [f for f in promised if f.id != field.id and (f.days_left, f.m3, f.id) < (field.days_left, field.m3, field.id)]
    need = field.m3 + sum(f.m3 for f in first)
    return next((d for d in range(field.days_left + 1) if need <= room(d, day_m3) + 1e-6), None)


def room(days: int, day_m3: Sequence[float]) -> float:
    """Water the sun can pump from today to the end of that day."""
    known = min(days + 1, len(day_m3))
    return sum(day_m3[:known]) + (days + 1 - known) * day_m3[-1]


def _fits(chosen: list[Field], day_m3: Sequence[float], cap_m3: float) -> bool:
    if sum(c.m3 for c in chosen) > cap_m3 + 1e-6:
        return False
    return all(sum(c.m3 for c in chosen if c.days_left <= days) <= room(days, day_m3) + 1e-6
               for days in {c.days_left for c in chosen})
