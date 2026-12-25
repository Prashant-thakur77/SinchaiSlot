"""Database models. Postgres 16 + TimescaleDB + PostGIS in Docker; SQLite for tests and offline runs.

Personal data is minimised: farmers are stored under a pseudonym and a salted phone hash; the
ledger carries only the pseudonymous farmer reference.
"""

from __future__ import annotations

import logging
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .settings import settings

log = logging.getLogger("sinchai.db")


class Base(DeclarativeBase):
    pass


class Farmer(Base):
    __tablename__ = "farmers"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(64))  # pseudonym used in the demo
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    language: Mapped[str] = mapped_column(String(8), default="hi")
    tenant: Mapped[bool] = mapped_column(Boolean, default=False)
    owner: Mapped[bool] = mapped_column(Boolean, default=False)
    balance_rs: Mapped[float] = mapped_column(Float, default=0.0)


class Plot(Base):
    __tablename__ = "plots"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"), index=True)
    pump_id: Mapped[str] = mapped_column(String(16), default="P1", index=True)
    area_ha: Mapped[float] = mapped_column(Float)
    crop: Mapped[str] = mapped_column(String(16))
    stage: Mapped[str] = mapped_column(String(16), default="development")
    lon: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)
    geojson: Mapped[dict[str, Any]] = mapped_column(JSON)
    need_m3: Mapped[float] = mapped_column(Float, default=0.0)  # FAO-56 remaining need now
    need_by: Mapped[str] = mapped_column(String(10), default="")  # the last day this water still helps the crop
    taw_mm_per_m: Mapped[float | None] = mapped_column(Float, nullable=True)  # from a Soil Health Card
    soil_card: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class Pump(Base):
    __tablename__ = "pumps"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    kwp: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)
    operator: Mapped[str] = mapped_column(String(64))


WOMEN = ("wife", "mother", "daughter", "sister", "woman")  # "woman" and "man": the farmer, or somebody who did not say who
BOOKED_BY = (*WOMEN, "husband", "father", "son", "brother", "man")
OPEN = ("confirmed", "paid", "running")  # bookings that still hold a place at the pump
OPEN_SQL = "status IN ('confirmed', 'paid', 'running')"


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"), index=True)
    plot_id: Mapped[str] = mapped_column(ForeignKey("plots.id"))
    pump_id: Mapped[str] = mapped_column(ForeignKey("pumps.id"))
    day: Mapped[str] = mapped_column(String(10), index=True)
    slot_start: Mapped[str | None] = mapped_column(String(5), nullable=True)
    slot_end: Mapped[str | None] = mapped_column(String(5), nullable=True)
    m3_requested: Mapped[float] = mapped_column(Float)
    m3_delivered: Mapped[float] = mapped_column(Float, default=0.0)
    price_rs: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), default="confirmed")
    channel: Mapped[str] = mapped_column(String(16), default="ivr")
    paid: Mapped[bool] = mapped_column(Boolean, default=False)
    finish_by: Mapped[str | None] = mapped_column(String(10), nullable=True)  # the day the farmer was promised a full field
    terms: Mapped[str] = mapped_column(String(12), default="now")  # "harvest": part of the price is due after harvest
    booked_by: Mapped[str | None] = mapped_column(String(12), nullable=True)  # one of BOOKED_BY, or None when nobody said
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (Index("one_open_booking_per_field", "plot_id", "day", unique=True,
                            sqlite_where=text(OPEN_SQL), postgresql_where=text(OPEN_SQL)),)


class LedgerRow(Base):
    __tablename__ = "ledger"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    receipt_id: Mapped[str] = mapped_column(String(32), unique=True)
    kind: Mapped[str] = mapped_column(String(12))
    booking_id: Mapped[str | None] = mapped_column(String(24), nullable=True)
    pump_id: Mapped[str] = mapped_column(String(16))
    plot_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    farmer_ref: Mapped[str | None] = mapped_column(String(16), nullable=True)
    tenant: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    start: Mapped[str] = mapped_column(String(25), index=True)
    end: Mapped[str] = mapped_column(String(25))
    kwh: Mapped[float] = mapped_column(Float)
    m3: Mapped[float] = mapped_column(Float)
    amount_rs: Mapped[float] = mapped_column(Float)
    diesel_l_avoided: Mapped[float] = mapped_column(Float)
    co2_kg_avoided: Mapped[float] = mapped_column(Float)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    hash: Mapped[str] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    sig: Mapped[str] = mapped_column(String(64), default="")  # the seal, see sinchai_rasid.integrity


