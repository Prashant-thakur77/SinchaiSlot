"""Who can be told yes, on the live day. The rule is sinchai_planner.promise, the one the yearly comparison runs.

A field gets a yes only when the sun of today and of the days its crop can still wait, counted at 80%, fills it after
every field that was promised before. The coming days are judged by the last seven. Everybody else hears a clear no while
there is still time to hire another pump, and is called when a place becomes free.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

import numpy as np
from sinchai_devices.physics import default_pump
from sinchai_planner.promise import SURE, Field, promises, ready_in, room
from sinchai_schemas import constants as C

from . import db

if TYPE_CHECKING:
    from .state import VillageState

DAY_H = 8  # hours a hired pump works at one field in a day
EVENING_H = 18  # and nobody waters after it
LOOK_AHEAD = 6  # days for which "and later?" is answered: as far as the name of a weekday is clear
NO_PLACE = "__no_place__"  # Memory key: fields that were told no and are called when a place becomes free


@dataclass(frozen=True)
class Answer:
    yes: bool
    days: int  # until the field is full (0 = today), when the answer is yes
    days_left: int  # that the crop can still wait


def water_m3(pv_kw: np.ndarray, from_min: float, slot_min: int, day_start_h: int) -> float:
    """What the pump lifts between this minute of the day and closing time."""
    pump = default_pump()
    flow = pump.flow_for_power(np.minimum(pv_kw, pump.rated_kw))
    first, last = C.get("operator_start_hour") * 60, C.get("operator_end_hour") * 60
    out = 0.0
    for k, q in enumerate(flow):
        a, b = day_start_h * 60 + k * slot_min, day_start_h * 60 + (k + 1) * slot_min
        if a >= first and b <= last:
            out += float(q) * max(b - max(a, from_min), 0.0) / 60
    return out


def days_left(need_by: str, today: str) -> int:
    return max((date.fromisoformat(need_by) - date.fromisoformat(today)).days, 0) if need_by else 0


def water_ahead(st: VillageState) -> list[float]:
    """What can be promised today and on each coming day, m3."""
    from .state import DAY_START_H, SLOT_MIN

    now = st.clock.hour * 60 + st.clock.minute
    today = sum(x.prob * water_m3(x.pv_kw, now, SLOT_MIN, DAY_START_H) for x in st.scenarios_now())
    if st.stood_since is not None:
        today = 0.0  # nobody knows when it runs again
    later = float(np.mean(st.recent_days_m3)) if st.recent_days_m3 else today
    return [SURE * today, SURE * later]


def promised_fields(st: VillageState, s: Any, pump_id: str) -> list[Field]:
    out = []
    for b in s.query(db.Booking).filter(db.Booking.day == st.day, db.Booking.pump_id == pump_id, db.Booking.status.in_(db.OPEN)).all():
        left = b.m3_requested - b.m3_delivered
        if left <= 0.05 or (not b.paid and b.id in st.released):
            continue
        p = s.get(db.Plot, b.plot_id)
        out.append(Field(b.id, left, days_left(p.need_by, st.day), promised=True))
    return out


def answer(st: VillageState, s: Any, plot: db.Plot, m3: float) -> Answer:
    """Yes or no to this much water on this field, asked now."""
    left = days_left(plot.need_by, st.day)
    ready = _ready(st, s, plot, m3, left)
    return Answer(ready is not None, ready or 0, left)


def _ready(st: VillageState, s: Any, plot: db.Plot, m3: float, wait: int) -> int | None:
    """In how many days this much water is on the field if it could wait `wait` days, or None."""
    held, water = promised_fields(st, s, plot.pump_id), water_ahead(st)
    new = Field("NEW", m3, wait, left_out_before=plot.id in st.no_place)
    return ready_in(new, held, water) if new.id in promises([*held, new], water, st.water_left(s, plot.pump_id)) else None


def too_late(st: VillageState, s: Any, plot: db.Plot, m3: float) -> str | None:
    """The first day on which a field that hears no could be full, after its crop needed the water."""
    days = range(days_left(plot.need_by, st.day) + 1, LOOK_AHEAD + 1)
    return next((day_name(ready, st.day) for d in days if (ready := _ready(st, s, plot, m3, d)) is not None), None)


@dataclass(frozen=True)
class Room:
    """Why a field hears no, in m3: what the sun gives until its last day, and what is promised to others by then."""

    by: str
    sun: float
    promised: float

    @property
    def free(self) -> float:
        return max(self.sun - self.promised, 0.0)


def room_for(st: VillageState, s: Any, plot: db.Plot) -> Room:
    n, water = days_left(plot.need_by, st.day), water_ahead(st)
    before = [f for f in promised_fields(st, s, plot.pump_id) if f.days_left <= n]
    return Room(day_name(n, st.day), min(room(n, water), st.water_left(s, plot.pump_id)), sum(f.m3 for f in before))


def part_in_time(st: VillageState, s: Any, plot: db.Plot, m3: float) -> int:
    """How many whole kattha of a field that hears no can still be promised."""
    per = m3_per_kattha(plot, m3)
    return next((k for k in range(math.ceil(m3 / per) - 1, 0, -1) if answer(st, s, plot, k * per).yes), 0)


def outlook(st: VillageState, s: Any, pump_id: str) -> dict[str, int | None]:
    """Every promised field of a pump: in how many days it is full, or None when the sky no longer allows it in time."""
    held, water = promised_fields(st, s, pump_id), water_ahead(st)
    return {f.id: ready_in(f, held, water) for f in held}


def m3_per_kattha(plot: db.Plot, m3: float) -> float:
    """Farmers count in kattha. How much water one kattha of this field needs."""
    return max((plot.need_m3 or m3) / max(plot.area_ha * C.get("katha_per_ha"), 1e-6), 0.1)


def in_kattha(per: float, *parts: float) -> list[int]:
    """Parts of one field in whole kattha: what is read out adds up, and a part that exists is never called zero."""
    whole = max(round(sum(parts) / per), sum(x > 0 for x in parts))
    out = [max(round(x / per), 1) if x > 0 else 0 for x in parts]
    out[out.index(max(out))] += whole - sum(out)
    return out


def choose(fields: list[Field], today_m3: float, later_m3: float, cap_m3: float) -> set[str]:
    """The seeded morning: who of the farmers that asked before the demo day was told yes."""
    return promises(fields, [SURE * today_m3, SURE * later_m3], cap_m3)


def day_name(days: int, today: str) -> str:
    return (date.fromisoformat(today) + timedelta(days=days)).isoformat()


def hours_today(st: VillageState) -> float:
    """How long a pump that is hired now can still work today."""
    return min(max(EVENING_H - st.clock.hour - st.clock.minute / 60, 0.0), DAY_H)


def water_rs_per_m3(x: db.Seller) -> float:
    return x.rate_rs_per_h / x.flow_m3h


def other_pumps(s: Any) -> list[db.Seller]:
    """The pumps for hire in reach, the one with the cheapest water first."""
    return sorted((x for x in s.query(db.Seller).filter(db.Seller.available.is_(True)) if x.flow_m3h > 0), key=lambda x: (water_rs_per_m3(x), x.id))


def sellers_in_time(s: Any, m3: float, within_h: float = math.inf) -> list[dict]:
    """The other pumps that need no more than `within_h` hours for this much water, the cheapest first. Whether one of them is
    free today nobody knows before it was asked."""
    out = []
    for x in other_pumps(s):
        hours = max(math.ceil(m3 / x.flow_m3h * 2) / 2, 0.5)
        if hours > DAY_H:
            hours = float(math.ceil(hours))  # nobody says "twenty-seven and a half hours"
        if hours <= within_h:
            out.append({"seller_id": x.id, "name": x.display_name.split(" (")[0], "kind": x.kind, "hours": hours, "days": math.ceil(hours / DAY_H),
                        "price_rs": round(x.rate_rs_per_h * hours)})
    return out


def diesel_seller(s: Any, m3: float) -> dict | None:
    """The cheapest other pump for this much water."""
    return next(iter(sellers_in_time(s, m3)), None)
