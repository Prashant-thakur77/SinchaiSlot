"""Hisaab: questions over the ledger in plain language.

Offline path: the words of the question choose one of a few queries (Hindi and English). Every word has to be known. A
question about one person, or with a word or a time that is not understood, gets no number: a total that answers another
question looks just like an answer. Every answer says which days it covers.
LLM path (LLM_PROVIDER=anthropic): the hosted LLM writes the SQL. Either way the SQL goes through sqlbox.py: one
SELECT over allow-listed tables and functions, checked by a parser and again by the database, with a row and a time limit.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta

from sinchai_schemas import constants as C

from .. import db
from . import sqlbox
from .nlu import DEVANAGARI_DIGITS

MAX_ROWS = 200

SCHEMA = (
    "ledger(seq, receipt_id, kind[water|mill|chaff|battery], booking_id, pump_id, plot_id, farmer_ref, tenant, "
    "start ISO text, end, kwh, m3, amount_rs, diesel_l_avoided, co2_kg_avoided); "
    "bookings(id, farmer_id, plot_id, pump_id, day, slot_start, slot_end, m3_requested, m3_delivered, price_rs, "
    "status, channel, paid, booked_by[wife|mother|daughter|sister|woman|husband|father|son|brother|man, NULL when nobody noted who booked]); plots(id, farmer_id, area_ha, crop, stage, need_m3); pumps(id, name, kwp); "
    "sellers(id, kind, rate_rs_per_h, flow_m3h, agent_bookings); "
    "refusals(id, day, at, farmer_id, plot_id, pump_id, crop, m3, kattha, need_by, outcome[no water yet|called back|solar water|other pump]): fields told no; "
    "credits(farmer_id, booking_id, pump_id, amount_rs, fee_rs, due, paid_on, NULL while it is owed): the part of a price that is paid after harvest"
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


def _all(sql: str) -> list[list]:
    return run_readonly_sql(sql).get("rows") or []


# ---------------------------------------------------------------- the period

EN_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
HI_MONTHS = ("जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर")
_SPELT = {**{m.lower(): i for i, m in enumerate(EN_MONTHS, 1)}, **{m[:3].lower(): i for i, m in enumerate(EN_MONTHS, 1)},
          **{m: i for i, m in enumerate(HI_MONTHS, 1)}, "sept": 9, "सितम्बर": 9, "अक्तूबर": 10, "नवम्बर": 11, "दिसम्बर": 12}
_M = "(?P<m>" + "|".join(sorted(_SPELT, key=len, reverse=True)) + ")"
_Y = r"(?:\s*,?\s*(?P<y>20\d\d))?"
_B, _E = r"(?<![0-9a-z\u0900-\u0963\u0966-\u097f])", r"(?![0-9a-z\u0900-\u0963\u0966-\u097f])"  # \b does not know the vowel signs of Hindi
_ORD = r"(?:st|nd|rd|th)?"


def _word(*said: str) -> re.Pattern[str]:
    return re.compile(f"{_B}(?:{'|'.join(said)}){_E}")


DATES = [re.compile(_B + p + _E) for p in (
    r"(?P<y>20\d\d)-(?P<n>\d\d)-(?P<d>\d\d)", r"(?P<y>20\d\d)-(?P<n>\d\d)",
    rf"(?P<d>\d{{1,2}}){_ORD}\s+(?:of\s+)?{_M}{_Y}", rf"{_M}\s+(?P<d>\d{{1,2}}){_ORD}{_Y}", _M + _Y, r"(?P<y>20\d\d)")]
RELATIVE = {
    "last month": _word("(?:last|previous|past) month", "पिछले (?:महीने|माह)", "pich+le (?:mahine|maah)"),
    "this month": _word("this month", "इस (?:महीने|माह)", "is (?:mahine|maah)"),
    "last week": _word("(?:last|previous|past) week", "पिछले (?:हफ्ते|सप्ताह)", "pich+le (?:hafte|saptah)"),
    "this week": _word("this week", "इस (?:हफ्ते|सप्ताह)", "is (?:hafte|saptah)"),
    "last year": _word("(?:last|previous|past) year", "पिछले (?:साल|वर्ष)", "pich+le saal"),
    "this year": _word("this year", "इस (?:साल|वर्ष)", "is saal"),
    "yesterday": _word("yesterday", "कल", "kal"),
    "today": _word("today", "आज", "aaj"),
    "last days": _word(r"(?:last|past|पिछले|pich+le) (?P<n>[1-9]\d{0,2}) (?:days|दिन|दिनों|din|dino)"),
}
HI_RELATIVE = {"last month": "पिछला महीना", "this month": "यह महीना", "last week": "पिछला हफ़्ता", "this week": "यह हफ़्ता",
               "last year": "पिछला साल", "this year": "यह साल", "yesterday": "बीता कल", "today": "आज", "last days": "पिछले दिन"}


def _day(d: date, hindi: bool = False, year: bool = True) -> str:
    return f"{d.day} {(HI_MONTHS if hindi else EN_MONTHS)[d.month - 1]}" + (f" {d.year}" if year else "")


def _span(a: date, b: date, hindi: bool = False) -> str:
    if a == b:
        return f"{_day(a, hindi)} को" if hindi else f"on {_day(a)}"
    first = _day(a, hindi, a.year != b.year)
    if hindi:
        return f"{first} से {_day(b, True)} तक"
    return f"from {a.day if (a.year, a.month) == (b.year, b.month) else first} to {_day(b)}"


def _month_end(y: int, m: int) -> date:
    return date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)


@dataclass(frozen=True)
class Period:
    """The days asked for, and those of them that the ledger covers (`first` after `last` when it covers none)."""

    a: date
    b: date
    first: date
    last: date
    how: str = "all"  # all, month, year, day or one of RELATIVE
    today: date | None = None

    def said(self, hindi: bool = False) -> str:
        months = HI_MONTHS if hindi else EN_MONTHS
        empty, part = self.first > self.last, (self.first, self.last) != (self.a, self.b)
        if self.how in ("month", "last month", "this month"):
            out = f"{months[self.a.month - 1]} {self.a.year}"
        elif self.how in ("year", "last year", "this year"):
            out = f"{self.a.year}"
        else:
            out, part = _span(self.a, self.b, hindi) if empty else _span(self.first, self.last, hindi), False
        if not out.startswith(("from", "on")) and not hindi:
            out = f"in {out}"
        elif hindi and self.how.split()[-1] in ("month", "year"):
            out += " में"
        notes = []
        if self.today is not None:
            notes.append(f"{HI_RELATIVE[self.how]}, {_day(self.today, True)} से गिनकर" if hindi else
                         f"{'these days' if self.how == 'last days' else self.how}, counted from {_day(self.today)}")
        if part and not empty:
            notes.append(f"रसीदें {_span(self.first, self.last, True)}" if hindi else f"receipts {_span(self.first, self.last)}")
        return out + (f" ({'; '.join(notes)})" if notes else "")


class NotAsked(ValueError):
    """No number is given: (English, Hindi) says why."""


def _relative(how: str, m: re.Match, today: date) -> tuple[date, date]:
    monday, month = today - timedelta(days=today.weekday()), today.replace(day=1)
    if how == "last days":
        return today - timedelta(days=int(m["n"]) - 1), today
    return {
        "last month": ((month - timedelta(days=1)).replace(day=1), month - timedelta(days=1)),
        "this month": (month, _month_end(month.year, month.month)),
        "last week": (monday - timedelta(days=7), monday - timedelta(days=1)), "this week": (monday, today),
        "last year": (date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)),
        "this year": (date(today.year, 1, 1), date(today.year, 12, 31)),
        "yesterday": (today - timedelta(days=1),) * 2, "today": (today, today),
    }[how]


def _period(t: str, ledger: tuple[date, date]) -> tuple[Period, str]:
    """The period in the question, and the question without it."""
    found: list[tuple[str, re.Match]] = []
    for how, p in RELATIVE.items():
        while m := p.search(t):
            found.append((how, m))
            t = f"{t[:m.start()]} . {t[m.end():]}"
    for p in DATES:
        while m := p.search(t):
            found.append(("date", m))
            t = f"{t[:m.start()]} . {t[m.end():]}"
    if not found:
        return Period(*ledger, *ledger), t
    if len(found) > 1:
        raise NotAsked("I can add up one period at a time.", "मैं एक बार में एक ही समय का जोड़ बता सकता हूँ।")
    how, m = found[0]
    today = None
    if how != "date":
        from ..state import get_state
        today = date.fromisoformat(get_state().day)
        a, b = _relative(how, m, today)
    else:
        g = m.groupdict()
        n = _SPELT[g["m"]] if g.get("m") else int(g["n"]) if g.get("n") else None
        d = int(g["d"]) if g.get("d") else None
        # A month without a year is the latest one the ledger can know.
        y = int(g["y"]) if g.get("y") else ledger[1].year - ((n or 1, d or 1) > (ledger[1].month, ledger[1].day))
        try:
            a = date(y, n or 1, d or 1)
        except ValueError:
            raise NotAsked("There is no such date.", "ऐसी कोई तारीख़ नहीं है।") from None
        how = "day" if d else "month" if n else "year"
        b = a if d else _month_end(y, n) if n else date(y, 12, 31)
    return Period(a, b, max(a, ledger[0]), min(b, ledger[1]), how, today), t


# ---------------------------------------------------------------- the words

def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


SUBJECTS = {
    "diesel": _set("diesel डीजल dijal dizal"),
    "co2": _set("co2 carbon emission emissions कार्बन"),
    "tenants": _set("tenant tenants landholder landholders sharecropper sharecroppers बटाईदार बटाईदारों किरायेदार किरायेदारों bataidar"),
    "mill": _set("mill flour चक्की chakki"), "chaff": _set("chaff cutter कुट्टी kutti"),
    "battery": _set("battery batteries pack packs बैटरी battri"),
    "machines": _set("machine machines secondary मशीन मशीनों मशीनें"),
    "energy": _set("energy kwh बिजली bijli"),
    "revenue": _set("revenue income earn earns earned earning earnings sales sold money paid pay collected rupees rs कमाई कमाया आमदनी "
                    "पैसा पैसे रुपये रुपए kamai kamaya paisa paise"),
    "keep": _set("keep keeps kept profit profits loss net margin cost costs expense expenses मुनाफा munafa खर्च kharch फायदा"),
    "owner": _set("owner owners मालिक मालिकों malik"),
    "water": _set("water पानी paani pani m3 m³ cubic"),
    "farmers": _set("farmer farmers people households families served किसान किसानों kisan kisano"),
    "receipts": _set("receipt receipts रसीद रसीदें रसीदों rasid"),
}
MACHINES = ("mill", "chaff", "battery")
LEFT = _set("left remains बचा बचता बची bacha bachta bachi")  # of money: what is kept
NEUTRAL = LEFT | _set(
    "a an the how much many what was were is are did do does has have had in on for from to by of and at with we us our you it its that all "
    "total totals altogether overall so far ever give gives gave given get gets got receive received take took taken use used uses deliver "
    "delivered pumped went go goes avoid avoided avoids save saved saves kept out air service services solar sun sunlight spare show tell me please amount "
    "number count sum during over there been made make makes litre litres liter liters metres meters kg village split between their "
    "कितना कितनी कितने क्या है हैं था थी थे हुआ हुई हुए दिया दी दिए दिये गया गई गए गये मिला मिली मिले का की के को में से ने और कुल सब सारा सभी पास "
    "बचाया लगा लिया ली निकला सोलर सूरज धूप बताओ बताइए बताइये दिखाओ अब तक घन मीटर लीटर हमने हमारा हमारी रहता रहा चली चला पंप पम्प साल "
    "kitna kitni kitne kya hai hain tha thi hua hui diya di diye gaya gayi mila mili mile ka ki ke ko mein se ne aur kul sab bachaya "
    "humne hamne batao bataiye dikhao ab tak")
PERSON = re.compile(
    f"{_B}(?:who|whom|whose|name|names|named|which (?:farmer|tenant|person|household|field|plot)s?|"
    f"(?:per|each|every|one|a|any|single|average|this|that) (?:farmer|tenant|person|household|field|plot|landholder)|"
    f"कौन|किस|किसने|किसको|किसका|किसे|नाम|kaun|kis|kisne|kisko|kiska|naam|h\\d+|(?:p\\d)?h\\d\\d+){_E}")
BY = {
    "day": _word("daily", "(?:per|each|every|by|which|what) day", "day by day", "रोज", "रोजाना", "हर दिन", "प्रतिदिन", "किस दिन", "roz", "har din", "kis din"),
    "month": _word("monthly", "(?:per|each|every|by|which|what) month", "month by month", "हर महीने", "किस महीने", "har mahine", "kis mahine"),
    "pump": _word("(?:per|each|every|by|which|what) pump", "all (?:the )?(?:three )?pumps", "हर (?:पंप|पम्प)", "किस (?:पंप|पम्प)", "har pump", "kis pump"),
}
MOST = _word("(?:the )?(?:most|highest|best|busiest)", "सबसे (?:ज्यादा|अधिक)", "sabse (?:zyada|jyada)")
COSTS = _word("after (?:all )?(?:the )?(?:costs|cost|expenses|upkeep)", "(?:खर्च|kharch) (?:के|ke|काटकर|निकालकर) ?(?:बाद|baad)?")
BEFORE_COSTS = _word("before (?:all )?(?:the )?(?:costs|expenses)")
COUNT_FARMERS = _word("how many (?:farmers|people|households|families)", "(?:number|count) of (?:farmers|people|households|families)",
                      "(?:farmers|people|households|families) (?:were )?served", "कितने किसान(?:ों)?", "kitne kisano?")
PUMP = re.compile(rf"{_B}(?:(?:pump|पंप|पम्प) ?(?:no|number|नंबर)? ?)?p ?(\d+){_E}|{_B}(?:pump|पंप|पम्प) ?(?:no|number|नंबर)? ?(\d+){_E}")

TOLD_NO = _word("(?:were |was |are |been |be |got |hear|heard )?(?:told|said) no", "(?:were |was |are |been )?(?:refused|turned away|turned down)", "(?:heard|hear|got) (?:a )?no", "refusals?",
                "(?:मना|इनकार) (?:किया|हुआ|हुई|हुए|किए|कर दिया|कर दिए|सुने|सुना)", "मना", "(?:नहीं|ना) (?:सुना|सुनी|सुने|बोला|कहा)", "mana (?:kiya|hua|hue|kar diya)", "mana")

WHO = _word("who(?:m)?", "which (?:farmer|person|household|field|plot)s?", "कौन(?: कौन)?(?: से)?(?: किसान| खेत)?", "किस(?:ने|को)?(?: किसान| खेत)?", "किसका", "किसे", "किन(?:को| किसानों को| किसानों)?", "kaun", "kis(?:ne|ko|ka)?", "kinko")
WOMEN = _word("(?:by )?(?:women|woman|ladies|wives)", "औरत(?:ें|ों)?(?: ने)?", "महिला(?:एं|एँ|ओं)?(?: ने)?", "aurat(?:on|en)?(?: ne)?", "mahila(?:on|en|yen)?(?: ne)?")
BOOKED = _word("book(?:ed|ing|ings|s)?(?: by)?(?: themselves| herself| on their own)?", "बुक(?:िंग)?(?: की| किया| किए)?")
HARVEST = _word("(?:after|until|till) (?:the )?harvest", "after-harvest", "(?:फसल|कटनी|कटाई) (?:के )?बाद", "fasal (?:ke )?baad", "harvest")
OWES = _word("(?:still )?(?:owes?|owed|owing|unpaid|outstanding|due)", "(?:has|have) (?:still )?(?:not|to) (?:yet )?(?:paid|pay)", "बाकी", "बकाया", "उधार", "(?:देना|नहीं दिया|नहीं दिए)", "baki", "baaki", "bakaya", "udhar")
ON_LISTS = _set("pump pumps field fields खेत खेतों लोग लोगों khet logo log today आज aaj still yet money पैसा पैसे रुपये paisa paise until till now season share shares part अभी abhi can खुद ख़ुद")

CAN = ("I can add up, for one pump or all of them, by day, month or year: water, diesel and CO2 avoided, income, what the owner keeps after costs, "
       "the tenants' share and the machines. Try: 'What did pump P1 earn in January 2024?'",
       "मैं रसीदों का जोड़ बता सकता हूँ, हर पंप का, दिन, महीने या साल का: पानी, बचा डीज़ल और CO2, कमाई, खर्च के बाद मालिक के पास क्या बचा, "
       "बटाईदारों का हिस्सा और मशीनें। जैसे: 'जनवरी 2024 में P1 की कमाई कितनी हुई?'")
NO_PERSON = ("The accounts do not tell what one farmer took or paid, or who: they add up a whole pump.",
             "हिसाब में किसी एक किसान का नाम या पानी नहीं बताया जाता, सिर्फ़ पूरे पंप का जोड़।")
NO_SUM = ("I have no sum for that question, so I give no number rather than a wrong one.",
          "इस सवाल का जोड़ मेरे पास नहीं है, इसलिए ग़लत अंक देने के बजाय मैं कोई अंक नहीं देता।")


@dataclass(frozen=True)
class Asked:
    kind: str
    period: Period
    pumps: tuple[str, ...]  # empty: all of them
    by: str | None = None  # day, month or pump
    only: tuple[str, ...] = ()  # kinds of receipt, where the question names them


def plain(question: str) -> str:
    """Lower case, Latin digits, no dots under letters and no marks."""
    t = unicodedata.normalize("NFC", question).replace("\u093c", "").translate(DEVANAGARI_DIGITS).lower()
    t = re.sub(r"['’]s\b", "", t)
    return " ".join(re.sub(r"[^0-9a-z\u0900-\u0963\u0966-\u097f³-]|(?<!\d)-|-(?!\d)", " ", t).split())


def _kind(s: set[str], words: set[str], t: str) -> tuple[str, tuple[str, ...]] | None:
    """The one sum these subjects ask for, or None: never the nearest one."""
    machines = tuple(m for m in MACHINES if m in s) or (MACHINES if "machines" in s else ())
    s = {"machines" if x in MACHINES else x for x in s}
    if "owner" in s or "keep" in s or "revenue" in s and words & LEFT:
        return ("keep", ()) if s <= {"owner", "keep", "revenue"} and (s != {"owner"} or words & LEFT) else None
    if "diesel" in s:
        return ("diesel", ()) if s <= {"diesel", "co2", "water", "farmers"} else None
    if "co2" in s:
        return ("co2", ()) if s <= {"co2", "water"} else None
    if "tenants" in s:
        return ("tenants", ()) if s <= {"tenants", "water", "farmers", "revenue"} else None
    if "revenue" in s:
        water = ("water",) if s & {"water", "farmers"} else ()
        return ("revenue", water + machines) if s <= {"revenue", "water", "farmers", "machines"} else None
    if "machines" in s:
        return ("machines", machines) if s <= {"machines", "energy"} else None
    if s <= {"farmers", "water"} and "farmers" in s and (s == {"farmers"} or COUNT_FARMERS.search(t)):
        return "farmers", ()
    if "water" in s:
        return ("water", ()) if s <= {"water", "farmers", "receipts"} else None
    return ("receipts", ()) if s == {"receipts"} else None


def understand(question: str, ledger: tuple[date, date], known_pumps: tuple[str, ...]) -> Asked:
    """What is asked, or NotAsked with the reason. Nothing in the question may be left over."""
    t = plain(question)
    period, t = _period(t, ledger)
    by = [k for k, p in BY.items() if p.search(t)]
    for p in BY.values():
        t = p.sub(" . ", t)
    if PERSON.search(t):
        raise NotAsked(*NO_PERSON)
    pumps = tuple(dict.fromkeys(f"P{a or b}" for a, b in PUMP.findall(t)))
    wrong = [x for x in pumps if x not in known_pumps]
    if wrong:
        raise NotAsked(f"There is no pump {wrong[0][:8]} in these accounts, only {', '.join(known_pumps)}.",
                       f"इस हिसाब में पंप {wrong[0][:8]} नहीं है, सिर्फ़ {', '.join(known_pumps)} हैं।")
    t = PUMP.sub(" . ", t)
    most, after = bool(MOST.search(t)), bool(COSTS.search(t))
    t = BEFORE_COSTS.sub(" . ", COSTS.sub(" . ", MOST.sub(" . ", t)))
    if most and not by:
        raise NotAsked(*NO_SUM)
    words = {w for w in t.replace(".", " ").split() if w != "pump" and w != "pumps"}
    subjects = {k for k, ws in SUBJECTS.items() if words & ws} | ({"keep"} if after else set())
    strange = sorted(words - NEUTRAL - frozenset().union(*SUBJECTS.values()), key=t.find)
    t = re.sub(r"not burn(?:ed|t)", " ", t)
    strange = [w for w in strange if w in t.split()]
    if strange:
        asked = re.search(re.escape(strange[0]), question, re.I)
        w = (asked.group() if asked else strange[0])[:24]
        raise NotAsked(f'I do not know "{w}" in these accounts, so I give no number rather than a wrong one.',
                       f'इस हिसाब में "{w}" मुझे नहीं पता, इसलिए ग़लत अंक देने के बजाय मैं कोई अंक नहीं देता।')
    if not subjects and (by or re.search(r"\b(?:pumped|(?:did|does|do|has|have)\b.* pump)\b", t)):
        subjects = {"water"}
    k = _kind(subjects, words, t)
    if k is None or len(by) > 1:
        raise NotAsked(*NO_SUM)
    group = by[0] if by else "pump" if len(pumps) > 1 else None
    if group and k[0] not in (*MEASURE, "keep") or group in ("day", "month") and k[0] == "keep":
        raise NotAsked(*NO_SUM)
    return Asked(k[0], period, pumps, group, k[1])


# ---------------------------------------------------------------- the queries

def _r(x: str, digits: int = 0) -> str:
    return f"round(CAST({x} AS numeric), {digits})"


MEASURE = {"water": ("m3", "sum(m3)"), "diesel": ("diesel_l_avoided", "sum(diesel_l_avoided)"),
           "co2": ("co2_kg_avoided", "sum(co2_kg_avoided)"), "revenue": ("revenue_rs", "sum(amount_rs)")}
KEY = {"day": "substr(start, 1, 10)", "month": "substr(start, 1, 7)", "pump": "pump_id"}
_MINUTES = ("(CAST(substr(\"end\", 12, 2) AS integer) - CAST(substr(start, 12, 2) AS integer)) * 60 "
            "+ CAST(substr(\"end\", 15, 2) AS integer) - CAST(substr(start, 15, 2) AS integer)")


def _where(q: Asked) -> str:
    out = [f"substr(start, 1, 10) BETWEEN '{q.period.a}' AND '{q.period.b}'"]
    if q.pumps:
        out.append(f"pump_id IN ({', '.join(repr(p) for p in q.pumps)})")
    if q.kind in ("water", "diesel", "co2", "tenants", "farmers"):
        out.append("kind = 'water'")
    elif q.only:
        out.append(f"kind IN ({', '.join(repr(k) for k in q.only)})")
    return "WHERE " + " AND ".join(out)


def _cost_rule(period: Period) -> tuple[float, float]:
    """The fixed upkeep and our fee for the days the receipts cover, in rupees for one pump."""
    years = ((period.last - period.first).days + 1) / 365
    return C.get("om_fixed_rs_per_year") * years, C.get("platform_fee_rs_per_month") * 12 * years


def sql_for(q: Asked) -> str:
    where = _where(q)
    if q.kind == "keep":  # the owner's money after costs, by the rule the published figures use
        upkeep, fee = _cost_rule(q.period)
        return (f"SELECT pump_id, {_r('taken')} AS taken_in_rs, {_r('upkeep')} AS upkeep_rs, {_r('helper')} AS helper_rs, {_r('fee')} AS fee_rs, "
                f"{_r('taken - upkeep - helper - fee')} AS kept_rs FROM (SELECT pump_id, sum(amount_rs) AS taken, "
                f"{upkeep:.2f} + {C.get('om_rs_per_hour')} * sum(CASE WHEN kind = 'water' THEN {_MINUTES} ELSE 0 END) / 60.0 AS upkeep, "
                f"{C.get('machine_cost_share')} * sum(CASE WHEN kind = 'water' THEN 0 ELSE amount_rs END) AS helper, {fee:.2f} AS fee "
                f"FROM ledger {where} GROUP BY pump_id) AS p ORDER BY pump_id")
    if q.by:
        name, total = MEASURE[q.kind]
        return f"SELECT {KEY[q.by]} AS {q.by}, {_r(total, 1)} AS {name} FROM ledger {where} GROUP BY {KEY[q.by]} ORDER BY {KEY[q.by]}"
    if q.kind == "diesel":
        return f"SELECT {_r('sum(diesel_l_avoided)', 1)} AS diesel_l_avoided, {_r('sum(co2_kg_avoided)', 1)} AS co2_kg FROM ledger {where}"
    if q.kind == "co2":
        return f"SELECT {_r('sum(co2_kg_avoided)', 1)} AS co2_kg_avoided FROM ledger {where}"
    if q.kind == "tenants":
        return (f"SELECT tenant, count(DISTINCT farmer_ref) AS farmers, {_r('sum(amount_rs)')} AS paid_rs, {_r('sum(m3)', 1)} AS m3 "
                f"FROM ledger {where} GROUP BY tenant ORDER BY tenant DESC")
    if q.kind == "machines":
        return f"SELECT kind, {_r('sum(kwh)', 1)} AS kwh, {_r('sum(amount_rs)')} AS revenue_rs FROM ledger {where} AND kind != 'water' GROUP BY kind ORDER BY kind"
    if q.kind == "revenue":
        return f"SELECT kind, {_r('sum(amount_rs)')} AS revenue_rs FROM ledger {where} GROUP BY kind ORDER BY {_r('sum(amount_rs)')} DESC"
    if q.kind == "farmers":
        return f"SELECT count(DISTINCT farmer_ref) AS farmers_served FROM ledger {where}"
    if q.kind == "receipts":
        return f"SELECT count(*) AS receipts FROM ledger {where}"
    return f"SELECT {_r('sum(m3)', 1)} AS m3, {_r('sum(m3) * 1000')} AS litres, count(*) AS receipts FROM ledger {where}"


# ---------------------------------------------------------------- the answer

NAMES = {"water": "water", "mill": "flour mill", "chaff": "chaff cutter", "battery": "battery packs"}
HI_NAMES = {"water": "पानी", "mill": "आटा चक्की", "chaff": "कुट्टी मशीन", "battery": "बैटरी"}
SOURCE = {(True, False): "from verified receipts", (True, True): "जाँची हुई रसीदों से",
          (False, False): "from the receipts", (False, True): "रसीदों से"}
BROKEN = (" Careful: the ledger check fails, so some of these receipts were changed after they were written.",
          " सावधान: रसीदों की जाँच में गड़बड़ है, कुछ रसीदें लिखने के बाद बदली गई हैं।")
OWN_FIELD = ("The owners' own fields had solar water before, so they are not counted.",
             "मालिकों के अपने खेतों में पहले से सोलर पानी था, इसलिए वे इसमें नहीं गिने गए।")


def _and(said: list[str], hindi: bool = False) -> str:
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} {'और' if hindi else 'and'} {said[-1]}"


def _no(why: tuple[str, str], hindi: bool) -> dict:
    return {"answer": f"{why[hindi]} {CAN[hindi]}", "sql": None}


def _scope(t: str, table: str, day: str, allowed: frozenset[str], latest: bool = False) -> tuple[Period, str, str] | tuple[str, str] | None:
    """The period of a question about one of our lists, its pumps as SQL and as words. None when the list is empty, and the
    reason when something is left over that we do not understand. `latest`: without a period the newest day is meant."""
    days = _all(f"SELECT min({day}), max({day}) FROM {table}")
    if not days or not days[0][0]:
        return None
    a, b = (date.fromisoformat(x) for x in days[0])
    try:
        period, t = _period(t, (a, b))
    except NotAsked as e:
        return e.args[0], e.args[1]
    if latest and period.how == "all":
        period = Period(b, b, b, b)
    pumps = tuple(dict.fromkeys(f"P{x or y}" for x, y in PUMP.findall(t)))
    words = set(PUMP.sub(" . ", t).replace(".", " ").split())
    if words - NEUTRAL - SUBJECTS["farmers"] - allowed or any([x] not in _all("SELECT id FROM pumps") for x in pumps):
        return NO_SUM
    return period, f" AND pump_id IN ({', '.join(repr(x) for x in pumps)})" if pumps else "", f" ({', '.join(pumps)})" if pumps else ""


def _reply(said: str, res: dict, period: Period | None = None) -> dict:
    if "error" in res:
        return {"answer": f"Query rejected: {res['error']}", "sql": res.get("sql")}
    return {"answer": said, "sql": res["sql"], "columns": res["columns"], "rows": res["rows"], "chart": False,
            **({"period": [period.a.isoformat(), period.b.isoformat()]} if period else {})}


def _told_no(question: str, hindi: bool) -> dict | None:
    """How many fields were turned away and what became of them, or which ones. The receipts cannot know this: they only hold
    water that was sold. None when the question is about something else."""
    t = plain(question)
    if not TOLD_NO.search(t):
        return None
    if PERSON.search(WHO.sub(" ", t)):
        return _no(NO_PERSON, hindi)
    who = WHO.search(t) is not None
    scope = _scope(WHO.sub(" . ", TOLD_NO.sub(" . ", t)), "refusals", "day", SUBJECTS["water"] | ON_LISTS, latest=who)
    if scope is None:
        return {"answer": "अभी तक किसी को मना नहीं किया गया।" if hindi else "Nobody has been told no so far.", "sql": None}
    if len(scope) == 2:
        return _no(scope, hindi)
    period, at, where = scope
    when = period.said(hindi)
    if who:
        res = run_readonly_sql(f"SELECT farmer_id, pump_id, need_by, outcome, kattha FROM refusals WHERE day BETWEEN '{period.a}' AND '{period.b}'{at} ORDER BY need_by, kattha")
        said = [f"{f} ({k} कट्ठा, {_day(date.fromisoformat(d), True, False)} तक पानी चाहिए)" if hindi else f"{f} ({k} kattha, needs water by {_day(date.fromisoformat(d), year=False)})" for f, _, d, _, k in res.get("rows", [])]
        if not said:
            return _reply(f"{when}{where} किसी को मना नहीं किया गया।" if hindi else f"Nobody was told no {when}{where}.", res, period)
        return _reply(f"{when}{where} मना किया गया: {_and(said, True)}। नाम और फ़ोन का क्रम ऑपरेटर के ऐप में है।" if hindi else
                      f"Told no {when}{where}: {_and(said)}. The names, and whom to call next, are in the operator's app.", res, period)
    res = run_readonly_sql("SELECT count(*) AS told_no, sum(kattha) AS kattha, sum(CASE WHEN outcome = 'solar water' THEN 1 ELSE 0 END) AS solar_water_later, "
                           "sum(CASE WHEN outcome = 'other pump' THEN 1 ELSE 0 END) AS other_pump FROM refusals "
                           f"WHERE day BETWEEN '{period.a}' AND '{period.b}'{at}")
    n, kattha, solar, other = (int(x or 0) for x in (res.get("rows") or [[0] * 4])[0])
    if hindi:
        said_ = f"{when}{where}: {n} खेतों को पानी के लिए साफ़ मना किया गया, कुल {kattha} कट्ठा। {solar} को बाद में सोलर पानी मिला, {other} ने दूसरा पंप बुलाया। यह गिनती मना करने की सूची से है, रसीदों से नहीं।"
    else:
        said_ = (f"{n} field{'s were' if n != 1 else ' was'} told no {when}{where}, {kattha} kattha in all. {solar} got solar water later and {other} "
                 "asked for another pump. This is counted from the list of refusals, not from receipts.")
    return _reply(said_, res, period)


def _booked_by_women(question: str, hindi: bool) -> dict | None:
    """How many bookings women made themselves, as far as somebody noted who booked."""
    t = plain(question)
    if not WOMEN.search(t) or not BOOKED.search(t):
        return None
    scope = _scope(BOOKED.sub(" . ", WOMEN.sub(" . ", t)), "bookings", "day", ON_LISTS)
    if scope is not None and len(scope) == 2:
        return _no(scope, hindi)
    period, at, where = scope or (None, "", "")
    between = f" AND day BETWEEN '{period.a}' AND '{period.b}'" if period else ""
    res = run_readonly_sql(f"SELECT sum(CASE WHEN booked_by IN ({', '.join(repr(x) for x in db.WOMEN)}) THEN 1 ELSE 0 END) AS by_women, count(booked_by) AS noted, "
                           f"count(*) AS bookings FROM bookings WHERE status <> 'cancelled'{between}{at}")
    women, noted, n = (int(x or 0) for x in (res.get("rows") or [[0] * 3])[0])
    if not noted:
        said = (f"यह मैं अभी नहीं बता सकता: {n} बुकिंग में से किसी में नहीं लिखा है कि किसने बुक किया।" if hindi else
                f"I cannot say yet: for none of the {n} bookings{where} is it noted who booked.")
    else:
        said = (f"{noted} बुकिंग में लिखा है कि किसने बुक किया; उनमें से {women} औरतों ने ख़ुद की। कुल बुकिंग {n} हैं।" if hindi else
                f"Women made {women} of the {noted} booking{'s' if noted != 1 else ''}{where} for which it is noted who booked. There are {n} bookings in all; for {n - noted} nobody noted it.")
    return _reply(said, res, period)


def _after_harvest(question: str, hindi: bool) -> dict | None:
    """Who still owes the part that was left until after the harvest."""
    t = plain(question)
    if not HARVEST.search(t) or not OWES.search(t):
        return None
    if PERSON.search(WHO.sub(" ", t)):
        return _no(NO_PERSON, hindi)
    scope = _scope(WHO.sub(" . ", OWES.sub(" . ", HARVEST.sub(" . ", t))), "credits", "created_on", ON_LISTS)
    if scope is not None and (len(scope) == 2 or scope[0].how != "all"):
        return _no(scope if len(scope) == 2 else NO_SUM, hindi)
    at, where = scope[1:] if scope else ("", "")
    res = run_readonly_sql(f"SELECT farmer_id, due, sum(amount_rs + fee_rs) AS rs FROM credits WHERE paid_on IS NULL{at} GROUP BY farmer_id, due ORDER BY due, farmer_id")
    rows = res.get("rows", [])
    if not rows:
        return _reply(f"फसल के बाद वाला पैसा{where} किसी का बाकी नहीं है।" if hindi else f"Nobody owes money after the harvest{where}: every share that was agreed is paid.", res)
    said = [f"{f} {round(rs)} रुपये, {_day(date.fromisoformat(d), True)} तक" if hindi else f"{f} Rs {round(rs):,}, due {_day(date.fromisoformat(d))}" for f, d, rs in rows]
    total = round(sum(r[2] for r in rows))
    return _reply(f"फसल के बाद का कुल {total} रुपये बाकी है{where}: {'; '.join(said)}।" if hindi else f"Rs {total:,} are still owed after the harvest{where}: {'; '.join(said)}.", res)


def answer(question: str) -> dict:
    from . import runtime

    hindi = bool(re.search(r"[\u0900-\u097f]", question))
    for ours in (_told_no, _booked_by_women, _after_harvest):  # our own lists; everything else comes from the receipts
        if (said := ours(question, hindi)) is not None:
            return said
    first = run_readonly_sql("SELECT min(substr(start, 1, 10)), max(substr(start, 1, 10)) FROM ledger")
    if "error" in first:
        return {"answer": f"Query rejected: {first['error']}", "sql": first.get("sql")}
    if not first["rows"][0][0]:
        return {"answer": "अभी कोई रसीद नहीं है।" if hindi else "There are no receipts yet.", "sql": None}
    ledger = (date.fromisoformat(first["rows"][0][0]), date.fromisoformat(first["rows"][0][1]))
    try:
        q = understand(question, ledger, tuple(r[0] for r in _all("SELECT id FROM pumps ORDER BY id")))
    except NotAsked as e:
        why: tuple[str, str] = (e.args[0], e.args[1])
        if why == NO_PERSON or not runtime.anthropic_available():
            return _no(why, hindi)
        return _by_llm(question) or _no(why, hindi)
    sql = sql_for(q)
    res = run_readonly_sql(sql)
    if "error" in res:
        return {"answer": f"Query rejected: {res['error']}", "sql": sql}
    return {"answer": _phrase(q, res, hindi, _whole()), "sql": res["sql"], "columns": res["columns"], "rows": res["rows"],
            "chart": len(res["rows"]) > 1, "period": [q.period.a.isoformat(), q.period.b.isoformat()], "pumps": list(q.pumps)}


def _whole() -> bool:
    from .. import ledger_service

    with db.session() as s:
        return ledger_service.verify(s)["ok"]


def _phrase(q: Asked, res: dict, hindi: bool, whole: bool) -> str:
    said = _nothing(q, hindi) if not res["rows"] or all(x is None or x == 0 for x in res["rows"][0]) else (
        _hindi if hindi else _english)(q, [dict(zip(res["columns"], x, strict=True)) for x in res["rows"]], SOURCE[whole, hindi])
    return said + ("" if whole else BROKEN[hindi])


def _nothing(q: Asked, hindi: bool) -> str:
    when, at = q.period.said(hindi), _at(q, hindi)
    if q.only and q.only != MACHINES:  # the pump may have sold other things
        return (f"{when}{at} {_and([HI_NAMES[k] for k in q.only], True)} की कोई रसीद नहीं है।" if hindi else
                f"There are no receipts from the {_and([NAMES[k] for k in q.only])}{at} {when}.")
    if hindi:
        what = {"machines": "कोई मशीन नहीं चली", "revenue": "कुछ नहीं बिका"}.get(q.kind, "सोलर पानी नहीं दिया गया")
        return f"{when}{at} {what}, इसलिए जोड़ने को कोई रसीद नहीं है।"
    what = {"machines": "No machine ran", "revenue": "Nothing was sold", "keep": "Nothing was sold"}.get(q.kind, "No solar water was given")
    return f"{what}{at} {when}, so there are no receipts to add up."


def _at(q: Asked, hindi: bool) -> str:
    if not q.pumps:
        return ""
    return f" पंप {_and(list(q.pumps), True)} पर" if hindi else f" at pump{'s' if len(q.pumps) > 1 else ''} {_and(list(q.pumps))}"


def _best(q: Asked, rows: list[dict]) -> tuple[int, dict]:
    """How many days, months or pumps there are, and the one with the most. The rows of a long list stop at MAX_ROWS."""
    name, total = MEASURE[q.kind]
    if len(rows) < MAX_ROWS or q.by is None:
        return len(rows), max(rows, key=lambda x: x[name])
    key, where = KEY[q.by or "day"], _where(q)
    n = _all(f"SELECT count(DISTINCT {key}) FROM ledger {where}")[0][0]
    top = _all(f"SELECT {key}, {_r(total, 1)} FROM ledger {where} GROUP BY {key} ORDER BY {total} DESC LIMIT 1")[0]
    return n, {q.by: top[0], name: top[1]}


def _rule(hindi: bool) -> str:
    fixed, hour, share, fee = (C.get(k) for k in ("om_fixed_rs_per_year", "om_rs_per_hour", "machine_cost_share", "platform_fee_rs_per_month"))
    if hindi:
        return (f"खर्च: देखभाल साल के Rs {fixed:,.0f} और पंप के हर घंटे के Rs {hour:,.0f}, मशीनों की कमाई का {share:.0%} सहायक को, "
                f"और हमारी फ़ीस महीने के Rs {fee:,.0f}। सामान की क़ीमत और मालिक के अपने खेत का पानी इसमें नहीं है।")
    return (f"Costs: upkeep of Rs {fixed:,.0f} a year and Rs {hour:,.0f} for each hour of pumping, {share:.0%} of the machines' income for the helper, "
            f"and our fee of Rs {fee:,.0f} a month. The price of the kit and the water on the owner's own fields are not counted.")


def _silent(q: Asked, rows: list[dict], hindi: bool) -> str:
    """The kinds the question names that have no receipt: left out in silence, the sum would look like theirs too."""
    none = [k for k in q.only if k not in {x["kind"] for x in rows} and not {"machines", *MACHINES} <= {q.kind, *q.only}]
    if not none:
        return ""
    return f" {_and([HI_NAMES[k] for k in none], True)} की कोई रसीद नहीं है।" if hindi else f" There are no receipts from the {_and([NAMES[k] for k in none])}."


def _english(q: Asked, rows: list[dict], source: str) -> str:
    when, at, row = q.period.said(), _at(q, False), rows[0]
    if q.kind == "keep":
        if len(rows) == 1:
            left = f"keeps Rs {row['kept_rs']:,.0f}" if row["kept_rs"] >= 0 else f"is Rs {-row['kept_rs']:,.0f} short"
            told = (f"The owner of pump {row['pump_id']} {left} after costs {when}: Rs {row['taken_in_rs']:,.0f} taken in, less Rs {row['upkeep_rs']:,.0f} "
                    f"upkeep, Rs {row['helper_rs']:,.0f} for the helper and Rs {row['fee_rs']:,.0f} for our fee")
        else:
            told = f"After costs, {when}, " + _and([
                f"the owner of {x['pump_id']} {'keeps' if x['kept_rs'] >= 0 else 'is short by'} Rs {abs(x['kept_rs']):,.0f} "
                f"of Rs {x['taken_in_rs']:,.0f} taken in" for x in rows])
        return f"{told}, {source}. {_rule(False)}"
    if q.by:
        n, best = _best(q, rows)
        name = MEASURE[q.kind][0]
        said = {"water": "{:,.0f} m3", "diesel": "{:,.0f} litres", "co2": "{:,.0f} kg", "revenue": "Rs {:,.0f}"}[q.kind].format
        what = {"water": "Solar water", "diesel": "Diesel not burned", "co2": "CO2 kept out of the air", "revenue": "Income before costs"}[q.kind]
        if q.by == "pump":
            return f"{what} {when}: {_and([f'{said(x[name])} at {x['pump']}' for x in rows])}, {source}."
        top = date.fromisoformat(best[q.by] if q.by == "day" else f"{best[q.by]}-01")
        most = f"on {_day(top)}" if q.by == "day" else f"in {EN_MONTHS[top.month - 1]} {top.year}"
        return f"{what} on {n} {q.by}{'' if n == 1 else 's'}{at} {when}, most {most} ({said(best[name])}), {source}."
    if q.kind == "diesel":
        return f"{row['diesel_l_avoided']:,.0f} litres of diesel not burned ({row['co2_kg']:,.0f} kg CO2){at} {when}, {source}. {OWN_FIELD[0]}"
    if q.kind == "co2":
        return f"{row['co2_kg_avoided']:,.0f} kg of CO2 kept out of the air{at} {when}, {source}. {OWN_FIELD[0]}"
    if q.kind == "farmers":
        return f"{row['farmers_served']} farmer{'' if row['farmers_served'] == 1 else 's'} received solar water{at} {when}, {source}."
    if q.kind == "receipts":
        return f"{row['receipts']:,} receipts{at} {when}, water and machines together, {source}."
    if q.kind == "tenants":
        told = [f"{x['farmers']} {'tenants' if x['tenant'] else 'landholders'} got {x['m3']:,.0f} m3 and paid Rs {x['paid_rs']:,.0f}" for x in rows]
        return f"{'; '.join(told)}{at} {when}, {source}."
    if q.kind == "machines":
        told = [f"the {NAMES.get(x['kind'], x['kind'])} used {x['kwh']:,.0f} kWh and earned Rs {x['revenue_rs']:,.0f}" for x in rows]
        return f"In spare sun{at} {when}, {_and(told)}, {source}.{_silent(q, rows, False)}"
    if q.kind == "revenue":
        told = [f"Rs {x['revenue_rs']:,.0f} from {NAMES.get(x['kind'], x['kind'])}" for x in rows]
        return (f"Rs {sum(x['revenue_rs'] for x in rows):,.0f} earned{at} {when}, before costs: {_and(told)}, {source}."
                + _silent(q, rows, False))
    return f"{row['m3']:,.0f} m3 of solar water on {row['receipts']:,} receipt{'' if row['receipts'] == 1 else 's'}{at} {when}, {source}."


def _hindi(q: Asked, rows: list[dict], source: str) -> str:
    when, row = f"{q.period.said(True)}{_at(q, True)}", rows[0]
    if q.kind == "keep":
        told = [f"{x['pump_id']} के मालिक के पास Rs {x['taken_in_rs']:,.0f} की कमाई में से खर्च के बाद "
                + (f"Rs {x['kept_rs']:,.0f} बचे" if x["kept_rs"] >= 0 else f"Rs {-x['kept_rs']:,.0f} कम पड़े") for x in rows]
        return f"{q.period.said(True)} {_and(told, True)}, {source}। {_rule(True)}"
    if q.by:
        n, best = _best(q, rows)
        name = MEASURE[q.kind][0]
        said = {"water": "{:,.0f} घन मीटर", "diesel": "{:,.0f} लीटर", "co2": "{:,.0f} किलो", "revenue": "Rs {:,.0f}"}[q.kind].format
        what = {"water": "सोलर पानी", "diesel": "बचा डीज़ल", "co2": "बची CO2", "revenue": "खर्च से पहले की कमाई"}[q.kind]
        if q.by == "pump":
            return f"{q.period.said(True)} {what}: {_and([f'{x['pump']} पर {said(x[name])}' for x in rows], True)}, {source}।"
        top = date.fromisoformat(best[q.by] if q.by == "day" else f"{best[q.by]}-01")
        most = f"{_day(top, True)} को" if q.by == "day" else f"{HI_MONTHS[top.month - 1]} {top.year} में"
        return f"{when} {n} {'दिनों' if q.by == 'day' else 'महीनों'} में {what}, सबसे ज़्यादा {most} ({said(best[name])}), {source}।"
    if q.kind == "diesel":
        return f"{when} {row['diesel_l_avoided']:,.0f} लीटर डीज़ल बचा ({row['co2_kg']:,.0f} किलो CO2), {source}। {OWN_FIELD[1]}"
    if q.kind == "co2":
        return f"{when} {row['co2_kg_avoided']:,.0f} किलो CO2 हवा में जाने से बची, {source}। {OWN_FIELD[1]}"
    if q.kind == "farmers":
        return f"{when} {row['farmers_served']} किसानों को सोलर पानी मिला, {source}।"
    if q.kind == "receipts":
        return f"{when} पानी और मशीनों की कुल {row['receipts']:,} रसीदें, {source}।"
    if q.kind == "tenants":
        told = [f"{x['farmers']} {'बटाईदारों' if x['tenant'] else 'ज़मीन वालों'} को {x['m3']:,.0f} घन मीटर पानी मिला और उन्होंने Rs {x['paid_rs']:,.0f} दिए" for x in rows]
        return f"{when} {'; '.join(told)}, {source}।"
    if q.kind == "machines":
        told = [f"{HI_NAMES.get(x['kind'], x['kind'])} ने {x['kwh']:,.0f} यूनिट बिजली से Rs {x['revenue_rs']:,.0f} कमाए" for x in rows]
        return f"{when} बची धूप में {_and(told, True)}, {source}।{_silent(q, rows, True)}"
    if q.kind == "revenue":
        told = [f"{HI_NAMES.get(x['kind'], x['kind'])} से Rs {x['revenue_rs']:,.0f}" for x in rows]
        return f"{when} खर्च से पहले कुल Rs {sum(x['revenue_rs'] for x in rows):,.0f} की कमाई: {_and(told, True)}, {source}।{_silent(q, rows, True)}"
    return f"{when} {row['m3']:,.0f} घन मीटर सोलर पानी, {row['receipts']:,} रसीदें, {source}।"


# ---------------------------------------------------------------- the hosted LLM

def _by_llm(question: str) -> dict | None:
    sql = llm_sql(question)
    if not sql:
        return None
    res = run_readonly_sql(sql)
    if "error" in res:
        return {"answer": f"Query rejected: {res['error']}", "sql": sql}
    n = len(res["rows"])
    told = f"{n} row{'' if n == 1 else 's'}." if n else "No receipts match."
    return {"answer": f"{told} A language model wrote this query: read below which days and pumps it covers before you use the numbers."
                      + ("" if _whole() else BROKEN[0]),
            "sql": res["sql"], "columns": res["columns"], "rows": res["rows"], "chart": False}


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
