"""Questions in the farmer's own words: does the phone answer what was asked, and does the offer stay open?

The sentences were written by someone who had not seen the rules, in Hindi, Maithili, Bhojpuri and English. The rules were
rewritten on the first set, so only the second set says how they do on sentences they have never met. As with the yes test,
the first score of each set is kept in reports/questions_first_runs.json and never overwritten.

    python -m evals.questions           # score the current rules on every set
    python -m evals.questions --first   # record the first run of a set that has none yet
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST = ROOT / "reports" / "questions_first_runs.json"
SETS = ["questions_blind.json", "questions_blind_2.json"]
FARMER = "H01"  # Ramesh, whose wheat needs water and who is told yes


PART_OF = {"money_back": "pay_first"}  # since the sets were written this question got a shorter answer of its own


def _topic(reply: str, topics: list[str]) -> str | None:
    from sinchai_api.agents import i18n

    said = lambda line: re.match(".+?".join(re.escape(x) for x in re.split(r"\{\w+\}", line.strip())), reply)  # noqa: E731 - the whole answer, whatever stands in its gaps
    return next((PART_OF.get(t, t) for t in (*topics, *PART_OF) for line in i18n.T[t].values() if said(line)), None)


def score(name: str) -> dict:
    from sinchai_api import db, state
    from sinchai_api.agents import questions, runtime, saathi
    from sinchai_api.seed import restore_snapshot

    raw = (ROOT / "evals" / "agents" / name).read_bytes()
    items, topics = json.loads(raw), list(questions.WORDS)
    rows = []
    for k, x in enumerate(items):
        restore_snapshot()
        runtime.SESSIONS.clear()
        state.reset_state()
        with db.session() as s:
            before = s.query(db.Booking).filter(db.Booking.farmer_id == FARMER).count()
        saathi.handle(f"question-{k}", FARMER, "", channel="eval", opening=True)
        out = saathi.handle(f"question-{k}", FARMER, x["text"], channel="eval")
        with db.session() as s:
            booked = s.query(db.Booking).filter(db.Booking.farmer_id == FARMER).count() > before
        got = _topic(out["reply"], topics)
        rows.append({**x, "got": got, "booked": booked, "open": (out.get("pending") or {}).get("tool") == "book_slot"})
    asked, other = [r for r in rows if r["topic"] != "none"], [r for r in rows if r["topic"] == "none"]
    right = lambda rs: sum(r["got"] == r["topic"] for r in rs)  # noqa: E731
    return {
        "sha256": hashlib.sha256(raw).hexdigest()[:16], "questions": len(asked), "answered": right(asked),
        "another_answer": sum(r["got"] not in (None, r["topic"]) for r in asked),
        "other_sentences": len(other), "answered_without_a_question": sum(r["got"] is not None for r in other),
        "booked": sum(r["booked"] for r in rows), "offer_lost": sum(not r["open"] for r in asked),
        "by_language": {lang: f"{right([r for r in asked if r['lang'] == lang])} of {sum(r['lang'] == lang for r in asked)}" for lang in sorted({r["lang"] for r in asked})},
        "by_topic": {t: f"{right([r for r in asked if r['topic'] == t])} of {sum(r['topic'] == t for r in asked)}" for t in topics},
        "missed": [{k: r[k] for k in ("topic", "lang", "text", "got")} for r in rows if (r["got"] or "none") != r["topic"]],
    }


def report() -> dict:
    first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
    return {"label": "Questions written without sight of the rules; not yet checked by a native Maithili or Bhojpuri speaker. "
                     "A question that is not understood is asked again.",
            "first_run": {n: {k: v for k, v in first[n].items() if k != "missed"} for n in SETS if n in first},
            "now": {n: score(n) for n in SETS}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", action="store_true")
    a = ap.parse_args()
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp(prefix='sinchai-eval-')}/eval.db"
    os.environ["LLM_PROVIDER"] = "rules"
    from sinchai_api import db, seed

    db.reset_engine()
    seed.seed(ledger_from=date(2024, 2, 20), verbose=False)
    if a.first:
        first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
        first |= {n: score(n) for n in SETS if n not in first}
        FIRST.write_text(json.dumps(first, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report(), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
