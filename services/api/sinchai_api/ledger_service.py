"""Rasid ledger stored in the database: receipts are chained and sealed when written, and checked field by field."""

from __future__ import annotations

import hmac
import logging
import threading
import time
from collections.abc import Mapping
from dataclasses import asdict, fields
from datetime import datetime
from typing import Any
from weakref import WeakKeyDictionary

from sinchai_rasid import integrity
from sinchai_rasid.audit import rules
from sinchai_rasid.integrity import COLUMNS, METHODS, Head
from sinchai_rasid.ledger import GENESIS, Receipt, make_load_receipt, make_water_receipt
from sinchai_schemas import constants as C
from sqlalchemy import select, update

from . import db
from .settings import settings

log = logging.getLogger("sinchai.ledger")
WRITING = threading.RLock()  # one receipt at a time; between processes the locked head row does the same on Postgres
_FIELDS = {f.name for f in fields(Receipt)}


# ---------------------------------------------------------------- writing

def _keys() -> tuple[bytes, ...]:
    """The keys whose seals count here. A visitor's own village seals with a key of its own, so nothing written there
    could ever pass in the shared ledger; what it was copied from carries the platform's seals."""
    key, code = settings().ledger_secret(), db.VILLAGE.get()
    return (key,) if code is None else (key, hmac.digest(key, f"village {code}".encode(), "sha256"))


def _head_row(s, lock: bool = False) -> db.LedgerHead | None:
    q = s.query(db.LedgerHead).populate_existing()
    return (q.with_for_update() if lock else q).first()


def head(s) -> dict | None:
    h = _head_row(s)
    return {"receipt_id": h.receipt_id, "hash": h.hash, "sig": h.sig} if h else None


def set_head(s, h: dict | None) -> None:
    """Put a head back that was sealed earlier (a demo reset). Nothing is sealed here."""
    row = _head_row(s)
    if h is None:
        s.query(db.LedgerHead).delete()
    elif row is None:
        s.add(db.LedgerHead(id=1, **h))
    else:  # changed in place: another process may be waiting for the lock on this row
        row.receipt_id, row.hash, row.sig = h["receipt_id"], h["hash"], h["sig"]


def _row(r: Receipt, sig: str) -> db.LedgerRow:
    return db.LedgerRow(
        receipt_id=r.receipt_id, kind=r.kind, booking_id=r.booking_id, pump_id=r.pump_id, plot_id=r.plot_id,
        farmer_ref=r.farmer_ref, tenant=r.tenant, start=r.start, end=r.end, kwh=r.kwh, m3=r.m3,
        amount_rs=r.amount_rs, diesel_l_avoided=r.diesel_l_avoided, co2_kg_avoided=r.co2_kg_avoided,
        payload=asdict(r), hash=r.hash, prev_hash=r.prev_hash, sig=sig,
    )


def append_many(s, rs: list[Receipt]) -> list[db.LedgerRow]:
    """Number, chain, seal and store receipts in order with one commit."""
    if not rs:
        return []
    with WRITING:
        h = _head_row(s, lock=True)
        last = s.query(db.LedgerRow).order_by(db.LedgerRow.seq.desc()).first() if h is None else None
        # A ledger whose head is missing or was changed keeps working but is never sealed again: the damage stays visible.
        sound = last is None if h is None else integrity.sealed(_keys(), h.receipt_id, h.hash, h.sig)
        prev = h.hash if h else last.hash if last else GENESIS
        n = (integrity.number((h or last).receipt_id) or 0) + 1 if (h or last) else 1
        while s.query(db.LedgerRow.seq).filter(db.LedgerRow.receipt_id == f"R{n:06d}").first():
            n += 1
        rows, key = [], _keys()[-1]
        for k, r in enumerate(rs, start=n):
            r.receipt_id, r.prev_hash = f"R{k:06d}", prev
            r.hash = prev = r.compute_hash()
            rows.append(_row(r, integrity.seal(key, r.receipt_id, r.hash)))
        s.add_all(rows)
        if sound:
            set_head(s, {"receipt_id": rows[-1].receipt_id, "hash": rows[-1].hash, "sig": rows[-1].sig})
        s.commit()
        return rows


def append(s, r: Receipt) -> db.LedgerRow:
    return append_many(s, [r])[0]


def _receipts_of(s, *where) -> list[db.LedgerRow]:
    return s.query(db.LedgerRow).filter(*where).order_by(db.LedgerRow.seq).populate_existing().all()


def receipted(s, booking_id: str) -> tuple[float, float]:
    """(m3, kWh) already on receipts for this booking."""
    rows = _receipts_of(s, db.LedgerRow.booking_id == booking_id, db.LedgerRow.kind == "water")
    return sum(r.m3 for r in rows), sum(r.kwh for r in rows)


def _minute(t: datetime) -> str:
    return t.isoformat(timespec="minutes")


