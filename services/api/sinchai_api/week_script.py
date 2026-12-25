"""`python -m sinchai_api.week_script`: the running village lives seven days in a row, in-process, and says what it promised and kept.

Day one is the demo day with Ramesh's call. On every later morning the farmers who ring are answered by the same code, and whoever
is called about a free place says yes. In the middle of the fourth day the server is stopped and started again. A promise is the day
that a farmer was told when they booked; it is kept when 95% of the water had come by the evening of that day.
"""

from __future__ import annotations

import json
from datetime import datetime

from . import cluster, db, ledger_service, morning, resume, state, tools
from .agents import runtime, saathi
from .settings import ROOT

SYSTEM = tools.ToolContext(role="system", channel="ivr")


def _ramesh_rings() -> None:
    saathi.handle("week", "H01", "", channel="ivr", opening=True)
    r = saathi.handle("week", "H01", "हँ, बुक करू", channel="ivr")
    booked = next(c for c in r["tool_calls"] if c["tool"] == "book_slot" and c["confirmed"])
    tools.call("record_payment", {"booking_id": booked["result"]["booking_id"], "method": "cash"}, tools.ToolContext(role="operator"))


def _restart() -> state.VillageState:
    """What main.py does when the server stops and starts: the running day out of the database, the first morning, and the day put back."""
    from .seed import restore_snapshot

    resume.save(state.get_state())
    day = resume.take()
    restore_snapshot()
    state.reset_state()
    cluster.neighbours()
    assert day is not None
    resume.put_back(day)
    cluster.neighbours()
    return state.get_state()


def play(restart_on: int | None = 4, say: bool = False) -> dict:
    from .seed import restore_snapshot

    runtime.SESSIONS.clear()
    restore_snapshot()
    st = state.reset_state()
    cluster.neighbours()
    _ramesh_rings()
    told: dict[str, str] = {}  # booking -> the day its farmer was promised first
    kept: dict[str, bool] = {}
    out = []
    for n, day in enumerate(morning.days(), start=1):
        places = [c["farmer_id"] for c in st.callbacks if c["change"]["kind"] == "place"]
        for f in places:
            r = tools.call("book_slot", {"farmer_id": f}, SYSTEM)
            if r.get("booked") and not r.get("own_pump"):
                tools.call("record_payment", {"booking_id": r["booking_id"], "method": "upi"}, SYSTEM)
        with db.session() as s:
            today = [b for b in s.query(db.Booking).filter(db.Booking.day == day).order_by(db.Booking.id) if b.paid]
            new = [b for b in today if b.id not in told]
            told |= {b.id: b.finish_by or day for b in new}
            no = s.query(db.Refusal).filter(db.Refusal.day == day).count()
        rung = 0
        if n == restart_on:
            st.advance((datetime.fromisoformat(f"{day}T12:10") - st.clock).total_seconds() / 60)
            rung, st = len(st.callbacks), _restart()
            assert st.day == day
        st.advance((datetime.fromisoformat(f"{day}T18:30") - st.clock).total_seconds() / 60)
        with db.session() as s:
            for b in s.query(db.Booking).filter(db.Booking.day == day, db.Booking.paid.is_(True)):
                if b.m3_delivered >= morning.ENOUGH * b.m3_requested and b.id not in kept:
                    kept[b.id] = day <= told[b.id]
                elif day >= told[b.id]:
                    kept.setdefault(b.id, False)
            rows = s.query(db.LedgerRow).filter(db.LedgerRow.start >= day, db.LedgerRow.start < f"{day}T23:59", db.LedgerRow.kind == "water").all()
        row = {"day": day, "carried_over": len(today) - len(new), "new_yes": len(new), "told_no": no, "called_for_a_free_place": len(places),
               "finished": sum(b.status == "completed" for b in _of(day)), "water_m3": round(sum(r.m3 for r in rows), 1),
               "calls": rung + len(st.callbacks), "plans": st.plan_version, "restarted": n == restart_on}
        out.append(row)
        if say:
            print(f"{day}  carried over {row['carried_over']}, new yes {row['new_yes']}, no {row['told_no']}, free places called {len(places)}, "
                  f"finished {row['finished']}, {row['water_m3']:.0f} m³, {row['calls']} calls" + (", server restarted at 12:10" if row["restarted"] else ""))
        if n < len(morning.days()):
            morning.next_morning(st)
    with db.session() as s:
        ok = ledger_service.verify(s)["ok"]
    due = {b: k for b, k in kept.items()}
    open_at_the_end = sorted(set(told) - set(due))
    return {"generated_by": "python -m sinchai_api.week_script", "label": "SIMULATED farmers on seven real days in a row, three pumps, one restart of the server",
            "days": out, "promised": len(told), "due_in_the_week": len(due), "kept": sum(due.values()), "late": sorted(b for b, k in due.items() if not k),
            "still_open": open_at_the_end, "told_no": sum(x["told_no"] for x in out), "receipts_verify": ok}


def _of(day: str) -> list[db.Booking]:
    with db.session() as s:
        return s.query(db.Booking).filter(db.Booking.day == day).all()


def main() -> None:
    db.init_db()
    with db.session() as s:
        empty = s.query(db.Farmer).count() == 0 or s.get(db.Memory, ("H00", morning.COMING)) is None
    if empty or db.schema_outdated():
        from .seed import seed
        seed(verbose=False)
    out = play(say=True)
    (ROOT / "reports" / "week_live.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{out['promised']} promises, {out['kept']} of {out['due_in_the_week']} that were due kept by the day told, late: {', '.join(out['late']) or 'none'}; "
          f"{out['told_no']} told no; receipts verify: {out['receipts_verify']}")


if __name__ == "__main__":
    main()
