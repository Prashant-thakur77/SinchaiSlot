"""The evening and the morning after: what makes the demo day a village that goes on.

A promise is a day, and most of them are not the day of the call. So the running pump has to live through the night:
* at sundown every farmer whose paid water did not come is told so, and when the rest comes (evening);
* in the morning the open bookings are carried over, the farmers who ring are answered by the rule of the yearly
  comparison, the day is planned, and everybody who was told "we will call at 6 with the hour" is called (next_morning).

The days are the six after the demo day, with their real sun and the forecast of the evening before (reports/week.json).
"""

from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta
from functools import cache
from typing import TYPE_CHECKING, Any

from sinchai_planner.promise import Field, promises, ready_in
from sinchai_schemas import constants as C

from . import db, resume
from .promise_live import (
    day_name,
    days_left,
    in_kattha,
    m3_per_kattha,
    outlook,
    part_in_time,
    promised_fields,
    water_ahead,
)

if TYPE_CHECKING:
    from .state import VillageState

COMING = "__coming__"  # Memory key: the next waterings of every field, and which of them are asked for at our pump
PART_TOLD = "part_told:"  # Memory key: the farmer of this field was called about a part of it, and is not called about it again
OTHER_WATER = "other_water:"  # Memory key: water bought from a diesel pump for this field today, m3
ENOUGH = 0.95  # a field with this much of its water counts as finished, here as in the yearly comparison
TELL_M3 = 2.0  # less than this is not worth a call


class LastDay(Exception):
    """There is no day after this one in the demo."""

    def __init__(self) -> None:
        super().__init__(f"The demo has {len(days())} days and this was the last one. Start the day again to go back to the first.")


@cache
def _sun() -> dict[str, dict]:
    from .settings import ROOT
    from .state import load_proof

    first = load_proof()["demo_day"]
    path = ROOT / "reports" / "week.json"
    later = json.loads(path.read_text()) if path.exists() else {}
    return {d["date"]: d for d in [first, *(later.get("days", []) if later.get("after") == first["date"] else [])]}


def days() -> list[str]:
    return list(_sun())


def first_day() -> str:
    return days()[0]


def sun_of(day: str) -> dict:
    """The sun, its forecast and the seven days before, for the demo day or one of those after it."""
    return _sun()[day]


def day_after(day: str) -> str | None:
    known = days()
    return known[known.index(day) + 1] if day in known[:-1] else None


# ---------------------------------------------------------------- sundown

def evening(st: VillageState, called: list[str]) -> None:
    """The sun is down: the neighbours' receipts are written, and whoever paid for water that did not come hears it now. `called`:
    bookings whose farmers were just told that the pump stood still."""
    from . import cluster

    for nb in cluster.neighbours().values():
        nb.ran(st)
    for pump in (st.pump_id, *st.neighbours):
        for farmer, change in _owed(st, pump, called):
            st.told[change["subject"]] = change
            st._ring(farmer, _owed_text(st, farmer, change), change)


def _owed(st: VillageState, pump: str, called: list[str]) -> list[tuple[db.Farmer, dict]]:
    out = []
    with db.session() as s:
        ahead = outlook(st, s, pump)
        for b in s.query(db.Booking).filter(db.Booking.day == st.day, db.Booking.pump_id == pump, db.Booking.paid.is_(True),
                                            db.Booking.status.in_(db.OPEN)).order_by(db.Booking.id).all():
            left = b.m3_requested - b.m3_delivered
            if left <= TELL_M3 or b.id in called:
                continue
            p = s.get(db.Plot, b.plot_id)
            came, rest = in_kattha(m3_per_kattha(p, b.m3_requested), b.m3_delivered, left)
            heard = st.told.get(b.id)
            due = not b.finish_by or b.finish_by <= st.day
            if not due and not (heard and heard.get("today_kattha", 0) > came):
                continue  # knows already that the rest comes later, and got today what was announced
            days = ahead.get(b.id)
            b.finish_by = day_name(max(days if days is not None else 1, 1), st.day)
            out.append((s.get(db.Farmer, b.farmer_id), {"kind": "owed", "subject": b.id, "household": b.farmer_id, "today_kattha": came, "rest_kattha": rest,
                                                             "rest_m3": round(left, 1), "finish_by": b.finish_by, "at_risk": days is None}))
        s.commit()
    return out


