"""Today's real sky for the website. The page never waits for the weather services: it always gets the last good answer at
once, and a background thread fetches a new one when that answer is more than an hour old. The first answer after a fresh
start is the copy in services/data/snapshots/today_last.json, with the day it was made."""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .settings import ROOT, settings

log = logging.getLogger("sinchai.sky")
COPY = ROOT / "services" / "data" / "snapshots" / "today_last.json"
IST = ZoneInfo("Asia/Kolkata")
FRESH_S, RETRY_S, DAYS = 3600.0, 600.0, 30

_lock = threading.Lock()
_last: dict | None = None
_next_try = 0.0  # time.monotonic() before which nobody asks the weather services again
_worker: threading.Thread | None = None


def fetch() -> dict:
    """Ask the weather services now. Raises when they do not answer or answer nonsense."""
    from sinchai_data import live
    from sinchai_planner import today

    now = datetime.now(IST)
    first, yesterday = (now - timedelta(days=DAYS)).date(), (now - timedelta(days=1)).date()
    with live.client(timeout=20.0) as cl:
        sky = live.forecast_today(cl)
        ahead = live.day_ahead(cl, str(first), str(yesterday)).join(live.seen(cl, str(first), str(yesterday)))
    out = today.report(ahead, sky, json.loads(today.MODEL.read_text()))
    return {**out, "as_of": now.isoformat(timespec="minutes")}


def _refresh() -> None:
    global _last, _next_try
    try:
        out, wait = fetch(), FRESH_S
    except Exception as e:  # noqa: BLE001 - whatever is wrong with the outside world, the page keeps its last answer
        log.warning("the weather services gave no usable answer: %s", e)
        out, wait = None, RETRY_S
    with _lock:
        _last = out or _last
        _next_try = time.monotonic() + wait


def latest() -> dict | None:
    """The last good answer, or None when there has never been one."""
    global _last, _next_try, _worker
    with _lock:
        if _last is None:
            try:
                _last = json.loads(COPY.read_text())
            except (OSError, ValueError):
                _last = None
        if settings().live_sky and time.monotonic() >= _next_try and not (_worker and _worker.is_alive()):
            _worker = threading.Thread(target=_refresh, name="sky", daemon=True)
            _worker.start()
        if _last is None:
            return None
        return {**_last, "today": _last["date"] == str(datetime.now(IST).date())}


def main() -> None:
    COPY.write_text(json.dumps(fetch(), ensure_ascii=False, separators=(",", ":")) + "\n")
    print(COPY.read_text()[:300])


if __name__ == "__main__":
    main()
