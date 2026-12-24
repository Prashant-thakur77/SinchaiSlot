"""What exactly was changed in the ledger, if anything.

Each receipt has three things that must agree:
  * the columns a reader sees and queries (time, m3, kWh, money, farmer, plot, pump, ...)
  * the payload those columns were written from, whose SHA-256 is the receipt's fingerprint (`hash`); the payload
    also holds the fingerprint of the receipt before it
  * the seal: an HMAC-SHA256 over the receipt number and the fingerprint, made when the receipt was written

The seal of the last receipt is kept a second time as the ledger's head, so receipts cut off the end are missed too.

Who can check what. The seal's key stays with the platform, so only the platform, or an auditor it gives the key to,
can check seals; without the key nobody can write a receipt that passes. Anyone can check the ledger without the key:
note the published head (number and fingerprint) and look later whether that receipt still has that fingerprint.
Someone who holds both the database and the key can rewrite everything; only a head noted outside the server shows it.
"""

from __future__ import annotations

import hashlib
import hmac
import itertools
import json
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from sinchai_schemas import constants as C

from .ledger import GENESIS, co2_avoided_kg, diesel_avoided_l, load_quantity

# Ledger columns that repeat a payload field under the same name.
COLUMNS = ("receipt_id", "kind", "booking_id", "pump_id", "plot_id", "farmer_ref", "tenant", "start", "end", "kwh", "m3",
           "amount_rs", "diesel_l_avoided", "co2_kg_avoided", "prev_hash")
METHODS = ("drive-estimate", "flow-meter", "drive-energy", "charger-energy")
Keys = tuple[bytes, ...]
Clues = tuple[dict[str, set], list[dict]]  # names seen anywhere in the ledger, and the receipts around this one
MAX_GUESSED = 25  # changed receipts whose original value is searched for
REACH = 300  # how far the search looks for a neighbour of the same kind


@dataclass(frozen=True)
class Head:
    """The last receipt, sealed. `count` is its number: receipts are numbered from 1 without gaps."""

    receipt_id: str
    hash: str
    sig: str

    @property
    def count(self) -> int:
        return number(self.receipt_id) or 0


@dataclass
class Problem:
    receipt_id: str | None
    seq: int | None
    field: str
    said: Any  # what the ledger says now
    should: Any  # what was written, or None when that cannot be known
    what: str


def number(receipt_id: Any) -> int | None:
    s = str(receipt_id)
    return int(s[1:]) if s[:1] == "R" and s[1:].isascii() and s[1:].isdigit() and len(s) < 16 else None