def _owed_text(st: VillageState, f: db.Farmer, c: dict) -> Any:
    from .agents import i18n

    lang = f.language
    text = i18n.say("callback_owed" if c["today_kattha"] else "callback_owed_all", lang, name=i18n.person(f.display_name.split()[0], lang), came=c["today_kattha"], rest=c["rest_kattha"],
                    day=i18n.day_word(c["finish_by"], st.day, lang))
    return text + " " + i18n.say("owed_or_money", lang) if c["at_risk"] else text


# ---------------------------------------------------------------- the next morning

def next_morning(st: VillageState) -> None:
    """The rest of this day runs, then the next one begins at 06:00. Raises LastDay when the demo has no further day."""
    from . import cluster
    from .agents import runtime

    new = day_after(st.day)
    if new is None:
        raise LastDay
    dusk = datetime.fromisoformat(f"{st.day}T18:01")
    if st.clock < dusk:
        st.advance((dusk - st.clock).total_seconds() / 60)
    cluster.neighbours()  # the night begins with every pump known
    with st.lock:
        carried = _carry(st, st.day, new)
        _new_sun(st, new)
        places = [x for pump in (st.pump_id, *st.neighbours) for x in _ring_up(st, pump)]
        for nb in st.neighbours.values():
            nb.plan, nb.actions, nb.seen = None, [], 0
        cluster.neighbours()
        st.plan = None
        st.solve_plan("the morning after")
        _call_with_the_hour(st, carried)
        for plot_id, days in places:
            st.offer_place(plot_id, days)
        _offer_parts(st)
        runtime.forget(db.VILLAGE.get())  # nobody is in the middle of a call at six in the morning
        st.bus.publish(st.clock.isoformat(), "morning", {"day": st.day})
        resume.save(st)


def _new_sun(st: VillageState, day: str) -> None:
    """The night passes at the pump, and what belonged to yesterday only is forgotten."""
    from .state import sun_arrays, water_budget

    st.clock = datetime.fromisoformat(f"{day}T05:59")
    st.day = day
    st.pv_actual, st.q10, st.q50, st.q90 = sun_arrays(sun_of(day))
    st.recent_days_m3 = list(sun_of(day)["recent_days_m3"])
    st._at_controller(st.edge.step)  # one look in the dark, so that no motor is thought to have run through the night
    st.edge.switches = []
    st.clock, st._slot_seen = datetime.fromisoformat(f"{day}T06:00"), -1
    st.expected = {"P10": st.q10.copy(), "P50": st.q50.copy(), "P90": st.q90.copy()}
    st.cloud_at, st.nowcasts = None, 0
    st.diffs, st.callbacks, st.before_restart = [], [], []
    for x in (st.told, st.times, st.dark_until, st.offers, st.released):
        x.clear()
    with db.session() as s:
        st.budget = water_budget(s, st.pump_id, day)


def _carry(st: VillageState, old: str, new: str) -> list[str]:
    """Open bookings go on under their own number, and every field needs what it needs on the new day. One transaction, so a
    server that stops in the middle finds the old day whole. Returns the bookings that were carried."""
    carried = []
    with db.session() as s:
        coming = s.get(db.Memory, ("H00", COMING))
        coming = coming.value if coming is not None else {}
        got: dict[str, float] = {}
        holds: set[str] = set()
        for b in s.query(db.Booking).filter(db.Booking.day == old).order_by(db.Booking.id).all():
            p = s.get(db.Plot, b.plot_id)
            got[b.plot_id] = got.get(b.plot_id, 0.0) + b.m3_delivered
            if b.status not in db.OPEN:
                continue
            if b.m3_delivered >= ENOUGH * b.m3_requested:
                b.status = "completed"
            elif not b.paid and min(x for x in (b.finish_by, p.need_by) if x) < new:
                b.status = "cancelled"  # never paid, and the crop has waited long enough
            else:
                b.day, b.slot_start, b.slot_end = new, None, None
                holds.add(b.plot_id)
                carried.append(b.id)
        for m in s.query(db.Memory).filter(db.Memory.key.startswith(OTHER_WATER, autoescape=True)).all():
            got[m.key[len(OTHER_WATER):]] = got.get(m.key[len(OTHER_WATER):], 0.0) + float(m.value)
            s.delete(m)
        soon = day_name(3, new)  # as at seeding: what falls due in the next three days is known to the phone already
        for p in s.query(db.Plot).all():
            if p.id in holds:
                continue
            left = p.need_m3 - got.get(p.id, 0.0)
            if p.need_by >= new and left > (1 - ENOUGH) * p.need_m3:
                p.need_m3 = round(left, 1)
                continue
            x = next((x for x in coming.get(p.id, []) if x["by"] > p.need_by and x["by"] >= new and x["day"] <= soon), None)
            if x is None:
                p.need_m3 = 0.0
            else:
                p.need_m3, p.need_by, p.crop, p.stage = x["m3"], x["by"], x["crop"], x["stage"]
        s.commit()
        st.no_place = [i for i in st.no_place if (p := s.get(db.Plot, i)) is not None and p.need_m3 > 0.5 and p.need_by >= new and i not in holds]
    return carried


