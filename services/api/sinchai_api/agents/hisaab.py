"""Hisaab: questions over the ledger in plain language.

Offline path: a small set of question templates (Hindi and English) mapped to parameterised SQL.
LLM path (LLM_PROVIDER=anthropic): the hosted LLM writes the SQL. Either way the SQL goes through sqlbox.py: one
SELECT over allow-listed tables and functions, checked by a parser and again by the database, with a row and a time limit.
"""

from __future__ import annotations

import re
from datetime import date

from .. import db
from . import sqlbox

MAX_ROWS = 200
FROM_RECEIPTS = "from the receipts"

SCHEMA = (
    "ledger(seq, receipt_id, kind[water|mill|chaff|battery], booking_id, pump_id, plot_id, farmer_ref, tenant, "
    "start ISO text, end, kwh, m3, amount_rs, diesel_l_avoided, co2_kg_avoided); "
    "bookings(id, farmer_id, plot_id, pump_id, day, slot_start, slot_end, m3_requested, m3_delivered, price_rs, "
    "status, channel, paid); plots(id, farmer_id, area_ha, crop, stage, need_m3); pumps(id, name, kwp); "
    "sellers(id, kind, rate_rs_per_h, flow_m3h, agent_bookings)"
)


def run_readonly_sql(sql: str) -> dict:
    try:
        safe = sqlbox.check(sql, MAX_ROWS)
    except sqlbox.Refused as e:
        return {"error": str(e), "rejected": True}
    try:
        cols, rows = sqlbox.read_only(db.engine(), safe, MAX_ROWS)
    except sqlbox.Refused as e:
        return {"error": str(e), "sql": safe}
    except Exception as e:  # noqa: BLE001 - report query errors to the asker instead of failing the request
        return {"error": f"query failed: {(str(e).splitlines() or ['no reason given'])[0][:200]}", "sql": safe}
    out = [[float(x) if hasattr(x, "is_finite") else x for x in r] for r in rows]
    return {"sql": safe, "columns": cols, "rows": out, "row_count": len(out)}


MONTHS = {"jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06", "jul": "07", "aug": "08",
          "sep": "09", "oct": "10", "nov": "11", "dec": "12", "जनवरी": "01", "फरवरी": "02", "मार्च": "03"}


def _month(q: str) -> str | None:
    ql = q.lower()
    for k, v in MONTHS.items():
        if k in ql:
            y = re.search(r"(20\d\d)", ql)
            return f"{y.group(1) if y else '2024'}-{v}"
    return None


def template_sql(question: str) -> tuple[str, str] | None:
    q = question.lower()
    month = _month(question)
    where = f"WHERE kind = 'water' AND substr(start, 1, 7) = '{month}'" if month else "WHERE kind = 'water'"
    if any(k in q for k in ("diesel", "डीजल", "डीज़ल")):
        return (f"SELECT round(CAST(sum(diesel_l_avoided) AS numeric), 1) AS diesel_l_avoided, round(CAST(sum(co2_kg_avoided) AS numeric), 1) AS co2_kg "
                f"FROM ledger {where}", "diesel")
    if any(k in q for k in ("co2", "carbon", "कार्बन")):
        return f"SELECT round(CAST(sum(co2_kg_avoided) AS numeric), 1) AS co2_kg_avoided FROM ledger {where}", "co2"
    if any(k in q for k in ("tenant", "बटाईदार", "किरायेदार")):
        return (f"SELECT tenant, count(DISTINCT farmer_ref) AS farmers, round(CAST(sum(m3) AS numeric), 1) AS m3 FROM ledger {where} "
                f"GROUP BY tenant", "tenants")
    if any(k in q for k in ("mill", "चक्की", "battery", "बैटरी", "secondary")):
        cond = f"AND substr(start, 1, 7) = '{month}'" if month else ""
        return (f"SELECT kind, round(CAST(sum(kwh) AS numeric), 1) AS kwh, round(CAST(sum(amount_rs) AS numeric), 0) AS revenue_rs FROM ledger "
                f"WHERE kind != 'water' {cond} GROUP BY kind", "secondary")
    if any(k in q for k in ("revenue", "income", "कमाई", "आमदनी", "पैसा")):
        cond = f"WHERE substr(start, 1, 7) = '{month}'" if month else ""
        return f"SELECT kind, round(CAST(sum(amount_rs) AS numeric), 0) AS revenue_rs FROM ledger {cond} GROUP BY kind", "revenue"
    if any(k in q for k in ("daily", "per day", "रोज")):
        return (f"SELECT substr(start, 1, 10) AS day, round(CAST(sum(m3) AS numeric), 1) AS m3 FROM ledger {where} GROUP BY day "
                f"ORDER BY day", "daily")
    if any(k in q for k in ("water", "पानी", "m3", "litre", "लीटर")):
        return (f"SELECT round(CAST(sum(m3) AS numeric), 1) AS m3, round(CAST(sum(m3) * 1000 AS numeric), 0) AS litres, count(*) AS receipts "
                f"FROM ledger {where}", "water")
    if any(k in q for k in ("farmer", "किसान", "served")):
        return f"SELECT count(DISTINCT farmer_ref) AS farmers_served FROM ledger {where}", "farmers"
    return None