def record_water_receipt(s, b: db.Booking, total_m3: float, total_kwh: float, start: datetime, end: datetime,
                         by_meter: bool = False, total_drive_m3: float | None = None) -> dict | None:
    """Write the receipt for what the edge metered since this booking's last one. The edge reports running totals, so
    a repeated message adds nothing, and a message about a time this booking already has a receipt for is an old one
    (or a demo day played again): both return None. `by_meter`: a water meter counted it, not the drive.
    `total_drive_m3`: what the drive made of the same water; it goes on the receipt beside the meter's figure."""
    with WRITING:
        _head_row(s, lock=True)
        before = _receipts_of(s, db.LedgerRow.booking_id == b.id, db.LedgerRow.kind == "water")
        m3, kwh = total_m3 - sum(r.m3 for r in before), max(total_kwh - sum(r.kwh for r in before), 0.0)
        if m3 <= 0.01 or (before and _minute(start) < max(r.end for r in before)):
            s.commit()  # lets go of the lock
            return None
        earlier = [_in_payload(r, "m3_drive") for r in before]
        known = total_drive_m3 is not None and all(isinstance(x, int | float) for x in earlier)
        drive = max(total_drive_m3 - sum(earlier), 0.0) if known else None
        f = s.get(db.Farmer, b.farmer_id)
        r = make_water_receipt("", b.id, b.pump_id, b.plot_id, b.farmer_id, bool(f and f.tenant), _minute(start), _minute(end),
                               kwh, m3, 0.0 if f and f.owner else C.get("sinchaislot_tariff_rs_per_m3"), m3_meter=m3 if by_meter else None, m3_drive=drive,
                               owner=bool(f and f.owner))
        return row_to_dict(append(s, r))


def record_load_receipt(s, pump_id: str, load: str, total_kwh: float, start: datetime, end: datetime) -> dict | None:
    """Receipt for the mill, chaff cutter or battery charger: what the edge metered today and no receipt covers yet."""
    with WRITING:
        _head_row(s, lock=True)
        before = _receipts_of(s, db.LedgerRow.kind == load, db.LedgerRow.pump_id == pump_id,
                              db.LedgerRow.start.like(f"{start.date().isoformat()}%"))
        kwh = total_kwh - sum(r.kwh for r in before)
        if kwh <= 0.005 or (before and _minute(start) < max(r.end for r in before)):
            s.commit()  # lets go of the lock
            return None
        return row_to_dict(append(s, make_load_receipt("", load, pump_id, _minute(start), _minute(end), kwh)))


# ---------------------------------------------------------------- reading

def _in_payload(r: db.LedgerRow, name: str) -> Any:
    return r.payload.get(name) if isinstance(r.payload, dict) else None


def row_to_dict(r: db.LedgerRow) -> dict:
    return {"seq": r.seq, "receipt_id": r.receipt_id, "kind": r.kind, "booking_id": r.booking_id,
            "pump_id": r.pump_id, "plot_id": r.plot_id, "farmer_ref": r.farmer_ref, "tenant": r.tenant,
            "start": r.start, "end": r.end, "kwh": r.kwh, "m3": r.m3, "amount_rs": r.amount_rs,
            "diesel_l_avoided": r.diesel_l_avoided, "co2_kg_avoided": r.co2_kg_avoided,
            "quantity": _in_payload(r, "quantity"), "method": _in_payload(r, "method"),
            "m3_drive": _in_payload(r, "m3_drive"), "hash": r.hash,
            "prev_hash": r.prev_hash, "sig": r.sig}


def _receipt(payload: Any, shown: Mapping[str, Any] | None = None) -> Receipt | None:
    """The receipt in a payload; None when the payload is damaged beyond reading (verify names it)."""
    try:
        return Receipt(**{k: v for k, v in {**payload, **(shown or {})}.items() if k in _FIELDS})
    except TypeError:
        return None


def receipts(s, limit: int | None = None) -> list[Receipt]:
    q = select(db.LedgerRow.payload).order_by(db.LedgerRow.seq)
    return [r for p in s.execute(q if limit is None else q.limit(limit)).scalars() if (r := _receipt(p)) is not None]


def village_label(s) -> str | None:
    """What a report made from this ledger has to say about where it comes from; nothing for a real pump."""
    return "SIMULATED village on REAL weather" if any("simulated" in n.lower() for (n,) in s.query(db.Pump.name)) else None


# ---------------------------------------------------------------- checking

SHOWN = 50  # problems listed in one answer


