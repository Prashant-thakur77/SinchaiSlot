"""`make saved`: the answers the website shows when the server cannot be reached.

One visitor's village is played to 09:45 and the answers the pages need are written to apps/web/public/saved. The site shows
them with a notice that they are a saved copy. Which page asks for which file stands in apps/web/src/lib/api.ts.
The village is seeded afresh in a database of its own, so the copy never holds receipts from an older version (about a minute).
"""

from __future__ import annotations

import json
import os
import tempfile

from fastapi.testclient import TestClient

from .settings import ROOT

OUT = ROOT / "apps" / "web" / "public" / "saved"
PATHS = {
    "numbers": "/api/numbers", "proof": "/api/proof", "constants": "/api/constants", "state": "/api/state",
    "story": "/api/story", "village": "/api/village", "village-all": "/api/village?pump=all", "scale": "/api/scale",
    "budget": "/api/budget", "bookings": "/api/bookings", "callbacks": "/api/channels/callbacks", "issues": "/api/issues",
    "issues-owner": "/api/issues?owner=1", "events": "/api/events/recent?limit=400", "traces": "/api/traces?limit=80",
    "drive": "/api/drive", "calibration": "/api/drive/calibration", "changeover": "/api/drive/changeover",
    "faults": "/api/drive/faults", "doctor": "/api/doctor", "firmware": "/api/firmware", "design": "/api/design",
    "retrofit": "/api/retrofit", "pilot": "/api/pilot", "evals": "/api/evals", "cluster": "/api/cluster",
    "recharge": "/api/cluster/recharge",
    **{f"passport-{p}": f"/api/pumps/{p}/passport" for p in ("P1", "P2", "P3")},
    **{f"ledger-{k or 'all'}": "/api/ledger?limit=60" + (f"&kind={k}" if k else "") for k in ("water", "mill", "chaff", "")},
}


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        os.environ["DATABASE_URL"] = f"sqlite:///{d}/saved.db"
        write()


def write() -> None:
    from .main import app  # only now: the app takes its database from the settings when it is first asked for

    OUT.mkdir(parents=True, exist_ok=True)
    with TestClient(app) as c:
        me = {"X-Village": "savedcopy"}
        # A farmer calls and asks for the price, so the page with the steps of the assistant has something to show.
        call = c.post("/api/channels/ivr/missed_call", json={"farmer_id": "H01"}, headers=me).json()
        c.post("/api/channels/ivr/say", json={"session_id": call["session_id"], "text": "कतेक लागत?"}, headers=me).raise_for_status()
        c.post("/api/demo/run_to", json={"hhmm": "09:45"}, headers=me).raise_for_status()
        for name, path in PATHS.items():
            r = c.get(path, headers=me)
            r.raise_for_status()
            answer = r.json()
            if name == "state":
                del answer["server_since"]  # of the process that wrote the copy; the page would think its server was started again
            (OUT / f"{name}.json").write_text(json.dumps(answer, ensure_ascii=False, separators=(",", ":")) + "\n")
            print(f"{path} -> {name}.json, {len(r.content) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
