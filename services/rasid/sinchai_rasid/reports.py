"""Funder reports and Anudan Meter claim packs from the Rasid ledger (CSV, JSON and PDF)."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sinchai_schemas import constants as C

from .ledger import Receipt, merkle_root, own_field


def summarise(receipts: list[Receipt]) -> dict:
    water = [r for r in receipts if r.kind == "water"]
    farmers = {r.farmer_ref for r in water}
    tenants = {r.farmer_ref for r in water if r.tenant}
    return {
        "receipts": len(receipts),
        "water_receipts": len(water),
        "m3": round(sum(r.m3 for r in water), 1),
        "own_field_m3": round(sum(r.m3 for r in water if own_field(r)), 1),  # the owners' own, in m3 but not in the diesel or the CO2
        "pump_kwh": round(sum(r.kwh for r in water), 1),
        "secondary_kwh": round(sum(r.kwh for r in receipts if r.kind != "water"), 1),
        "diesel_l_avoided": round(sum(r.diesel_l_avoided for r in water), 1),
        "co2_kg_avoided": round(sum(r.co2_kg_avoided for r in water), 1),
        "farmers_served": len(farmers),
        "tenant_farmers_served": len(tenants),
        "water_revenue_rs": round(sum(r.amount_rs for r in water), 0),
        "secondary_revenue_rs": round(sum(r.amount_rs for r in receipts if r.kind != "water"), 0),
        "merkle_root": merkle_root([r.hash for r in receipts]),
        "first": receipts[0].start if receipts else None,
        "last": receipts[-1].end if receipts else None,
    }


def to_csv(receipts: list[Receipt]) -> str:
    buf = io.StringIO()
    if not receipts:
        return ""
    w = csv.DictWriter(buf, fieldnames=list(asdict(receipts[0]).keys()))
    w.writeheader()
    for r in receipts:
        w.writerow(asdict(r))
    return buf.getvalue()


def _diesel_pump_flow(receipts: list[Receipt]) -> str:
    """The flow these receipts were written with; it may have been changed since, or in the middle of the period."""
    per_l = C.get("diesel_l_per_hour_5hp")
    flows = [round(r.m3 / r.diesel_l_avoided * per_l) for r in receipts if r.kind == "water" and r.m3 >= 1 and r.diesel_l_avoided > 0]
    lo, hi = (min(flows), max(flows)) if flows else (C.get("diesel_pump_flow_m3h"),) * 2
    return f"{lo:g}" if lo == hi else f"{lo:g} to {hi:g}"


def how_counted(receipts: list[Receipt]) -> str:
    """Who counted the water on these receipts: the meter, or the drive when the meter was silent."""
    water = [r for r in receipts if r.kind == "water"]
    n, met = len(water), sum(r.method == "flow-meter" for r in water)
    if not n:
        return "No water in this period"
    by_drive = "worked out from the power and speed of the Altivar drive with the pump curve"
    if not met:
        return f"Water {by_drive}, as no water meter was reporting"
    if met < n:
        return f"Water counted by the water meter on {met:,} of {n:,} receipts; on the other {n - met:,} the meter was silent and the water was {by_drive}"
    beside = "; the drive's own count stands beside it on each receipt" if all(r.m3_drive is not None for r in water) else ""
    return f"Water counted by the water meter{beside}"


def _own_field_said(s: dict) -> str:
    if not s["own_field_m3"]:
        return "No water went to a pump owner's own field"
    return (f"{s['own_field_m3']:,} m3 went to the pump owners' own fields, which had solar water before; it is counted as water, "
            f"but not in the diesel or the CO2")


def claim_pack(receipts: list[Receipt], funder: str, period_from: date, period_to: date, label: str | None = None) -> dict:
    """An Anudan Meter claim: totals, method statement, factors with sources, receipt hashes. Its texts carry no full stop
    at the end: the page or the letter that prints them sets it. `label`: says that the village is a simulated one."""
    sel = [r for r in receipts if period_from.isoformat() <= r.start[:10] <= period_to.isoformat()]
    s = summarise(sel)
    return {
        "funder": funder,
        "label": label,
        "period": [period_from.isoformat(), period_to.isoformat()],
        "totals": s,
        "method": {
            "water": how_counted(sel),
            "own_field": _own_field_said(s),
            "diesel_counterfactual": f"{C.get('diesel_l_per_hour_5hp')} L/h for a 5 HP diesel pump delivering "
                                     f"{_diesel_pump_flow(sel)} m3/h",
            "co2_factor_kg_per_l": C.get("co2_kg_per_l_diesel"),
            "sources": {
                "diesel": C.entry("diesel_l_per_hour_5hp").source_url,
                "co2": C.entry("co2_kg_per_l_diesel").source_url,
            },
            "integrity": "Each receipt is fingerprinted (SHA-256), chained to the one before and sealed (HMAC-SHA256); "
                         "Merkle root over the period's receipts",
        },
        "subsidy_equivalent_rs": round(s["diesel_l_avoided"] * C.get("bihar_diesel_subsidy_rs_per_l"), 0),
        "receipt_hashes": [r.hash for r in sel],
        "status": "Measurement-and-verification certificate (not a registered carbon credit)",
    }


def write_pdf(receipts: list[Receipt], path: Path, title: str = "SinchaiSlot funder report",
              checked: tuple[bool, int, int] | None = None, label: str | None = None) -> Path:
    """`checked`: the result of the ledger check made for this report (passed, receipts checked, problems found).
    `label`: says under the title and at the foot of every page that the village is a simulated one."""
    s = summarise(receipts)
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm)
    rows = [
        ["Water delivered", f"{s['m3']:,} m3"],
        ["  of it on the owners' own fields", f"{s['own_field_m3']:,} m3 (no diesel counted)"],
        ["Pump energy (solar)", f"{s['pump_kwh']:,} kWh"],
        ["Secondary-load energy", f"{s['secondary_kwh']:,} kWh"],
        ["Diesel avoided", f"{s['diesel_l_avoided']:,} L"],
        ["CO2 avoided", f"{s['co2_kg_avoided']:,} kg"],
        ["Farmers served (tenants)", f"{s['farmers_served']} ({s['tenant_farmers_served']})"],
        ["Receipts", f"{s['receipts']}"],
        ["Merkle root", s["merkle_root"][:32] + "..."],
    ]
    if checked is not None:
        ok, n, bad = checked
        rows.append(["Ledger check", f"passed, {n} receipts" if ok else f"FAILED: {bad} problems in {n} receipts"])
    t = Table(rows, colWidths=[70 * mm, 95 * mm])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 10),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#3D4A43")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8D2CC")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    recent = [["Receipt", "Start", "m3", "kWh", "Diesel L", "Hash"]] + [
        [r.receipt_id, r.start[:16], f"{r.m3:.1f}", f"{r.kwh:.2f}", f"{r.diesel_l_avoided:.2f}", r.hash[:10]]
        for r in [x for x in receipts if x.kind == "water"][-25:]
    ]
    t2 = Table(recent, repeatRows=1)
    t2.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EFEA")),
    ]))

    def foot(canvas, page) -> None:
        canvas.setFont("Helvetica", 8)
        canvas.drawString(18 * mm, 10 * mm, f"{title}{f', {label}' if label else ''}, page {page.page}")

    doc.build([
        Paragraph(title, styles["Title"]),
        *([Paragraph(f"<b>{label}</b>", styles["Normal"])] if label else []),
        Paragraph(f"Period {s['first'] or '-'} to {s['last'] or '-'}", styles["Normal"]),
        Spacer(1, 6 * mm), t, Spacer(1, 8 * mm),
        Paragraph("Latest water receipts", styles["Heading3"]), t2,
        Spacer(1, 6 * mm),
        Paragraph(f"{how_counted(receipts)}. {_own_field_said(s)}. Diesel and CO2 factors as cited in the claim pack. "
                  "Receipts are chained and sealed when they are written; the ledger check compares "
                  "every field with what was sealed.", styles["Italic"]),
    ], onFirstPage=foot, onLaterPages=foot)
    return path


def write_json(obj: dict, path: Path) -> Path:
    path.write_text(json.dumps(obj, indent=2, default=str))
    return path
