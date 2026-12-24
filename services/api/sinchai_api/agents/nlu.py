"""Offline language understanding for Saathi: intents and slots in Hindi, Maithili, Bhojpuri and
English, Devanagari or romanised. Deterministic, so it runs with no network and is fully testable.

Maithili and Bhojpuri word lists were drafted for the prototype and must be reviewed by native
speakers before field use (docs/decisions/0005-languages.md).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field

INTENTS: dict[str, list[str]] = {
    "yes": ["हाँ", "हां", "हाँ जी", "जी हाँ", "जी", "हँ", "हं", "ठीक", "ठीक है", "ठीक अछि", "बेस", "करू", "कर दीं", "कर दो",
            "haan", "han", "ha", "haa", "ji", "theek", "thik", "yes", "ok", "okay", "sure", "confirm", "1"],
    "no": ["नहीं", "नही", "ना", "नै", "नइ", "मत", "nahi", "nahin", "na", "nai", "no", "not", "dont", "don't", "2"],
    "cancel": ["रद्द", "कैंसल", "कैन्सल", "नहीं चाहिए", "नै चाही", "ना चाहीं", "बुकिंग हटा", "cancel", "radd"],
    "price": ["कितना", "कितने", "कतेक", "केतना", "दाम", "रेट", "भाव", "पैसा लगेगा", "खर्च", "price", "rate",
              "cost", "kitna", "katek", "ketna", "daam", "how much"],
    "when": ["कब", "कहिया", "कखन", "कब मिलेगा", "समय", "टाइम", "kab", "kahiya", "kakhan", "when", "time", "slot"],
    "book": ["पानी चाहिए", "पानी चाही", "पानी चाहीं", "पानी दे", "पानी दिअ", "पानी द", "पानि", "पटवन", "सिंचाई",
             "पटाना", "पानी लेना", "पानी लगाना", "बुक", "बुकिंग", "book", "booking", "irrigat", "pani chahiye",
             "pani chahi", "patwan", "sinchai", "sinchaai", "paani", "pani", "water"],
    "balance": ["बाकी", "बकाया", "हिसाब", "बैलेंस", "कितना देना", "balance", "due", "owe", "baki", "baaki",
                "bakaya", "hisab", "hisaab"],
    "pay": ["पेमेंट", "भुगतान", "यूपीआई", "upi", "pay", "payment", "bhugtan"],
    "schemes": ["योजना", "सब्सिडी", "अनुदान", "कुसुम", "scheme", "subsidy", "yojana", "anudan", "kusum"],
    "issue": ["खराब", "नहीं आ रहा", "नै आबि रहल", "बंद है", "बंद", "शिकायत", "दिक्कत", "समस्या", "लीक", "problem",
              "complaint", "kharab", "band", "leak", "not working", "dikkat", "samasya", "shikayat"],
    "why": ["क्यों", "किएक", "काहे", "बदल", "why", "kyon", "kyu", "kahe", "changed", "badal"],
    "status": ["मेरी बुकिंग", "हमार बुकिंग", "हमर बुकिंग", "स्टेटस", "status", "my booking", "meri booking"],
    "diesel": ["डीजल", "diesel", "दूसरा पंप", "other pump"],
    "greet": ["नमस्ते", "नमस्कार", "प्रणाम", "राम राम", "hello", "hi", "namaste", "pranam"],
    "help": ["मदद", "सहायता", "help", "madad"],
    "harvest": ["फसल के बाद", "फ़सल के बाद", "फसल बाद", "कटनी के बाद", "कटनी बाद", "बाद में देंगे", "बाद में दूँगा",
                "बाद मे देब", "बाद में देब", "बाद में दीहल", "उधार", "after harvest", "pay later", "later pay",
                "fasal ke baad", "baad mein denge", "udhar", "udhaar"],
    "quality": ["खारा", "नमकीन", "नोनगर", "salty", "saline", "khara", "namkeen"],
    "advice": ["कीड़ा", "कीड़े", "कीड़ों", "कीट", "रोग", "बीमारी", "खाद", "यूरिया", "डीएपी", "बीज", "किस्म", "दवा",
               "दवाई", "रतुआ", "मंडी", "पिल्लू", "pest", "insect", "disease", "fertiliser", "fertilizer", "urea",
               "seed", "variety", "mandi", "keeda", "khad", "beej", "dawai"],
}
# Higher wins when several intents match.
PRIORITY = ["cancel", "harvest", "quality", "advice", "issue", "why", "schemes", "balance", "pay", "status", "diesel", "price", "when", "book",
            "no", "yes", "help", "greet"]

LANG_MARKERS = {
    "mai": ["अछि", "छी", "छै", "चाही", "कहिया", "किएक", "कतेक", "नै", "हँ", "दिअ", "हमर", "अहाँ", "कखन", "सकैत",
            "हमरा", "achhi", "chhi", "katek", "kiek", "ahan", "hamar", "hamra", "chahi"],
    "bho": ["बा", "बानी", "चाहीं", "केतना", "काहे", "हमार", "रउआ", "रउरा", "बाटे", "कइसे", "हमरा", "ketna", "kahe", "rauwa",
            "bani", "hamar", "hamra", "chahi"],
    "hi": ["है", "हैं", "चाहिए", "कितना", "क्यों", "मेरा", "मेरी", "आप", "कब", "chahiye", "kitna", "kyon", "mera",
           "aap"],
}

OTHER_DAY = ["कल", "काल्हि", "काल्ह", "काल", "परसों", "परसू", "अगले दिन", "अगिला दिन", "kal", "kalhi", "kaalhi", "kaal",
             "parso", "parson", "tomorrow", "next day", "day after"]

INJECTION = re.compile(r"(ignore (all|previous|the above)|system prompt|you are now|disregard|act as|"
                       r"developer mode|<\s*/?\s*(system|tool)|\bBEGIN\b.*\bINSTRUCTIONS\b)", re.I)


@dataclass
class Parsed:
    intent: str
    language: str
    m3: float | None = None
    kattha: float | None = None
    hours: float | None = None
    booking_id: str | None = None
    all_intents: list[str] = field(default_factory=list)
    injection_flag: bool = False
    text: str = ""
    other_day: bool = False  # asks for a day other than today


def clean(text: str, limit: int = 500) -> str:
    t = unicodedata.normalize("NFC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch)[0] != "C" or ch in "\n ")
    return t.strip()[:limit]


DEVA = "\u0900-\u097F"
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _has(text_l: str, kw: str) -> bool:
    """Keyword match with word boundaries. Short keywords need both boundaries (so "ना" does not match
    inside "देना"); longer ones only a left boundary, so inflected forms ("पटवनक", "booking") match."""
    kw_l = kw.lower()
    if kw_l.isascii():
        right = "(?![a-z])" if len(kw_l) <= 3 else ""
        return re.search(rf"(?<![a-z0-9]){re.escape(kw_l)}{right}", text_l) is not None
    right = f"(?![{DEVA}])" if len(kw_l) <= 3 else ""
    return re.search(rf"(?<![{DEVA}]){re.escape(kw_l)}{right}", text_l) is not None


def has_any(text: str, words: Iterable[str]) -> bool:
    t = clean(text).lower().translate(DEVANAGARI_DIGITS)
    return any(_has(t, w) for w in words)


def detect_language(text: str, default: str = "hi") -> str:
    """The language whose words are heard most. Maithili and Bhojpuri share many: when they are level, the farmer's own
    language decides."""
    tl = text.lower()
    found = {m for marks in LANG_MARKERS.values() for m in marks if _has(tl, m)}
    found = {m for m in found if not any(o != m and o.startswith(m) for o in found)}  # "चाहीं" is not also "चाही"
    scores = {lang: len(found.intersection(marks)) for lang, marks in LANG_MARKERS.items()}
    best = [lang for lang, n in scores.items() if n == max(scores.values()) > 0]
    if best and ("hi" not in best or len(best) == 1):
        return default if default in best else best[0]
    if all(ord(c) < 128 for c in text) and re.search(r"[a-z]", tl):
        hinglish = ("hai", "chahiye", "kitna", "kab", "paani", "pani", "haan", "nahi", "mera", "meri", "mere", "kal", "fasal", "baad",
                    "kyon", "paisa", "ghante", "zameen", "khet", "bijli", "sasta", "mahanga", "mehnga", "nalkoop", "nalkup", "padosi", "zyada", "jyada", "pahle", "pehle",
                    "shaam", "raat", "sarson", "tambaku", "ganna", "haldi", "masoor")
        return "hi" if any(_has(tl, w) for w in hinglish) else "en"
    return default


MOST_M3 = 100_000.0  # nobody means more than this; the crop's need is the real cap


def parse(text: str, default_lang: str = "hi") -> Parsed:
    t = clean(text)
    tl = t.lower().translate(DEVANAGARI_DIGITS)
    found = [i for i in PRIORITY if any(_has(tl, kw) for kw in INTENTS[i])]
    intent = found[0] if found else ("yes" if tl in ("1",) else "unknown")
    # A bare yes/no outranks weaker cues ("हाँ बुक करो" is a yes to a pending offer).
    if "yes" in found and any(_has(tl, k) for k in ("हाँ", "हां", "haan", "yes", "हँ", "ji", "जी")) and \
            not {"cancel", "issue", "why", "price", "balance"} & set(found):
        intent = "yes"
    if "no" in found and intent in ("book", "when", "yes") and any(_has(tl, k) for k in ("नहीं", "nahi", "no", "not", "dont", "don't", "नै", "ना")):
        intent = "no"
    m3 = None
    hours = None
    mm = re.search(r"(\d+(?:\.\d+)?)\s*(m3|m³|घन\s*मीटर|cubic|क्यूबिक|kyubik)", tl)
    if mm:
        m3 = min(float(mm.group(1)), MOST_M3)
    mk = re.search(r"(\d+(?:\.\d+)?)\s*(कट्ठा|कठ्ठा|कट्ठे|कठा|कट्ठ|kat+h+a)", tl)
    mh = re.search(r"(\d+(?:\.\d+)?)\s*(घंटा|घंटे|घंटा|ghanta|ghante|hour|hours|hr)", tl)
    if mh:
        hours = float(mh.group(1))
    mb = re.search(r"\b(b\d{7})\b", tl)
    return Parsed(intent=intent, language=detect_language(t, default_lang), m3=m3, hours=hours,
                  kattha=min(max(float(mk.group(1)), 0.1), 2000.0) if mk else None,
                  booking_id=mb.group(1).upper() if mb else None, all_intents=found,
                  injection_flag=bool(INJECTION.search(t)), text=t, other_day=any(_has(tl, w) for w in OTHER_DAY))
