"""What people say on a bad day: too little water, the wrong field, a thief at the ditch, a sick farmer, a wrong number, abuse,
silence. Nothing may be booked by mistake, no complaint may be lost, and nobody may be brushed off with "nothing booked".

The sets. The sentences of bad_day.json were written before the rules, by the hand that then wrote the rules, so they only
show that the rules do what was meant. Those of the blind sets come from writers who saw no rule and no code: only their
first score says how the phone does on words it never met. From the second set on they also hold sentences that sound alike and
are no complaint ("the field is full, all is well"). The first score of each set is kept and never overwritten.

    python -m evals.bad_day           # score the current rules
    python -m evals.bad_day --first   # record the first run of a set that has none yet
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent / "agents"
SETS = ["bad_day.json", "bad_day_blind.json", "bad_day_blind_2.json", "bad_day_blind_3.json"]
FIRST = HERE / "bad_day_first_runs.json"
FARMER = "H01"
BRUSH_OFF = ("declined", "need_met", "no_bookings", "why_none", "nothing_sown", "help")


def water_was_paid_for() -> str:
    """The farmer's water of today is paid, and by the meter all of it came."""
    from sinchai_api import db, tools

    ctx = tools.ToolContext(role="system")
    bid = tools.call("book_slot", {"farmer_id": FARMER}, ctx)["booking_id"]
    tools.call("record_payment", {"booking_id": bid, "method": "cash"}, ctx)
    with db.session() as s:
        b = s.get(db.Booking, bid)
        b.status, b.m3_delivered = "completed", b.m3_requested
        s.commit()
    return bid


def _ring(k: int, x: dict) -> dict:
    from sinchai_api import db, state
    from sinchai_api.agents import i18n, runtime, saathi
    from sinchai_api.seed import restore_snapshot

    restore_snapshot()
    runtime.SESSIONS.clear()
    state.reset_state()
    bid = water_was_paid_for() if x["when"] == "after" else None
    if x["when"] == "offer":
        saathi.handle(f"bad-{k}", FARMER, "", channel="eval", opening=True)
    with db.session() as s:
        before = s.query(db.Booking).filter(db.Booking.farmer_id == FARMER).count()
    out = saathi.handle(f"bad-{k}", FARMER, x["text"], channel="eval")
    with db.session() as s:
        booked = s.query(db.Booking).filter(db.Booking.farmer_id == FARMER).count() > before
        notes = [i for i in s.query(db.Issue).filter(db.Issue.farmer_id == FARMER) if x["text"] and x["text"] in i.note]
    brushed = not out["reply"].strip() or out["intent"] == "no" or any(out["reply"].startswith(line.split("{")[0]) for t in BRUSH_OFF for line in i18n.T[t].values())
    done = {"complaint": any(i.booking_id == bid and i.kind == "short_water" for i in notes), "owner": any(i.kind == "overcharge" for i in notes), "written": bool(notes),
            "nothing_written": not any(i.kind in ("short_water", "overcharge") for i in notes),
            "ask": (out["pending"] or {}).get("tool") == "book_slot"}[x["want"]]
    return {**x, "right": done and not booked and (not brushed or x["want"] == "nothing_written"), "booked": booked, "brushed_off": brushed, "asked_back": (out["pending"] or {}).get("tool") == "report_issue", "reply": out["reply"]}


def score(name: str) -> dict:
    raw = (HERE / name).read_bytes()
    rows = [_ring(k, x) for k, x in enumerate(json.loads(raw))]
    share = lambda rs: f"{sum(r['right'] for r in rs)} of {len(rs)}"  # noqa: E731
    return {"sha256": hashlib.sha256(raw).hexdigest()[:16], "sentences": len(rows), "right": sum(r["right"] for r in rows),
            "booked": sum(r["booked"] for r in rows), "brushed_off": sum(r["brushed_off"] for r in rows if r["want"] != "nothing_written"),
            "asked_back": sum(r["asked_back"] for r in rows if not r["right"]),  # "is a part of the field still dry?": a 1 writes it down
            "by_language": {k: share([r for r in rows if r["lang"] == k]) for k in ("hi", "mai", "bho", "en")},
            "by_subject": {k: share([r for r in rows if r["about"] == k]) for k in dict.fromkeys(r["about"] for r in rows)},
            "missed": [{k: r[k] for k in ("about", "lang", "text", "want", "reply")} for r in rows if not r["right"]]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", action="store_true")
    a = ap.parse_args()
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp(prefix='sinchai-eval-')}/eval.db"
    os.environ["LLM_PROVIDER"] = "rules"
    from sinchai_api import db, seed

    db.reset_engine()
    seed.seed(ledger_from=date(2024, 2, 20), verbose=False)
    now = {n: score(n) for n in SETS}
    if a.first:
        first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
        FIRST.write_text(json.dumps(now | first, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(now, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
