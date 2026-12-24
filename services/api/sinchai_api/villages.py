"""A private village for every visitor of the hosted demo.

Everyone used to share one simulated day: one visitor moving the clock moved it under everybody else. Now a
visitor's requests carry a village code (cookie, `X-Village` header or `?village=`), and the first one opens a copy
of the seeded village: its own SQLite file, clock, pump, plan, receipts and agent sessions. Two devices that carry
the same code share a village, which is how a phone joins the screen on the wall.

Requests with no code (curl, the MCP server, scripts, tests) use the base village, as before. Private villages are
disposable: when MAX_VILLAGES is reached, the one nobody has used for longest makes room, but one address that opens
many loses its own first. A village that is answering a request right now is never dropped; if all of them are, the
newcomer is asked to try again.
"""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs
from weakref import WeakValueDictionary

from sqlalchemy import create_engine, event, insert, select
from sqlalchemy.orm import sessionmaker

from . import db, resume
from .guard import Busy, trim
from .settings import settings

if TYPE_CHECKING:
    from .state import VillageState

log = logging.getLogger("sinchai.villages")
CODE = re.compile(r"^[a-z0-9]{6,12}\Z")
CLOSED = "village_closed"  # last event of a stream
IN_USE_S = 30 * 60  # a village used this recently is given up last
KEEP_OFFERS = 30  # price offers held per village; each one holds a whole plan
KEEP_FILE_S = 90  # a village that is dropped while it still answers a request keeps its file this long
FINISH_S = 5.0  # a reset waits this long for the requests that are being answered
SKIP_TABLES = {"telemetry", "agent_runs", "tool_calls"}  # other people's typing and the live edge's log stay out


@dataclass
class Village:
    code: str
    path: Path
    engine: Any
    make_session: Any
    state: VillageState | None = None
    phones: Any = None  # this village's phone simulators (main.py)
    who: str = ""  # the address that opened it
    opened: float = field(default_factory=time.time)
    used: float = field(default_factory=time.monotonic)


_open: dict[str, Village] = {}
_who: ContextVar[str] = ContextVar("who", default="")  # the address of the request that is being answered
_lock = threading.RLock()
_active: Counter[str] = Counter()  # requests being answered, by village code
_queued: Counter[str | None] = Counter()  # of these, the ones that wait for the clock
_dropped: list[tuple[float, Any, Path]] = []  # (when it may go, engine, file) of villages dropped in the middle of a request
_clocks: WeakValueDictionary[str | None, Any] = WeakValueDictionary()
_dir: Path | None = None
_template: Path | None = None
_servers = 0  # running apps in this process that use the folder (more than one only in tests)


def _engine(path: Path):
    # One idle connection per village keeps the number of open files small; more are opened while they are needed.
    eng = create_engine(f"sqlite:///{path}", pool_size=1, max_overflow=20, pool_timeout=10,
                        connect_args={"check_same_thread": False, "timeout": db.LOCK_WAIT_S})

    @event.listens_for(eng, "connect")
    def _pragma(conn, _):  # noqa: ANN001
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=OFF")  # disposable data

    return eng


def prepare() -> None:
    """Copy the freshly restored base village into one SQLite file that new villages start from."""
    global _dir, _template, _servers
    with _lock:
        _servers += 1
        close_all()
        if _dir is None:
            _dir = Path(tempfile.mkdtemp(prefix="sinchai-villages-"))
        path = _dir / "template.db"
        path.unlink(missing_ok=True)
        eng = create_engine(f"sqlite:///{path}")
        db.Base.metadata.create_all(eng)
        with base_village(), db.engine().connect() as src, eng.begin() as dst:
            for t in db.Base.metadata.sorted_tables:
                if t.name in SKIP_TABLES:
                    continue
                rows = [dict(r) for r in src.execute(select(t)).mappings() if r.get("key") not in (resume.CLOCK, resume.ROWS)]
                for i in range(0, len(rows), 500):
                    dst.execute(insert(t), rows[i:i + 500])
        eng.dispose()
        _template = path
        _add_example_runs()


def _add_example_runs() -> None:
    """Three real agent runs made at start-up, so the trace page of a new village has something to read. They only
    ask questions; nothing is booked. Their bookkeeping tables are the only thing copied into the template."""
    from . import state
    from .agents import hisaab, operator, runtime, saathi

    v = get("example0")
    with _as(v.code):
        saathi.handle("wa-example", "H03", "kitna lagega?", channel="whatsapp", opening=False)
        operator.planner("what if cloud 13-15 50%")
        run = runtime.Run("hisaab", "web", "funder", "rules", "How much diesel was avoided in January?", "en")
        a = hisaab.answer("How much diesel was avoided in January?")
        run._record("hisaab_ask", {"question": run.text}, {k: x for k, x in a.items() if k != "rows"}, False, None, None, 0.0)
        run.finish(a["answer"])
        assert state.get_state().plan_version == 1
        out = create_engine(f"sqlite:///{_template}")
        with db.engine().connect() as src, out.begin() as dst:
            for t in (db.AgentRun.__table__, db.ToolCallRow.__table__):
                rows = [dict(r) for r in src.execute(select(t)).mappings()]
                if rows:
                    dst.execute(insert(t), rows)
        out.dispose()
    close(v.code)


def ready() -> bool:
    return _template is not None


