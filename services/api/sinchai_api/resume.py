"""The running day of the shared village survives a restart.

A village that starts begins at 06:00 of the demo day, and visitors' villages are copied from that morning. So a
restart first takes the running day out of the database (bookings, receipts, money, complaints), starts the morning
as always, and then puts the day back at the minute it had reached. What was taken out is written down before anything
is deleted, so a second crash in between loses nothing either.
"""

from __future__ import annotations

import logging
from contextlib import suppress
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

import numpy as np
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError

from . import db, ledger_service

if TYPE_CHECKING:
    from .state import VillageState

log = logging.getLogger("sinchai.resume")
CLOCK, ROWS = "__running_day__", "__rows_of_the_day__"
EDGE = ("delivered_m3", "told_m3", "kwh_by_booking", "run_start", "drive_m3", "estimated", "budget_used_m3", "held", "tripped", "stop_n")


def save(st: VillageState) -> None:
    """Note how far the shared village has come. Called at every half hour and whenever the plan or a receipt changes."""
    if db.VILLAGE.get() is not None or st.edge is None:
        return
    note = {"day": st.day, "clock": st.clock.isoformat(), "no_place": list(st.no_place), "released": sorted(st.released), "times": st.times,
            "expected": {k: [float(x) for x in v] for k, v in st.expected.items()}, "cloud_at": st.cloud_at, "nowcasts": st.nowcasts,
            "actions": [sp.action for sp in st.plan.slots] if st.plan else [],
            "neighbours": {k: {"actions": n.actions, "seen": n.seen} for k, n in st.neighbours.items()},
            "evening_of": st.evening_of, "stood_since": st.stood_since.isoformat() if st.stood_since else None, "edge": {k: getattr(st.edge, k) for k in EDGE}}
    try:
        with db.session() as s:
            s.merge(db.Memory(farmer_id="H00", key=CLOCK, value=note))
            s.commit()
    except SQLAlchemyError:  # the day goes on; the next half hour tries again
        log.exception("the state of the day could not be saved")


def _plain(row: Any) -> dict:
    out = {c.key: getattr(row, c.key) for c in inspect(type(row)).columns}
    return {k: {"t": v.isoformat()} if isinstance(v, date) else v for k, v in out.items()}


def _back(table: Any, row: dict) -> Any:
    kinds = {c.key: c.type.python_type for c in inspect(table).columns}
    return table(**{k: kinds[k].fromisoformat(v["t"]) if isinstance(v, dict) and set(v) == {"t"} else v for k, v in row.items() if k in kinds})


def _seeded(s: Any) -> dict | None:
    m = s.get(db.Memory, ("H00", "__demo_snapshot__"))
    return m.value if m else None


def take() -> dict | None:
    """The running day, or None when the village still stands at its first morning."""
    from . import morning

    with db.session() as s:
        if (m := s.get(db.Memory, ("H00", ROWS))) is not None:  # the last start was cut short after taking the day out
            return m.value
        note, snap = s.get(db.Memory, ("H00", CLOCK)), _seeded(s)
        if note is None or snap is None or not note.value.get("clock"):
            return None
        rows = {
            "Booking": s.query(db.Booking), "LedgerRow": s.query(db.LedgerRow).filter(db.LedgerRow.seq > snap["ledger_seq"]),
            "Memory": s.query(db.Memory).filter(~db.Memory.key.startswith("__", autoescape=True)),
            "Credit": s.query(db.Credit).filter(~db.Credit.booking_id.like("HIST-%")), "Issue": s.query(db.Issue), "Refusal": s.query(db.Refusal),
            "Maintenance": s.query(db.Maintenance).filter(db.Maintenance.note.notlike("%(simulated history)"))}
        day = {"note": note.value, "head": ledger_service.head(s), "balances": {f.id: f.balance_rs for f in s.query(db.Farmer)},
               "sellers": {x.id: x.agent_bookings for x in s.query(db.Seller)},
               "needs": {p.id: [p.need_m3, p.need_by, p.crop, p.stage] for p in s.query(db.Plot)},
               "soil": [{"id": p.id, "taw_mm_per_m": p.taw_mm_per_m, "soil_card": p.soil_card}
                        for p in s.query(db.Plot).filter(db.Plot.taw_mm_per_m.isnot(None))],
               "rows": {k: [_plain(r) for r in q.all()] for k, q in rows.items()}}
        fresh = note.value["day"] == morning.first_day() and note.value["clock"][11:16] == "06:00"
        if fresh and len(day["rows"]["Booking"]) == len(snap["bookings"]) and not day["rows"]["Issue"] and not day["rows"]["LedgerRow"]:
            return None
        s.merge(db.Memory(farmer_id="H00", key=ROWS, value=day))
        s.commit()
        return day