def fingerprint(payload: Mapping[str, Any]) -> str:
    """Same as Receipt.compute_hash, for a payload read back from the database."""
    body = {k: v for k, v in payload.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def seal(key: bytes, receipt_id: str, fp: str) -> str:
    return hmac.digest(key, f"{receipt_id}|{fp}".encode(), "sha256").hex()


def sealed(keys: Keys, receipt_id: Any, fp: Any, sig: Any) -> bool:
    """Was this seal made with one of our keys? (A visitor's own village writes with a key of its own.)"""
    got = str(sig).encode()
    return any(hmac.compare_digest(seal(k, str(receipt_id), str(fp)).encode(), got) for k in keys)


def _same(a: Any, b: Any) -> bool:
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def _known_values(rows: list[Mapping]) -> dict[str, set]:
    return {f: {r["payload"].get(f) for r in rows if isinstance(r["payload"], dict) and isinstance(r["payload"].get(f), str | None)}
            for f in ("kind", "pump_id", "farmer_ref", "plot_id")}


def _neighbours(rows: list[Mapping], i: int) -> list[dict]:
    """The nearest receipts of the same kind that are intact, a few on each side: they were written under the same prices
    and factors as this one, which today's constants may no longer be."""
    kind, out = rows[i]["payload"].get("kind"), []
    for side in (range(i - 1, max(i - REACH, 0) - 1, -1), range(i + 1, min(i + REACH, len(rows)))):
        found = 0
        for j in side:
            q = rows[j]["payload"]
            if isinstance(q, dict) and q.get("kind") == kind and fingerprint(q) == rows[j]["hash"]:
                out.append(q)
                found += 1
                if found == 3:
                    break
    return out


def _numbers(*values: Any) -> list[float]:
    return [v for v in values if isinstance(v, int | float) and not isinstance(v, bool) and 0 < v < 1e9]


def _per(top: str, bottom: str, receipts: list[dict], today: float) -> list[float]:
    """How much of `top` there is for one `bottom`: by these receipts, and by today's constants."""
    pairs = (_numbers(q.get(top), q.get(bottom)) for q in receipts)
    return [*(x[0] / x[1] for x in pairs if len(x) == 2), today]


def _around(values: Iterable[float], digits: int, steps: int) -> list[float]:
    """Each value and the ones next to it: what the search starts from was rounded when it was written."""
    unit = 10**-digits
    return list({round(round(v, digits) + d * unit, digits): None for v in values for d in range(-steps, steps + 1)})


def _guesses(p: dict, clues: Clues) -> Iterator[dict]:
    """Payloads that differ from `p` in one field, with the values that field could have had. Prices and factors come
    from the receipt itself and from its neighbours first, from today's constants last."""
    known, near = clues
    own_and_near, kind = [p, *near], p.get("kind")
    tries: dict[str, Iterable] = {"method": METHODS, "tenant": (True, False, None), "m3_meter": (None, p.get("m3")), "quantity": (None,)}
    m3, kwh, paid, diesel, co2 = (_numbers(p.get(k)) for k in ("m3", "kwh", "amount_rs", "diesel_l_avoided", "co2_kg_avoided"))
    if kind == "water":
        tariffs = _numbers(*(q.get("tariff_rs") for q in own_and_near), C.get("sinchaislot_tariff_rs_per_m3"))
        litres = _per("diesel_l_avoided", "m3", own_and_near, diesel_avoided_l(1.0))
        co2s = _per("co2_kg_avoided", "diesel_l_avoided", own_and_near, co2_avoided_kg(1.0))
        tries |= {
            "tariff_rs": [*tariffs, *(round(a / b, d) for a in paid for b in m3 for d in (0, 1, 2))],
            "m3": _around([*(a / t for a in paid for t in tariffs), *(x / f for x in diesel for f in litres), *_numbers(p.get("m3_meter"))], 3, 5),
            "amount_rs": _around((x * t for x in m3 for t in tariffs), 2, 2),
            # Nothing on the owner's own field, see make_water_receipt.
            "diesel_l_avoided": [0.0, *_around([*(x * f for x in m3 for f in litres), *(x / f for x in co2 for f in co2s)], 4, 5)],
            "co2_kg_avoided": [0.0, *_around((x * f for x in diesel for f in co2s), 4, 5)]}
    elif kind in ("mill", "chaff", "battery"):
        quantity, rs = load_quantity(kind, 1.0)
        tries |= {"tariff_rs": (0.0,), "m3": (0.0,), "diesel_l_avoided": (0.0,), "co2_kg_avoided": (0.0,),
                  "quantity": _around((x * f for x in kwh for f in _per("quantity", "kwh", own_and_near, quantity)), 2, 10),
                  "amount_rs": _around((x * f for x in kwh for f in _per("amount_rs", "kwh", own_and_near, rs)), 2, 10)}
    for f, values in (tries | known).items():
        for v in values:
            if not _same(p.get(f), v):
                yield {**p, f: v}


def _original(p: dict, row: Mapping, clues: Clues | None) -> dict | None:
    """The payload as it was written, when it can be proven: the one whose fingerprint is the sealed one."""
    changed = [f for f in COLUMNS if not _same(p.get(f), row[f])][:6]
    for n in range(1, len(changed) + 1):
        for some in itertools.combinations(changed, n):
            q = {**p, **{f: row[f] for f in some}}
            if fingerprint(q) == row["hash"]:
                return q
    if clues is not None:
        return next((q for q in _guesses(p, clues) if fingerprint(q) == row["hash"]), None)
    return None


def _check_row(row: Mapping, keys: Keys, clues: Clues | None) -> tuple[list[Problem], str | None, dict | None]:
    """(what is wrong inside this row, its proven fingerprint, its proven payload)."""
    out: list[Problem] = []

    def add(f: str, said: Any, should: Any, what: str) -> None:
        out.append(Problem(row["receipt_id"], row["seq"], f, said, should, what))

    p = row["payload"]
    if not isinstance(p, dict):
        add("payload", "unreadable", None, "the receipt's contents cannot be read")
        return out, None, None
    fp = fingerprint(p)
    if fp != row["hash"]:
        if sealed(keys, p.get("receipt_id"), fp, row["sig"]):
            add("hash", row["hash"], fp, "the stored fingerprint was changed")
        else:
            q = _original(p, row, clues)
            if q is None or not sealed(keys, q.get("receipt_id"), row["hash"], row["sig"]):
                add("payload", fp, row["hash"], "the contents no longer match the receipt's fingerprint")
                return out, None, None
            for f in q:
                if not _same(p.get(f), q[f]):
                    add(f, p.get(f), q[f], f"{f} was changed in the stored receipt")
            p, fp = q, row["hash"]
    elif not sealed(keys, p.get("receipt_id"), fp, row["sig"]):
        add("sig", row["sig"], None, "this receipt was not written by the ledger: its seal is wrong")
        return out, None, None
    if p.get("hash") != fp and not out:
        add("hash", p.get("hash"), fp, "the fingerprint inside the receipt was changed")
    for f in COLUMNS:
        if not _same(row[f], p.get(f)) and not any(x.field == f for x in out):
            add(f, row[f], p.get(f), f"{f} was changed")
    return out, fp, p


def _out_of_place(ns: list[int]) -> list[tuple[int, int]]:
    """(index, right index) of the receipts that are not where their number puts them. When many are off because a
    few were moved, only those few are named (all others keep their order)."""
    right = {n: i for i, n in enumerate(sorted(ns))}
    off = [(i, right[n]) for i, n in enumerate(ns) if right[n] != i]
    if len(off) <= 10:
        return off
    tails: list[int] = []  # longest run of receipts that are in order
    idx: list[int] = []
    prev: dict[int, int | None] = {}
    for i, n in enumerate(ns):
        k = bisect_left(tails, n)
        tails[k:k + 1], idx[k:k + 1] = [n], [i]
        prev[i] = idx[k - 1] if k else None
    keep: set[int] = set()
    at: int | None = idx[-1]
    while at is not None:
        keep.add(at)
        at = prev[at]
    return [(i, right[n]) for i, n in enumerate(ns) if i not in keep]


def check(rows: list[Mapping], head: Head | None, keys: Keys) -> list[Problem]:
    """Everything that is wrong with the ledger, in receipt order. `rows` in the order they are stored."""
    out: list[Problem] = []
    known: dict[str, set] | None = None
    proven: dict[int, tuple[str, dict, int, Any]] = {}  # number -> fingerprint, payload, index, receipt id shown
    damaged: dict[int, str] = {}  # number -> receipt id of rows whose contents cannot be proven
    order: list[int] = []
    looked = 0
    for i, row in enumerate(rows):
        problems, fp, p = _check_row(row, keys, None)
        if problems and looked < MAX_GUESSED and any(x.field == "payload" for x in problems) and isinstance(row["payload"], dict):
            looked += 1
            known = known or _known_values(rows)
            problems, fp, p = _check_row(row, keys, (known, _neighbours(rows, i)))
        n = number(p.get("receipt_id")) if p is not None else None
        if fp is None or n is None or p is None:
            damaged.setdefault(number(row["receipt_id"]) or 0, row["receipt_id"])
        elif n in proven:
            problems = [Problem(row["receipt_id"], row["seq"], "row", "a copy", None, f"this is a second copy of R{n:06d}")]
        else:
            proven[n] = (fp, p, i, row["receipt_id"])
            order.append(n)
        out += problems

    for i, right in _out_of_place(order):
        n = order[i]
        out.append(Problem(f"R{n:06d}", rows[proven[n][2]]["seq"], "position", i + 1, right + 1, "this receipt was moved"))

    for n, (_, p, i, _) in proven.items():
        before = proven[n - 1][0] if n - 1 in proven else GENESIS if n == 1 else None
        if before is not None and p.get("prev_hash") != before:
            out.append(Problem(f"R{n:06d}", rows[i]["seq"], "prev_hash", p.get("prev_hash"), before,
                               "this receipt does not follow the one before it"))

    last = max(proven, default=0)
    if head is not None and sealed(keys, head.receipt_id, head.hash, head.sig):
        if head.count in proven and proven[head.count][0] != head.hash:
            out.append(Problem(head.receipt_id, None, "hash", proven[head.count][0], head.hash,
                               "the last receipt is not the one the sealed head names"))
        for n in sorted(n for n in proven if n > head.count):
            out.append(Problem(f"R{n:06d}", rows[proven[n][2]]["seq"], "head", f"R{n:06d}", head.receipt_id,
                               "this receipt comes after the sealed head"))
        last = head.count
    elif rows or head is not None:
        out.append(Problem(None, None, "head", head.receipt_id if head else "missing", f"R{last:06d}" if last else None,
                           "the sealed head was changed" if head else "the sealed head is missing"))
    present = max((n for n in proven if n <= last), default=0)
    for n in range(1, last + 1):
        if n not in proven and n not in damaged:
            after = proven.get(n + 1)
            out.append(Problem(f"R{n:06d}", None, "row", "missing", after[1]["prev_hash"] if after else head.hash if head and n == last else None,
                               "this receipt was cut off the end" if n > present else "this receipt was deleted"))
    out.sort(key=lambda x: (number(x.receipt_id) or 0, x.receipt_id is None))
    return out