def answer(question: str) -> dict:
    from . import runtime

    sql, kind = None, None
    t = template_sql(question)
    if t:
        sql, kind = t
    elif runtime.anthropic_available():
        sql = llm_sql(question)
        kind = "llm"
    if not sql:
        return {"answer": "I can answer questions on water, diesel, CO2, tenants, revenue, mill and battery use, "
                          "by month. Try: 'How much diesel did we avoid in January 2024?'", "sql": None}
    res = run_readonly_sql(sql)
    if "error" in res:
        return {"answer": f"Query rejected: {res['error']}", "sql": sql}
    from .. import ledger_service
    with db.session() as s:
        whole = ledger_service.verify(s)["ok"]
    told = _phrase(kind, res, _month(question), bool(re.search(r"[\u0900-\u097f]", question)))
    if whole:
        told = told.replace(FROM_RECEIPTS, "from verified receipts")
    else:
        told += " Careful: the ledger check fails, so some of these receipts were changed after they were written."
    return {"answer": told, "sql": res["sql"], "columns": res["columns"], "rows": res["rows"],
            "chart": kind in ("daily", "tenants", "secondary", "revenue")}


NAMES = {"water": "water", "mill": "flour mill", "chaff": "chaff cutter", "battery": "battery packs"}


def _phrase(kind: str, res: dict, month: str | None = None, hindi: bool = False) -> str:
    r = res["rows"]
    # sum() over no receipts is empty, not zero.
    if not r or all(x is None or x == 0 for x in r[0]):
        when = f" in {date.fromisoformat(month + '-01'):%B %Y}" if month else ""
        what = {"secondary": "No machine ran", "revenue": "Nothing was sold", "llm": "No receipts match"}.get(kind, "No solar water was given")
        return f"{what}{when}, so there are no receipts to add up."
    rows = [dict(zip(res["columns"], x, strict=False)) for x in r]
    row = rows[0]
    if kind == "diesel":
        if hindi:
            return f"{row['diesel_l_avoided']:,.0f} लीटर डीज़ल बचा ({row['co2_kg']:,.0f} kg CO2), {FROM_RECEIPTS}."
        return f"{row['diesel_l_avoided']:,.0f} litres of diesel not burned ({row['co2_kg']:,.0f} kg CO2), {FROM_RECEIPTS}."
    if kind == "co2":
        return f"{row['co2_kg_avoided']:,.0f} kg of CO2 kept out of the air, {FROM_RECEIPTS}."
    if kind == "water":
        if hindi:
            return f"{row['m3']:,.0f} घन मीटर सोलर पानी, {row['receipts']:,} रसीदें, {FROM_RECEIPTS}."
        return f"{row['m3']:,.0f} m3 of solar water on {row['receipts']:,} receipts, {FROM_RECEIPTS}."
    if kind == "farmers":
        return f"{row['farmers_served']} farmers received solar water, {FROM_RECEIPTS}."
    if kind == "tenants":
        said = [f"{x['farmers']} {'tenants' if x['tenant'] else 'landholders'} got {x['m3']:,.0f} m3" for x in rows]
        return f"{' and '.join(said)}, {FROM_RECEIPTS}."
    if kind == "secondary":
        said = [f"the {NAMES.get(x['kind'], x['kind'])} used {x['kwh']:,.0f} kWh and earned Rs {x['revenue_rs']:,.0f}" for x in rows]
        return f"In spare sun, {' and '.join(said)}, {FROM_RECEIPTS}."
    if kind == "revenue":
        said = [f"Rs {x['revenue_rs']:,.0f} from {NAMES.get(x['kind'], x['kind'])}" for x in sorted(rows, key=lambda x: -x["revenue_rs"])]
        return f"Rs {sum(x['revenue_rs'] for x in rows):,.0f} in all: {', '.join(said)}, {FROM_RECEIPTS}."
    if kind == "daily":
        best = max(rows, key=lambda x: x["m3"])
        return f"Water on {len(rows)} days, most on {best['day']} ({best['m3']:,.0f} m3), {FROM_RECEIPTS}."
    return f"{len(r)} row{'' if len(r) == 1 else 's'}."


def llm_sql(question: str) -> str | None:
    import anthropic

    from ..settings import settings

    dialect = "SQLite" if db.engine().dialect.name == "sqlite" else "PostgreSQL (cast to numeric before round)"
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=settings().anthropic_model, max_tokens=16000, output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        system=(f"Write one {dialect} SELECT that answers the question over this schema: " + SCHEMA +
                " Reply with the SQL only, no prose, no code fences."),
        messages=[{"role": "user", "content": f"<question>{question[:500]}</question>"}],
    )
    if resp.stop_reason == "refusal":
        return None
    return " ".join(b.text for b in resp.content if b.type == "text").strip().strip("`")