def _ring_up(st: VillageState, pump: str) -> list[tuple[str, int]]:
    """The farmers who ring this pump this morning hear yes or no by the rule of the yearly comparison: behind everybody who holds
    a promise, and beside those who heard no before and can still wait. Returns the fields of these that have a place now, and in how
    many days they are full. They are called and not booked, because nobody is booked without a yes."""
    with db.session() as s:
        coming = s.get(db.Memory, ("H00", COMING))
        busy = {b.plot_id for b in s.query(db.Booking).filter(db.Booking.day == st.day, db.Booking.status.in_(db.OPEN))}
        rang = [p for pid, xs in sorted((coming.value if coming else {}).items()) if any(x["day"] == st.day and x["rings"] for x in xs)
                and pid not in busy and pid not in st.no_place and (p := s.get(db.Plot, pid)) is not None and p.pump_id == pump and p.need_m3 > 0.5
                and p.farmer_id not in st.joined.values()]  # a visitor who plays this farmer rings when they want
        wait = [p for i in st.no_place if (p := s.get(db.Plot, i)).pump_id == pump]
        held, water = promised_fields(st, s, pump), water_ahead(st)
        old, new = ([Field(p.id, p.need_m3, days_left(p.need_by, st.day), left_out_before=ps is wait) for p in ps] for ps in (wait, rang))
        yes = promises([*held, *old, *new], water, st.water_left(s, pump))
        promised = [*held, *(f for f in [*old, *new] if f.id in yes)]
        prefix = f"B{st.day[5:7]}{st.day[8:10]}" + ("" if pump == st.pump_id else pump)
        n = 0
        for p, f in zip(rang, new, strict=True):
            if f.id not in yes:
                st.no_place.append(p.id)
                s.add(db.Refusal(day=st.day, at="06:00", farmer_id=p.farmer_id, plot_id=p.id, pump_id=pump, crop=p.crop, m3=round(p.need_m3, 1),
                                 kattha=in_kattha(m3_per_kattha(p, p.need_m3), p.need_m3)[0], need_by=p.need_by))
                continue
            n += 1
            owner = s.get(db.Farmer, p.farmer_id).owner
            paid = pump == st.pump_id or owner or n % 3 != 0
            s.add(db.Booking(id=f"{prefix}{n:03d}", farmer_id=p.farmer_id, plot_id=p.id, pump_id=pump, day=st.day, m3_requested=round(p.need_m3, 1),
                             price_rs=0.0 if owner else round(p.need_m3 * C.get("sinchaislot_tariff_rs_per_m3"), 0), status="paid" if paid else "confirmed",
                             paid=paid, channel=("ivr", "whatsapp", "mitra", "ussd")[n % 4], finish_by=day_name(ready_in(f, promised, water) or 0, st.day)))
        s.commit()
        return [(f.id, ready_in(f, promised, water) or 0) for f in old if f.id in yes]


def _offer_parts(st: VillageState) -> None:
    """A field that is too big to be filled in time can still get a part. Who asks on the phone hears that with the no, and who
    heard no this morning hears it in one call: the first of each pump, because two offers would hold the same sun."""
    calls: dict[str, tuple[db.Plot, int, int]] = {}
    with db.session() as s:
        told = {m.key[len(PART_TOLD):]: m for m in s.query(db.Memory).filter(db.Memory.key.startswith(PART_TOLD, autoescape=True))}
        for pid in told.keys() - set(st.no_place):  # has water, or needs none any more
            s.delete(told[pid])
        for pid in st.no_place:
            p = s.get(db.Plot, pid)
            if p.pump_id in calls or pid in told:
                continue
            whole, part = in_kattha(m3_per_kattha(p, p.need_m3), p.need_m3)[0], part_in_time(st, s, p, p.need_m3)
            if part * 4 >= whole:  # less than a quarter is not worth carrying the pipe for
                calls[p.pump_id] = p, whole, part
                s.add(db.Memory(farmer_id=p.farmer_id, key=PART_TOLD + pid, value=st.day))
        s.commit()
    for p, whole, part in calls.values():
        st._call(p.farmer_id, "callback_part", {"kind": "part", "subject": p.id}, kattha=whole, part=part, day=p.need_by)