def verify(s, known_count: int | None = None, known_hash: str | None = None) -> dict:
    """Compare every field of every receipt with what was sealed when it was written, then ask of each receipt, as
    it reads now, whether it is physically possible. `known_*` is a head somebody noted earlier."""
    t0 = time.perf_counter()
    cols = [db.LedgerRow.seq, db.LedgerRow.payload, db.LedgerRow.hash, db.LedgerRow.sig, *(getattr(db.LedgerRow, c) for c in COLUMNS)]
    rows = [dict(m) for m in s.execute(select(*cols).order_by(db.LedgerRow.seq)).mappings()]
    h = head(s)
    problems = integrity.check(rows, Head(**h) if h else None, _keys())
    shown = [r for x in rows if (r := _receipt(x["payload"], {c: x[c] for c in COLUMNS})) is not None]
    try:
        odd = rules(shown)
    except TypeError as e:  # a column holds something that is not a number; it is already in `problems`
        log.warning("physical rules skipped: %s", e)
        odd = []
    first = problems[0] if problems else None
    out = {
        "ok": not problems, "checked": len(rows), "head": rows[-1]["hash"] if rows else GENESIS,
        "first_bad_seq": (first.seq or integrity.number(first.receipt_id) or 0) if first else None,
        "first_bad_receipt": first.receipt_id if first else None,
        "n_problems": len(problems), "problems": [asdict(x) for x in problems[:SHOWN]],
        "n_implausible": len(odd), "implausible": [asdict(x) for x in odd[:SHOWN]],
        "signed_head": public_head(s),
        "ms": round((time.perf_counter() - t0) * 1000),
    }
    if known_count is not None and known_hash is not None:
        now = next((x["hash"] for x in rows if integrity.number(x["receipt_id"]) == known_count), None)
        out["your_head"] = {"count": known_count, "hash": known_hash, "ok": now == known_hash,
                            "what": "the ledger still contains the receipt you noted" if now == known_hash else
                            "the receipt you noted is gone" if now is None else "the receipt you noted has been replaced"}
        out["ok"] = out["ok"] and now == known_hash
    return out


def public_head(s) -> dict:
    """The end of the ledger, to be noted by anyone who wants to check later that nothing before it was changed."""
    h = head(s)
    if h is None:
        return {"count": 0, "receipt_id": None, "hash": GENESIS, "sig": None}
    return {"count": Head(**h).count, **h}


# ---------------------------------------------------------------- try to cheat (a visitor's own village only)

_NUMBERS = ("kwh", "m3", "amount_rs", "diesel_l_avoided", "co2_kg_avoided", "quantity")
_IDS = {"booking_id": 24, "pump_id": 16, "plot_id": 16, "farmer_ref": 16}
_ONE_OF = {"kind": ("water", "mill", "chaff", "battery"), "method": METHODS}
TAMPER_FIELDS = (*_NUMBERS, "start", "end", *_ONE_OF, "tenant", *_IDS)
MAX_EDITS = 50
_edits: WeakKeyDictionary[Any, dict[tuple[str, str], Any]] = WeakKeyDictionary()  # what each village's rows said before


class BadEdit(ValueError):
    pass


def _typed(field: str, value: Any) -> Any:
    if field in _NUMBERS:
        if isinstance(value, bool) or not isinstance(value, int | float) or not abs(value) <= 1e9:
            raise BadEdit(f"{field} must be a number")
        return float(value)
    if field == "tenant":
        if not isinstance(value, bool):
            raise BadEdit("tenant must be true or false")
        return value
    if not isinstance(value, str):
        raise BadEdit(f"{field} must be a text")
    if field in _ONE_OF:
        if value not in _ONE_OF[field]:
            raise BadEdit(f"{field} must be one of {', '.join(_ONE_OF[field])}")
        return value
    if field in ("start", "end"):
        try:
            return _minute(datetime.fromisoformat(value).replace(tzinfo=None))
        except ValueError as e:
            raise BadEdit(f"{field} must be a time such as 2024-02-24T10:30") from e
    if not (0 < len(value) <= _IDS[field] and value.isascii() and value.replace("-", "").isalnum()):
        raise BadEdit(f"{field} must be a short id such as H05")
    return value


def _set(s, receipt_id: str, field: str, value: Any) -> None:
    """Straight to the table, past the ledger: exactly what somebody with the database password could do."""
    row = db.LedgerRow
    if field in ("quantity", "method"):
        p = s.execute(select(row.payload).where(row.receipt_id == receipt_id)).scalar_one()
        s.execute(update(row).where(row.receipt_id == receipt_id).values(payload={**p, field: value}))
    else:
        s.execute(update(row).where(row.receipt_id == receipt_id).values({field: value}))


def tamper(s, receipt_id: str, field: str, value: Any) -> dict:
    if field not in TAMPER_FIELDS:
        raise BadEdit(f"field must be one of {', '.join(TAMPER_FIELDS)}")
    new = _typed(field, value)
    row = s.query(db.LedgerRow).filter(db.LedgerRow.receipt_id == receipt_id).populate_existing().first()
    if row is None:
        raise KeyError(receipt_id)
    edits = _edits.setdefault(s.get_bind(), {})
    if len(edits) >= MAX_EDITS and (receipt_id, field) not in edits:
        raise BadEdit("that is enough cheating for one visit; restore the ledger first")
    was = row_to_dict(row)[field]
    if was == new:
        raise BadEdit(f"{field} already says that")
    _set(s, receipt_id, field, new)
    edits.setdefault((receipt_id, field), was)
    s.commit()
    return {"receipt_id": receipt_id, "field": field, "was": was, "now": new, "edits": len(edits)}


def restore(s) -> int:
    """Undo every edit made with `tamper`; returns how many there were."""
    edits = _edits.pop(s.get_bind(), {})
    for (receipt_id, field), was in edits.items():
        _set(s, receipt_id, field, was)
    s.commit()
    return len(edits)
