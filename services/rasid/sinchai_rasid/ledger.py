"""Rasid: verified receipts and an append-only, hash-chained ledger.

Every completed run of water or of a machine produces one receipt. Each receipt carries the SHA-256 of the
previous one, so a past receipt cannot be edited or deleted without every later one changing too. The chain alone
does not show receipts cut off the end, or a chain rebuilt by somebody with write access: integrity.py adds a seal
to every receipt and to the end of the ledger, and names what was changed.

A Merkle root over a period's receipt hashes goes into each funder report and claim pack, so a funder can check a
single receipt against the report without the whole ledger.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from sinchai_schemas import constants as C

GENESIS = "0" * 64


def diesel_avoided_l(m3: float) -> float:
    """Diesel a 5 HP diesel pump would burn to deliver the same water (constants, ACIAR)."""
    return m3 / C.get("diesel_pump_flow_m3h") * C.get("diesel_l_per_hour_5hp")


def co2_avoided_kg(diesel_l: float) -> float:
    return diesel_l * C.get("co2_kg_per_l_diesel")


@dataclass
class Receipt:
    receipt_id: str
    kind: str  # "water" | "mill" | "chaff" | "battery"
    booking_id: str | None
    pump_id: str
    plot_id: str | None
    farmer_ref: str | None  # pseudonymous id, never a name or phone number
    tenant: bool | None
    start: str
    end: str
    kwh: float
    m3: float  # what is paid for: from the water meter, or estimated from the drive (see method)
    m3_meter: float | None = None  # the water meter's reading, when it counted this water
    m3_drive: float | None = None  # the drive's own count of the same water, from its speed
    quantity: float | None = None  # kg milled, hours cut, packs charged
    tariff_rs: float = 0.0
    amount_rs: float = 0.0
    diesel_l_avoided: float = 0.0
    co2_kg_avoided: float = 0.0
    method: str = "drive-estimate"  # how m3 was obtained
    prev_hash: str = GENESIS
    hash: str = ""

    def payload(self) -> dict:
        d = asdict(self)
        d.pop("hash")
        return d

    def compute_hash(self) -> str:
        blob = json.dumps(self.payload(), sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(blob.encode()).hexdigest()


def make_water_receipt(receipt_id: str, booking_id: str, pump_id: str, plot_id: str, farmer_ref: str,
                       tenant: bool, start: str, end: str, kwh: float, m3: float, tariff_rs_per_m3: float,
                       m3_meter: float | None = None, m3_drive: float | None = None, owner: bool = False) -> Receipt:
    """`owner`: water on the pump owner's own field. It had solar water before anybody shared the pump, so it saves no diesel."""
    dl = 0.0 if owner else diesel_avoided_l(m3)
    return Receipt(
        receipt_id=receipt_id, kind="water", booking_id=booking_id, pump_id=pump_id, plot_id=plot_id,
        farmer_ref=farmer_ref, tenant=tenant, start=start, end=end, kwh=round(kwh, 4), m3=round(m3, 3),
        m3_meter=None if m3_meter is None else round(m3_meter, 3), m3_drive=None if m3_drive is None else round(m3_drive, 3),
        tariff_rs=tariff_rs_per_m3, amount_rs=round(m3 * tariff_rs_per_m3, 2),
        diesel_l_avoided=round(dl, 4), co2_kg_avoided=round(co2_avoided_kg(dl), 4),
        method="flow-meter" if m3_meter is not None else "drive-estimate",
    )


def own_field(r: Receipt) -> bool:
    """Water on the owner's own field: the only water that is written down without any diesel saved."""
    return r.kind == "water" and r.m3 >= 0.1 and r.diesel_l_avoided == 0


def load_quantity(kind: str, kwh: float) -> tuple[float, float]:
    """(kg ground, hours of cutting or packs charged; Rs earned) for a machine's energy."""
    if kind == "mill":
        kg = kwh / C.get("mill_kwh_per_kg")
        return kg, kg * C.get("mill_rs_per_kg")
    if kind == "chaff":
        h = kwh / C.get("chaff_cutter_kw")
        return h, h * C.get("chaff_cutter_rs_per_hour")
    if kind == "battery":
        packs = kwh / C.get("battery_pack_kwh")
        return packs, packs * C.get("battery_pack_rs_per_charge")
    raise KeyError(kind)


def make_load_receipt(receipt_id: str, kind: str, pump_id: str, start: str, end: str, kwh: float) -> Receipt:
    qty, rs = load_quantity(kind, kwh)
    return Receipt(receipt_id=receipt_id, kind=kind, booking_id=None, pump_id=pump_id, plot_id=None, farmer_ref=None,
                   tenant=None, start=start, end=end, kwh=round(kwh, 4), m3=0.0, quantity=round(qty, 2),
                   amount_rs=round(rs, 2), method="drive-energy" if kind != "battery" else "charger-energy")


@dataclass
class Ledger:
    path: Path | None = None
    receipts: list[Receipt] = field(default_factory=list)

    @property
    def head(self) -> str:
        return self.receipts[-1].hash if self.receipts else GENESIS

    def append(self, r: Receipt) -> Receipt:
        r.prev_hash = self.head
        r.hash = r.compute_hash()
        self.receipts.append(r)
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(asdict(r), default=str) + "\n")
        return r

    def verify(self) -> tuple[bool, int | None]:
        """Return (ok, index of the first bad receipt)."""
        prev = GENESIS
        for i, r in enumerate(self.receipts):
            if r.prev_hash != prev or r.compute_hash() != r.hash:
                return False, i
            prev = r.hash
        return True, None

    @classmethod
    def load(cls, path: Path) -> Ledger:
        led = cls(path=None)
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    led.receipts.append(Receipt(**json.loads(line)))
        led.path = path
        return led


def merkle_root(hashes: list[str]) -> str:
    if not hashes:
        return GENESIS
    level = [bytes.fromhex(h) for h in hashes]
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [hashlib.sha256(level[i] + level[i + 1]).digest() for i in range(0, len(level), 2)]
    return level[0].hex()


def merkle_proof(hashes: list[str], index: int) -> list[tuple[str, str]]:
    """Sibling path for leaf `index`: list of (side, hash)."""
    level = [bytes.fromhex(h) for h in hashes]
    proof = []
    i = index
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        sib = i ^ 1
        proof.append(("L" if sib < i else "R", level[sib].hex()))
        level = [hashlib.sha256(level[j] + level[j + 1]).digest() for j in range(0, len(level), 2)]
        i //= 2
    return proof


def verify_proof(leaf: str, proof: list[tuple[str, str]], root: str) -> bool:
    h = bytes.fromhex(leaf)
    for side, sib in proof:
        s = bytes.fromhex(sib)
        h = hashlib.sha256(s + h if side == "L" else h + s).digest()
    return h.hex() == root
