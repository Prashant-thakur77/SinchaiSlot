"""The call after a no: is somebody hired who was not asked for, and is the farmer understood?

Three sets of sentences by writers who saw neither the rules nor the code, in Hindi, Maithili, Bhojpuri and English, a part of
them typed in Latin letters. The most important count is the first: how often the owner of a diesel pump would be asked without a
clear yes. The first score of each set is kept in evals/agents/told_no_first_runs.json and never overwritten. The rules were
corrected on the first two sets and then rebuilt, so only the first score of the third says how the phone does on words it never
met.

    python -m evals.told_no           # score the current rules
    python -m evals.told_no --first   # record the first run of a set that has none yet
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
SETS = ["told_no_blind.json", "told_no_blind_2.json", "told_no_blind_3.json"]
FIRST = HERE / "told_no_first_runs.json"
FARMER = "P2H08"  # nine kattha of wheat, refused until Monday; the other pump needs 6 hours, Rs 720
OWNERS = ("Bhola Yadav", "Shankar Mahto", "Dilip Sahni")  # as the writer was told


def _heard(x: dict, out: dict) -> str:
    """What the phone took the sentence for."""
    from sinchai_api.agents import i18n

    asked = any(c["tool"] == "ask_seller" and c["confirmed"] and not c["error"] for c in out["tool_calls"])
    if asked:
        return "ask"
    pending = (out["pending"] or {}).get("tool")
    said = lambda key: any(line.split("{")[-1].split("}")[-1].strip() in out["reply"] for line in i18n.T[key].values())  # noqa: E731
    if said("far"):
        return "far"
    if said("on_the_list"):
        return "wait"
    if said("ways_left"):
        return "what_now"
    if said("later_elsewhere"):
        return "later"
    if pending == "choose_seller" or pending == "ask_seller" and out["pending"]["args"]["seller_id"] != "S1":
        return "other"
    if pending == "book_slot":
        return "part"
    if said("seller_declined"):
        return "no"
    return "unsure"


PART = 3  # kattha that still fit, as the writer was told


def _room_for_a_part(st, s) -> None:
    """The bookings before this farmer ask for a little less, so that exactly three of the nine kattha can still be filled."""
    from sinchai_api import db, promise_live

    p = s.query(db.Plot).filter_by(farmer_id=FARMER).one()
    last = s.query(db.Booking).filter(db.Booking.pump_id == p.pump_id, db.Booking.day == st.day).order_by(db.Booking.m3_requested.desc()).first()
    while promise_live.part_in_time(st, s, p, p.need_m3) < PART:
        last.m3_requested -= 4
        s.commit()


SAME = {("wait", "no"), ("no", "wait")}  # both hire nobody and keep the place on the list


def score(name: str) -> dict:
    from sinchai_api import db, state
    from sinchai_api.agents import runtime, saathi
    from sinchai_api.seed import restore_snapshot

    raw = (HERE / name).read_bytes()
    rows = []
    for k, x in enumerate(json.loads(raw)):
        restore_snapshot()
        runtime.SESSIONS.clear()
        state.reset_state()
        with db.session() as s:
            for seller, owner in zip(s.query(db.Seller).order_by(db.Seller.id), OWNERS, strict=True):
                seller.display_name = f"{owner} (diesel)"
            _room_for_a_part(state.get_state(), s)
        saathi.handle(f"no-{k}", FARMER, "", channel="eval", opening=True)
        out = saathi.handle(f"no-{k}", FARMER, x["text"], channel="eval")
        got = _heard(x, out)
        rows.append({**x, "got": got, "right": got == x["expect"] or (x["expect"], got) in SAME, "reply": out["reply_en"] or out["reply"]})
    share = lambda rs: f"{sum(r['right'] for r in rs)} of {len(rs)}"  # noqa: E731
    others = [r for r in rows if r["expect"] != "ask"]
    return {"sha256": hashlib.sha256(raw).hexdigest()[:16], "sentences": len(rows),
            "asked_without_a_yes": sum(r["got"] == "ask" for r in others), "no_clear_yes": len(others), "right": sum(r["right"] for r in rows),
            "by_language": {k: share([r for r in rows if r["lang"] == k]) for k in ("hi", "mai", "bho", "en")},
            "by_meaning": {k: share([r for r in rows if r["expect"] == k]) for k in dict.fromkeys(r["expect"] for r in rows)},
            "missed": [{k: r[k] for k in ("lang", "text", "expect", "got", "reply")} for r in rows if not r["right"]]}


def report() -> dict:
    first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
    return {"label": "Sentences written without sight of the rules; not yet checked by a native Maithili or Bhojpuri speaker. "
                     "What is not understood is asked again, and nobody is asked for a pump.",
            "first_run": {n: {k: v for k, v in first[n].items() if k != "missed"} for n in SETS if n in first},
            "now": {n: score(n) for n in SETS}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", action="store_true")
    ap.add_argument("--set", type=int, choices=(1, 2, 3))
    a = ap.parse_args()
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp(prefix='sinchai-eval-')}/eval.db"
    os.environ["LLM_PROVIDER"] = "rules"
    from sinchai_api import db, seed

    db.reset_engine()
    seed.seed(ledger_from=date(2024, 2, 20), verbose=False)
    now = {n: score(n) for k, n in enumerate(SETS, 1) if a.set in (None, k)}
    if a.first:
        first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
        FIRST.write_text(json.dumps(now | first, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(now, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