class LedgerHead(Base):
    """One row: the seal of the last receipt, so receipts cut off the end are missed."""

    __tablename__ = "ledger_head"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)  # always 1
    receipt_id: Mapped[str] = mapped_column(String(32))
    hash: Mapped[str] = mapped_column(String(64))
    sig: Mapped[str] = mapped_column(String(64))


class Seller(Base):
    """Paani Khata: diesel / electric pump owners listed as sellers and booking agents."""

    __tablename__ = "sellers"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(12))
    rate_rs_per_h: Mapped[float] = mapped_column(Float)
    flow_m3h: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    lat: Mapped[float] = mapped_column(Float)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    agent_bookings: Mapped[int] = mapped_column(Integer, default=0)


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    agent: Mapped[str] = mapped_column(String(24), index=True)
    channel: Mapped[str] = mapped_column(String(16))
    user_ref: Mapped[str | None] = mapped_column(String(24), nullable=True)
    provider: Mapped[str] = mapped_column(String(16))
    input_text: Mapped[str] = mapped_column(Text)
    output_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(8), default="hi")
    status: Mapped[str] = mapped_column(String(16), default="ok")
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class ToolCallRow(Base):
    __tablename__ = "tool_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    name: Mapped[str] = mapped_column(String(48))
    args: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    needs_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Memory(Base):
    __tablename__ = "memory"
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Telemetry(Base):
    __tablename__ = "telemetry"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    pump_id: Mapped[str] = mapped_column(String(16), index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)


class Issue(Base):
    __tablename__ = "issues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    farmer_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    booking_id: Mapped[str | None] = mapped_column(String(24), nullable=True)
    pump_id: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")
    ask: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)  # which other pump to ask for this farmer, and what came of it
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Refusal(Base):
    """A field that was told no. The first season is judged by the share of waterings that were finished, so the ones we
    turned away are kept as carefully as the ones we served."""
    __tablename__ = "refusals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    at: Mapped[str] = mapped_column(String(5))
    farmer_id: Mapped[str] = mapped_column(String(16))
    plot_id: Mapped[str] = mapped_column(String(24), index=True)
    pump_id: Mapped[str] = mapped_column(String(16))
    crop: Mapped[str] = mapped_column(String(24))
    m3: Mapped[float] = mapped_column(Float)
    kattha: Mapped[int] = mapped_column(Integer)
    need_by: Mapped[str] = mapped_column(String(10))
    outcome: Mapped[str] = mapped_column(String(16), default="no water yet")  # or "asked other", "called back", "solar water", "other pump"
    seeded: Mapped[bool] = mapped_column(Boolean, default=False)

    @staticmethod
    def settle(s, plot_id: str, outcome: str) -> None:
        """What became of the field after the no."""
        s.query(Refusal).filter(Refusal.plot_id == plot_id, Refusal.outcome.in_(("no water yet", "asked other", "called back"))).update({Refusal.outcome: outcome}, synchronize_session=False)


class Maintenance(Base):
    __tablename__ = "maintenance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pump_id: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(Text)
    fault: Mapped[str | None] = mapped_column(String(8), nullable=True)
    downtime_h: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Credit(Base):
    """After-harvest share of a booking (harvest-linked repayment)."""
    __tablename__ = "credits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"), index=True)
    booking_id: Mapped[str] = mapped_column(String(24))
    pump_id: Mapped[str] = mapped_column(String(16), default="P1")
    amount_rs: Mapped[float] = mapped_column(Float)
    fee_rs: Mapped[float] = mapped_column(Float, default=0.0)
    due: Mapped[str] = mapped_column(String(10))
    paid_on: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_on: Mapped[str] = mapped_column(String(10))


_engine = None
_Session = None
LOCK_WAIT_S = 5.0  # how long SQLite waits for another writer before it gives up

# Code of the visitor's private village for the current request; None is the base village (see villages.py).
VILLAGE: ContextVar[str | None] = ContextVar("village", default=None)

# Tables the read-only analyst may query (Hisaab).
ANALYST_TABLES = {"ledger", "bookings", "plots", "pumps", "sellers", "refusals", "credits"}


