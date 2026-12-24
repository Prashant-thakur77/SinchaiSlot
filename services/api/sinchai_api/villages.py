"""A private village for every visitor of the hosted demo.

Everyone used to share one simulated day: one visitor's "Jump to 13:45" moved the clock under everybody else. Now a
visitor's requests carry a village code (cookie, `X-Village` header or `?village=`), and the first one opens a copy
of the seeded village: its own SQLite file, clock, pump, plan, receipts and agent sessions. Two devices that carry
the same code share a village, which is how a phone joins the screen on the wall.

Requests with no code (curl, the MCP server, scripts, tests) use the base village, as before. Private villages are
disposable: the least recently used one is dropped when MAX_VILLAGES is reached.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs

from sqlalchemy import create_engine, event, insert, select
from sqlalchemy.orm import sessionmaker

from . import db
from .settings import settings

if TYPE_CHECKING:
    from .state import VillageState

CODE = re.compile(r"^[a-z0-9]{6,12}$")
SKIP_TABLES = {"telemetry", "agent_runs", "tool_calls"}  # other people's typing and the live edge's log stay out


@dataclass
class Village:
    code: str
    path: Path
    engine: Any
    make_session: Any
    state: VillageState | None = None
    opened: float = field(default_factory=time.time)
    used: float = field(default_factory=time.monotonic)


_open: dict[str, Village] = {}
_lock = threading.RLock()
_dir: Path | None = None
_template: Path | None = None


def _engine(path: Path):
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _pragma(conn, _):  # noqa: ANN001
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=OFF")  # disposable data

    return eng


def prepare() -> None:
    """Copy the freshly restored base village into one SQLite file that new villages start from."""
    global _dir, _template
    with _lock:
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
                rows = [dict(r) for r in src.execute(select(t)).mappings()]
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

    assert _dir is not None and _template is not None
    while len(_open) >= settings().max_villages:
        close(min(_open.values(), key=lambda x: x.used).code)
    path = _dir / f"{code}-{time.time_ns()}.db"
    shutil.copyfile(_template, path)
    eng = _engine(path)
    v = Village(code, path, eng, sessionmaker(bind=eng, expire_on_commit=False))
    _open[code] = v
    with _as(code):
        v.state = state.build_state(from_initial=True)
    return v


def reset(code: str) -> Village:
    """Start this visitor's day again; screens that are listening stay connected."""
    with _lock:
        old = _open.get(code)
        bus = old.state.bus if old and old.state else None
        close(code)
        v = get(code)
        if bus is not None and v.state is not None:
            bus.take_over(v.state)
        return v


def close(code: str) -> None:
    from .agents import runtime

    with _lock:
        v = _open.pop(code, None)
        runtime.forget(code)
        if v is None:
            return
        v.engine.dispose()
        for suffix in ("", "-wal", "-shm"):
            Path(f"{v.path}{suffix}").unlink(missing_ok=True)


def close_all() -> None:
    for code in list(_open):
        close(code)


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
        with _as(code):
            await self.app(scope, receive, send)
