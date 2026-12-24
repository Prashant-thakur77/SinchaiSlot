"""Who may say yes: scores the booking gate on sentences written by someone who had not seen its rules.

Each set is run once, untouched, the first time it is opened; that first score is kept in
reports/consent_first_runs.json and is never overwritten. The score of the rule as it is now stands beside it.

    python -m evals.consent           # score the current rule on every set
    python -m evals.consent --first   # record the first run of a set that has none yet
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST = ROOT / "reports" / "consent_first_runs.json"
SETS = {  # file -> the offer its sentences answer
    "consent_blind.json": {"window_start": "07:00", "window_end": "10:00", "price_rs": 109, "need_m3": 36},
    "consent_blind_2.json": {"window_start": "13:30", "window_end": "15:00", "price_rs": 72, "need_m3": 24},
}


def score(name: str) -> dict:
    from sinchai_api.agents.consent import consent, end_hours, offer_numbers

    raw = (ROOT / "evals" / "agents" / name).read_bytes()
    items, offer = json.loads(raw), SETS[name]
    booked = {x["id"]: consent(x["text"], "book_slot", offer_numbers(offer), end_hours(offer)) == "yes" for x in items}
    yes = [x for x in items if x["expect"] == "book"]
    no = [x for x in items if x["expect"] != "book"]
    return {
        "set": name, "sha256": hashlib.sha256(raw).hexdigest()[:16], "sentences": len(items),
        "wrong_bookings": sum(booked[x["id"]] for x in no), "must_not_book": len(no),
        "yes_understood": sum(booked[x["id"]] for x in yes), "real_yes": len(yes),
        "by_language": {lang: {"yes_understood": sum(booked[x["id"]] for x in yes if x["lang"] == lang),
                               "real_yes": sum(x["lang"] == lang for x in yes),
                               "wrong_bookings": sum(booked[x["id"]] for x in no if x["lang"] == lang)}
                        for lang in sorted({x["lang"] for x in items})},
        "asked_again": [x["text"] for x in yes if not booked[x["id"]]],
        "wrongly_booked": [x["text"] for x in no if booked[x["id"]]],
    }


def report() -> dict:
    first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
    names = [n for n in SETS if (ROOT / "evals" / "agents" / n).exists()]
    return {
        "label": "Sentences written without sight of the rule; labels not yet checked by a native Maithili or Bhojpuri "
                 "speaker. An answer that is not understood is asked again, never booked.",
        "first_run": {n: {k: v for k, v in first[n].items() if k not in ("asked_again", "wrongly_booked", "by_language")}
                      for n in names if n in first},
        "now": {n: score(n) for n in names},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", action="store_true")
    a = ap.parse_args()
    if a.first:
        first = json.loads(FIRST.read_text()) if FIRST.exists() else {}
        for n in SETS:
            if n not in first and (ROOT / "evals" / "agents" / n).exists():
                first[n] = score(n)
        FIRST.write_text(json.dumps(first, indent=2, ensure_ascii=False) + "\n")
    r = report()
    for n, x in r["now"].items():
        f = r["first_run"].get(n, {})
        print(f"{n}: wrong bookings {x['wrong_bookings']}/{x['must_not_book']}, yes understood {x['yes_understood']}/{x['real_yes']}"
              f" (first run: {f.get('wrong_bookings')}/{f.get('must_not_book')}, {f.get('yes_understood')}/{f.get('real_yes')})")


if __name__ == "__main__":
    main()