def _private():
    code = VILLAGE.get()
    if code is None:
        return None
    from . import villages

    return villages.get(code)


def engine():
    global _engine, _Session
    v = _private()
    if v is not None:
        return v.engine
    if _engine is None:
        url = settings().database_url
        if url.startswith("sqlite:///"):
            from pathlib import Path

            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
            _engine = create_engine(url, pool_size=5, max_overflow=20, pool_timeout=10,
                                    connect_args={"check_same_thread": False, "timeout": LOCK_WAIT_S})

            @event.listens_for(_engine, "connect")
            def _pragma(dbapi_conn, _):  # noqa: ANN001
                dbapi_conn.execute("PRAGMA journal_mode=WAL")
        else:
            # A connection that died while it was idle is replaced before it is used.
            _engine = create_engine(url, pool_pre_ping=True, pool_timeout=10, pool_recycle=1800)
        _Session = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def session():
    v = _private()
    if v is not None:
        return v.make_session()
    engine()
    return _Session()


def reset_engine() -> None:
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine, _Session = None, None


def damaged(e: Exception) -> bool:
    """An SQLite file that holds something else or is broken. A database that is only busy is not damaged."""
    return any(x in str(e) for x in ("file is not a database", "malformed", "disk image"))


def set_aside(why: str) -> bool:
    """Rename an SQLite file that cannot be used, so that nothing in it is lost. False when there is no such file."""
    url = engine().url
    if url.get_backend_name() != "sqlite" or not url.database or not Path(url.database).exists():
        return False
    reset_engine()
    old = Path(url.database)
    kept = old.with_name(f"{old.stem}.{why.replace(' ', '-')}-{datetime.now():%Y%m%d-%H%M%S}{old.suffix}")
    old.rename(kept)
    for x in ("-wal", "-shm"):
        if (p := Path(f"{old}{x}")).exists():
            p.rename(f"{kept}{x}")
    log.warning("the database (%s) was kept as %s; a new one is made", why, kept)
    return True


def init_db(drop: bool = False) -> None:
    eng = engine()
    if drop:
        Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    if eng.dialect.name == "postgresql":
        # Each step in its own transaction: in Postgres a failed statement aborts its transaction.
        # TimescaleDB for telemetry, PostGIS geometry for plots, a read-only analyst role; each is
        # optional and the platform works on plain Postgres without them.
        _try(eng, "CREATE EXTENSION IF NOT EXISTS timescaledb")
        _try(eng, "CREATE EXTENSION IF NOT EXISTS postgis")
        _try(eng, "ALTER TABLE telemetry DROP CONSTRAINT IF EXISTS telemetry_pkey",
             "SELECT create_hypertable('telemetry', 'ts', if_not_exists => TRUE, migrate_data => TRUE)")
        _try(eng, "ALTER TABLE plots ADD COLUMN IF NOT EXISTS geom geometry(Polygon, 4326)",
             "UPDATE plots SET geom = ST_SetSRID(ST_GeomFromGeoJSON(geojson::text), 4326) WHERE geom IS NULL")
        _try(eng, "DO $$ BEGIN CREATE ROLE sinchai_analyst NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$",
             *[f"GRANT SELECT ON {t} TO sinchai_analyst" for t in sorted(ANALYST_TABLES)])


def schema_outdated() -> bool:
    """True when an existing database lacks a table or column the models define (an older install)."""
    from sqlalchemy import inspect

    insp = inspect(engine())
    have = set(insp.get_table_names())
    for name, table in Base.metadata.tables.items():
        if name not in have:
            return True
        cols = {c["name"] for c in insp.get_columns(name)}
        if any(c.name not in cols for c in table.columns):
            return True
    return False


def refresh_geometry() -> None:
    """Fill PostGIS geometry from the stored GeoJSON (Postgres only; called after seeding)."""
    eng = engine()
    if eng.dialect.name == "postgresql":
        _try(eng, "UPDATE plots SET geom = ST_SetSRID(ST_GeomFromGeoJSON(geojson::text), 4326) WHERE geom IS NULL")


def _try(eng, *stmts: str) -> bool:
    try:
        with eng.begin() as c:
            for st in stmts:
                c.execute(text(st))
        return True
    except Exception:
        return False
