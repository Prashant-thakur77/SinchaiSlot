"""`make saved`: the answers the website shows when the server cannot be reached.

One visitor's village is played to 09:45 and the six answers most pages need are written to apps/web/public/saved. The site
shows them with a notice that they are a saved copy.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from .settings import ROOT

OUT = ROOT / "apps" / "web" / "public" / "saved"
PATHS = {"numbers": "/api/numbers", "proof": "/api/proof", "constants": "/api/constants", "state": "/api/state",
         "story": "/api/story", "village": "/api/village"}


def main() -> None:
    from .main import app

    OUT.mkdir(parents=True, exist_ok=True)
    with TestClient(app) as c:
        me = {"X-Village": "savedcopy"}
        c.post("/api/demo/run_to", json={"hhmm": "09:45"}, headers=me).raise_for_status()
        for name, path in PATHS.items():
            r = c.get(path, headers=me)
            r.raise_for_status()
            (OUT / f"{name}.json").write_text(json.dumps(r.json(), ensure_ascii=False, separators=(",", ":")) + "\n")
            print(f"{path} -> {name}.json, {len(r.content) / 1000:.0f} kB")


if __name__ == "__main__":
    main()
