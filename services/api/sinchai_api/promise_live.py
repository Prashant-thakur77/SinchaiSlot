"""Who can be told yes, on the live day. The rule is sinchai_planner.promise, the one the yearly comparison runs.

A field gets a yes only when the sun of today and of the days its crop can still wait, counted at 80%, fills it after
every field that was promised before. The coming days are judged by the last seven. Everybody else hears a clear no while
there is still time to hire a diesel pump, and is called when a place becomes free.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

import numpy as np
from sinchai_devices.physics import default_pump
from sinchai_planner.promise import SURE, Field, promises, ready_in
from sinchai_schemas import constants as C

from . import db

if TYPE_CHECKING:
    from .state import VillageState

DAY_H = 8  # hours a hired pump works at one field in a day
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


def _cap(st: VillageState) -> float:
    return st.budget.remaining(date.fromisoformat(st.day))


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
    held, water, cap = promised_fields(st, s, plot.pump_id), water_ahead(st), _cap(st)
    new = Field("NEW", m3, days_left(plot.need_by, st.day), left_out_before=plot.id in st.no_place)
    ready = ready_in(new, held, water) if new.id in promises([*held, new], water, cap) else None
    return Answer(ready is not None, ready or 0, new.days_left)


def most_by_then(st: VillageState, plot: db.Plot) -> tuple[str, float]:
    """The last day of the field, and the water we would promise until then if no other field were waiting."""
    n, water = days_left(plot.need_by, st.day), water_ahead(st)
    return day_name(n, st.day), sum(SURE * water[min(i, len(water) - 1)] for i in range(n + 1))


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


def diesel_seller(s: Any, m3: float) -> dict | None:
    """The cheapest diesel or electric seller nearby for this much water."""
    xs = [x for x in s.query(db.Seller).filter(db.Seller.available.is_(True)).all() if x.flow_m3h > 0]
    if not xs:
        return None
    x = min(xs, key=lambda x: (x.rate_rs_per_h / x.flow_m3h, x.id))
    hours = max(math.ceil(m3 / x.flow_m3h * 2) / 2, 0.5)
    if hours > DAY_H:
        hours = float(math.ceil(hours))  # nobody says "twenty-seven and a half hours"
    return {"seller_id": x.id, "name": x.display_name.split(" (")[0], "kind": x.kind, "hours": hours, "days": math.ceil(hours / DAY_H), "price_rs": round(x.rate_rs_per_h * hours)}