@contextmanager
def moving_clock(code: str | None, wait_s: float = 60.0) -> Iterator[bool]:
    """Held while a village's clock is moved or its day restarted, so the two never overlap: a jump that is still
    running would write yesterday's receipts into the new day. With wait_s = 0 it yields False instead of waiting."""
    with _lock:
        lk = _clocks.get(code)
        if lk is None:
            lk = _clocks[code] = threading.Lock()
    with _lock:
        _queued[code] += 1
    try:
        got = lk.acquire(timeout=wait_s) if wait_s else lk.acquire(blocking=False)
    finally:
        with _lock:
            _queued[code] -= 1
    if not got and wait_s:
        raise Busy("the day is still moving; please try again in a moment")
    try:
        yield got
    finally:
        if got:
            lk.release()


def get(code: str) -> Village:
    """The visitor's village, opened from the template on first use."""
    v = _open.get(code)
    if v is None or v.state is None:
        with _lock:
            v = _open.get(code) or _create(code)
    v.used = time.monotonic()
    return v


def _create(code: str) -> Village:
    from . import state

    who = _who.get()

    if _dir is None or _template is None:
        raise Busy("the demo is starting; please try again in a moment")
    while len(_open) >= settings().max_villages:
        idle = [x for x in _open.values() if not _active[x.code]]
        if not idle:
            raise Busy("too many people are using the demo right now; please try again in a moment")
        # Somebody who opens many villages loses their own first, never one that another visitor used a moment ago.
        now = time.monotonic()
        close(min(idle, key=lambda x: (x.who != who and now - x.used < IN_USE_S, x.used)).code)
    path = _dir / f"{code}-{time.time_ns()}.db"
    try:
        shutil.copyfile(_template, path)
        eng = _engine(path)
        v = _open[code] = Village(code, path, eng, sessionmaker(bind=eng, expire_on_commit=False), who=who)
        with _as(code):
            v.state = state.build_state(from_initial=True)
    except BaseException as e:  # never leave half a village behind: the next request starts clean
        close(code)
        path.unlink(missing_ok=True)
        if isinstance(e, OSError):
            log.error("no room for another village: %s", e)
            raise Busy("the demo is full right now; please try again in a moment") from e
        raise
    return v


def reset(code: str) -> Village:
    """Start this visitor's day again; screens that are listening stay connected. What another browser of the same village
    has just asked for is answered first, so that no answer is half from the old day and half from the new one."""
    until = time.monotonic() + FINISH_S
    while _active[code] - _queued[code] > 1 and time.monotonic() < until:  # one of them is this reset
        time.sleep(0.02)
    with _lock:
        old = _open.get(code)
        bus = old.state.bus if old and old.state else None
        close(code, tell_screens=False)
        v = get(code)
        if bus is not None and v.state is not None:
            bus.take_over(v.state)
        return v


def close(code: str, tell_screens: bool = True) -> None:
    from .agents import runtime

    with _lock:
        v = _open.pop(code, None)
        runtime.forget(code)
        if v is None:
            return
        if v.state is not None:
            v.state.autoplay = False
            if tell_screens:  # their streams end and they connect again, to a fresh village
                v.state.bus.publish(v.state.clock.isoformat(), CLOSED, {})
        # Another request may still be reading the old day (this one is counted too): its file goes a little later.
        _dropped.append((time.monotonic() + (KEEP_FILE_S if _active[code] > 1 else 0), v.engine, v.path))
        _sweep()


def _sweep(everything: bool = False) -> None:
    """Remove the files of dropped villages whose last requests are over."""
    for x in [x for x in _dropped if everything or x[0] <= time.monotonic()]:
        _dropped.remove(x)
        x[1].dispose()
        for suffix in ("", "-wal", "-shm"):
            Path(f"{x[2]}{suffix}").unlink(missing_ok=True)


def close_all() -> None:
    for code in list(_open):
        close(code)
    _sweep(everything=True)


def shutdown() -> None:
    """The server stops: close every village and, with the last server in this process, remove the folder they were in."""
    global _dir, _template, _servers
    with _lock:
        _servers = max(_servers - 1, 0)
        close_all()
        if _servers:
            return
        if _dir is not None:
            shutil.rmtree(_dir, ignore_errors=True)
        _dir = _template = None


def all_open() -> list[Village]:
    return list(_open.values())


def current() -> str | None:
    return db.VILLAGE.get()


@contextmanager
def _as(code: str | None) -> Iterator[None]:
    token = db.VILLAGE.set(code)
    try:
        yield
    finally:
        db.VILLAGE.reset(token)


def base_village() -> Any:
    return _as(None)


def inside(code: str | None) -> Any:
    return _as(code)


def code_from(scope: dict) -> str | None:
    """Village code of a request: `?village=`, then the X-Village header, then the cookie."""
    q = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("village", [""])[0]
    headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
    cookie: SimpleCookie = SimpleCookie()
    try:
        cookie.load(headers.get("cookie", ""))
    except Exception:  # noqa: BLE001 - a malformed cookie just means no village
        cookie = SimpleCookie()
    for c in (q, headers.get("x-village", ""), cookie["village"].value if "village" in cookie else ""):
        if CODE.match(c):
            return c
    return None


class VillageMiddleware:
    """Runs each /api request inside its visitor's village."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        code = code_from(scope) if scope["type"] == "http" and scope["path"].startswith("/api/") and ready() else None
        counted = code is not None and scope["path"] != "/api/events"  # an open screen alone does not hold a village
        if counted:
            _active[code] += 1
        who = _who.set((scope.get("client") or ("",))[0]) if code is not None else None
        try:
            with _as(code):
                await self.app(scope, receive, send)
        finally:
            if who is not None:
                _who.reset(who)
            if counted:
                _active[code] -= 1
                if _active[code] <= 0:
                    del _active[code]
            _tidy(code)


def _tidy(code: str | None) -> None:
    from . import state

    v = _open.get(code) if code is not None else None
    st = v.state if v is not None else state._STATE if code is None else None
    if st is not None:
        trim(st.offers, KEEP_OFFERS)