def put_back(day: dict) -> None:
    """The rows first, then the pump: its clock, what it has pumped for whom, and a fresh plan for the rest of the day."""
    from . import morning, state

    with ledger_service.WRITING, db.session() as s:
        s.query(db.Booking).delete()
        s.query(db.Memory).filter(~db.Memory.key.startswith("__", autoescape=True)).delete(synchronize_session=False)
        if "Refusal" in day["rows"]:  # the morning wrote its own
            s.query(db.Refusal).delete()
        s.flush()
        for name, rows in day["rows"].items():
            for r in rows:
                s.add(_back(getattr(db, name), r))
            s.flush()
        ledger_service.set_head(s, day["head"])
        for fid, rs in day["balances"].items():
            if (f := s.get(db.Farmer, fid)) is not None:
                f.balance_rs = rs
        for sid, n in day.get("sellers", {}).items():
            if (x := s.get(db.Seller, sid)) is not None:
                x.agent_bookings = n
        for pid, (m3, by, crop, stage) in day.get("needs", {}).items():
            if (p := s.get(db.Plot, pid)) is not None:
                p.need_m3, p.need_by, p.crop, p.stage = m3, by, crop, stage
        for x in day["soil"]:
            if (p := s.get(db.Plot, x["id"])) is not None:
                p.taw_mm_per_m, p.soil_card = x["taw_mm_per_m"], x["soil_card"]
        s.commit()
    that = day["note"].get("day")
    st = state.reset_state(going_on=lambda st: _go_on(st, day["note"]), day=that if that in morning.days() else None)
    with db.session() as s:
        s.query(db.Memory).filter(db.Memory.key == ROWS).delete()
        s.commit()
    log.warning("the day of %s goes on at %s", st.day, st.clock.strftime("%H:%M"))


def _go_on(st: VillageState, note: dict) -> None:
    """Runs before the first plan of the restarted server."""
    from .cluster import Neighbour

    if note.get("day") != st.day or st.edge is None:
        return
    with db.session() as s:
        mine = s.query(db.LedgerRow).filter(db.LedgerRow.pump_id == st.pump_id, db.LedgerRow.start >= st.day,
                                            db.LedgerRow.start < f"{st.day}T23:59").all()
        got = {b.id: b.m3_delivered for b in s.query(db.Booking).filter(db.Booking.day == st.day, db.Booking.pump_id == st.pump_id)}
    st.clock = max([datetime.fromisoformat(note["clock"]), *(datetime.fromisoformat(r.end) for r in mine)])  # a receipt may be newer
    st.before_restart = list(note.get("actions") or [])
    st.neighbours = {k: Neighbour(k, actions=list(n["actions"]), seen=n["seen"]) for k, n in (note.get("neighbours") or {}).items()}
    st.no_place, st.released = list(note["no_place"]), set(note["released"])
    st.times = dict(note.get("times") or {})
    st.expected = {k: np.array(v) for k, v in note["expected"].items()}
    st.cloud_at, st.nowcasts = note["cloud_at"], note["nowcasts"]
    st.evening_of = note.get("evening_of", "")
    st.stood_since = datetime.fromisoformat(note["stood_since"]) if note.get("stood_since") else None
    st._slot_seen = st.slot_index()
    for k in EDGE:
        with suppress(KeyError):
            setattr(st.edge, k, note["edge"][k])
    for bid, m3 in got.items():
        st.edge.delivered_m3[bid] = max(st.edge.delivered_m3.get(bid, 0.0), m3)
    for r in mine:
        if r.kind == "water":
            st.budget.used_m3[_season(r.start)] += r.m3


def _season(start: str) -> str:
    from sinchai_jal.budget import season_of

    return season_of(date.fromisoformat(start[:10]))