def _call_with_the_hour(st: VillageState, carried: list[str]) -> None:
    """"We will call at 6 tomorrow morning with the hour": this is that call, for every booking that went on overnight."""
    from . import cluster

    with db.session() as s:
        ahead = {bid: d for pump in (st.pump_id, *st.neighbours) for bid, d in outlook(st, s, pump).items()}
        calls = []
        for bid in carried:
            b = s.get(db.Booking, bid)
            f = s.get(db.Farmer, b.farmer_id)
            if b.pump_id == st.pump_id and st.stood_since is not None:
                st.waiting.append(bid)
                calls.append((f, None, {"kind": "stopped", "subject": bid, "household": f.id}))
                continue
            p, plan = s.get(db.Plot, b.plot_id), st.plan if b.pump_id == st.pump_id else cluster.neighbours()[b.pump_id].plan
            mine = [sp for sp in plan.slots if sp.action == f"req:{bid}"]
            left = b.m3_requested - b.m3_delivered
            today = min(sum(sp.water_m3.get("P50", 0.0) for sp in mine), left)
            rest = left - today if left - today > TELL_M3 else 0.0
            came_k, today_k, rest_k = in_kattha(m3_per_kattha(p, b.m3_requested), b.m3_delivered, today, rest)
            late = bool(b.finish_by) and b.finish_by < st.day
            if rest or late:
                days = ahead.get(bid)
                b.finish_by = day_name(0 if not rest else max(days_left(p.need_by, st.day) if days is None else days, 1), st.day)
            slots = [st.slot_label(sp.slot) for sp in mine]
            hours = {"start": slots[0], "end": st.slot_label(mine[-1].slot + 1)} if slots else {"start": None, "end": None}
            calls.append((f, b.paid, {"kind": "today" if slots else "tomorrow", "subject": bid, "household": f.id, "new_slots": slots, "hours": hours, "came_kattha": came_k,
                                      "today_kattha": came_k + today_k, "now_kattha": today_k, "rest_kattha": rest_k, "finish_by": b.finish_by or st.day, "late": late}))
        s.commit()
    for f, paid, c in calls:
        st.times[c["subject"]] = []  # what was said yesterday is not a time of today
        if c["kind"] == "stopped":
            st._call(f.id, "callback_stopped", c)
            continue
        st.told[c["subject"]] = c
        st._ring(f, _hour_text(st, f, c, bool(paid)), c)


def _hour_text(st: VillageState, f: db.Farmer, c: dict, paid: bool) -> Any:
    from .agents import i18n
    from .agents.saathi import spoken_range

    lang = f.language
    key = "morning_none" if not c["new_slots"] else "morning_part" if c["rest_kattha"] else "morning_full"
    text = i18n.say(key, lang, name=i18n.person(f.display_name.split()[0], lang), new=spoken_range(c["new_slots"], lang), today=c["now_kattha"],
                    rest=c["rest_kattha"], day=i18n.day_word(c["finish_by"], st.day, lang))
    if c["late"]:
        text += " " + i18n.say("morning_sorry", lang)
    return text if paid else text + " " + i18n.say("morning_unpaid", lang)


# ---------------------------------------------------------------- seeding

def coming_waterings(vil: Any, weather: Any, day: date, without: set[str]) -> dict[str, list[dict]]:
    """The waterings that the fields of one pump ask for in the days after `day`, for next_morning. About a third of them are
    asked for at our pump, as around the seven logged pumps; which ones is drawn once, at seeding."""
    from sinchai_sim.field import bought_here
    from sinchai_sim.village import demand_trace

    share, out = bought_here(), {}
    for r in demand_trace(vil, weather, day + timedelta(days=1), day + timedelta(days=len(days()) + 2)):
        if r.household not in without:
            out.setdefault(r.plot, []).append({"day": r.day.isoformat(), "by": r.deadline.isoformat(), "m3": round(r.gross_m3, 1), "crop": r.crop, "stage": r.stage,
                                               "rings": r.owner or random.Random(f"{r.plot} {r.day}").random() < share})
    return out

