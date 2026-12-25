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

from sinchai_schemas import constants as C

from .number_words import NumberWords

INTENTS: dict[str, list[str]] = {
    "yes": ["हाँ", "हां", "हाँ जी", "जी हाँ", "जी", "हँ", "हं", "ठीक", "ठीक है", "ठीक अछि", "बेस", "करू", "कर दीं", "कर दो",
            "haan", "han", "ha", "haa", "ji", "theek", "thik", "yes", "ok", "okay", "sure", "confirm"],
    "no": ["नहीं", "नही", "नहि", "ना", "नै", "नइ", "मत", "nahi", "nahin", "na", "nai", "no", "not", "dont", "don't"],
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
    "mai": ["अछि", "छी", "छै", "चाही", "कहिया", "किएक", "कतेक", "नै", "दिअ", "हमर", "अहाँ", "कखन", "सकैत",
            "हमरा", "achhi", "chhi", "katek", "kiek", "ahan", "hamar", "hamra", "chahi"],
    "bho": ["बा", "बानी", "चाहीं", "केतना", "काहे", "हमार", "रउआ", "रउरा", "राउर", "बाटे", "कइसे", "हमरा", "ketna", "kahe", "rauwa",
            "bani", "hamar", "hamra", "chahi"],
    "hi": ["है", "हैं", "चाहिए", "कितना", "क्यों", "मेरा", "मेरी", "मेरे", "मुझे", "सकते", "सकता", "सकती", "हूँ", "आप", "chahiye", "kitna", "kyon", "mera", "mujhe", "sakte", "sakta",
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
    share: float | None = None  # "half the field"
    which_amount: bool = False  # an amount was meant, but not one we can use: none at all, two at once, less than a kattha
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


DEVA = "\u0900-\u0963\u0966-\u097F"  # letters and digits; "।" ends a sentence and belongs to no word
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
                    "shaam", "raat", "baki", "baaki", "batao", "bataiye", "hisab", "hisaab", "aadha", "adha", "sarson", "tambaku", "ganna", "haldi", "masoor")
        return "hi" if any(_has(tl, w) for w in hinglish) else "en" if default == "en" or any(_has(tl, w) for w in ENGLISH) else default
    return default


# Without one of these, Latin letters are Maithili or Bhojpuri typed on a phone, and the farmer's own language is kept.
ENGLISH = ("the", "is", "are", "was", "my", "you", "your", "what", "how", "when", "why", "where", "who", "will", "can", "water", "field", "please", "have", "has", "yes", "no", "not", "and", "for", "of", "it", "money", "pay",
           "price", "book", "cancel", "today", "tomorrow", "want", "need", "with", "from", "this", "that", "help", "thank", "thanks", "wheat", "maize", "again", "cost", "much", "got", "did", "i'm", "i am", "wrong")
MOST_M3 = 100_000.0  # nobody means more than this; the crop's need is the real cap
MOST_KATTHA = 2000.0


# ---- How much of the field: "5 kattha", "paanch kattha", "sadhe teen kattha", "do bigha", "half the field" ----
_FOLD = str.maketrans({"ँ": "ं", "़": None, "\u200d": None, "\u200c": None, "'": None, "’": None})


def _fold(text: str) -> str:
    return unicodedata.normalize("NFD", text).translate(_FOLD).lower().translate(DEVANAGARI_DIGITS)


_NUMBERS = NumberWords(_fold)
_PARTS = {_fold(w): v for w, v in {"डेढ़": 1.5, "dedh": 1.5, "derh": 1.5, "ढाई": 2.5, "अढ़ाई": 2.5, "अढ़ाइ": 2.5, "dhai": 2.5, "adhai": 2.5}.items()}
_PLUS = {_fold(w): v for w, v in {"साढ़े": 0.5, "sadhe": 0.5, "saadhe": 0.5, "सवा": 0.25, "sava": 0.25, "sawa": 0.25, "पौने": -0.25, "paune": -0.25}.items()}
_HALF = {_fold(w) for w in ("आधा", "आधे", "आधो", "अधा", "adha", "aadha", "aadhe", "adhe", "half")}
_NONE = {_fold(w) for w in ("शून्य", "जीरो", "ज़ीरो", "zero", "shunya")}
_LESS_THAN_NONE = {_fold(w) for w in ("minus", "माइनस", "ऋण")}
_FILL = {_fold(w) for w in ("गो", "टा", "ठो", "ठे", "के", "a", "of", "ही", "मात्र", "केवल", "बस", "full", "पूरा")}
_NOT = {_fold(w) for w in ("नहीं", "नही", "नहि", "नै", "ना", "न", "nahi", "nahin", "nai", "na")}  # said after the number: "5 kattha nahi, 10"
_TAG = {_fold(w) for w in ("ना", "न", "na")}  # at the end of a sentence it only asks for agreement
_DO = {_fold(w) for w in ("दो", "do")}
_VERB = {_fold(w) for w in ("रहने", "छोड़", "rehne", "rahne", "chhod", "कर", "दे", "लगा", "करा", "पटा", "भर", "चला", "बुक", "kar", "de", "laga", "kara", "pata", "bhar", "chala", "book")}
_A = {_fold(w) for w in ("एक", "ek", "a", "one")}
_KATTHA = re.compile(_fold("^(कट्ठ|कठ्ठ|कठ्|कठा|कठे|कट्ट|kat+h?a|kath)"))
_BIGHA = re.compile(_fold("^(बीघ|बिगह|बिघ|bigh|beegh|bigaha)"))
_ACRE = re.compile(_fold("^(एकड़|acre|akad|ekad|ekar)"))
_DHUR = re.compile(_fold("^(धुर|dhur)"))
_PART_OF_FIELD = [(re.compile(_fold(rf"({part}) (भाग |हिस्सा |हिस्से |of )?(the |my |a )?(खेत|खेतक|khet|field|plot|जमीन|zameen|jameen)")), v)
                  for part, v in (("आधा|आधे|आधो|अधा|adha|aadha|aadhe|adhe|half", 0.5), ("तिहाई|tihai|a third|one third", 1 / 3),
                                  ("चौथाई|चौथाइ|chauthai|a quarter|one quarter|quarter", 0.25))]
_FIELDS_HALF = re.compile(_fold(r"(खेत|khet|field)(क)? (का |के |में |मे |ka |ke |me |mein )?(आधा|आधे|adha|aadha|aadhe|half)(?! (दाम|daam|रेट|rate|पैसा|paisa|price))"))


def _one(words: list[str]) -> float | None:
    """The number a few words say, or None when they do not say exactly one."""
    if not words:
        return None
    if len(words) == 1:
        w = words[0]
        if w in _PARTS:
            return _PARTS[w]
        if w in _HALF:
            return 0.5
        if w in _NONE:
            return 0.0
        if re.fullmatch(r"\d+(\.\d+)?", w):
            return float(w)
    if len(words) > 1 and words[0] in _PLUS:
        rest = _one(words[1:])
        return None if rest is None else rest + _PLUS[words[0]]
    said, used = _NUMBERS.read(words)
    return float(next(iter(said))) if len(said) == 1 and len(used) == len(words) else None


def _is_number(w: str) -> bool:
    return bool(re.fullmatch(r"\d+(\.\d+)?", w)) or w in _PARTS or w in _PLUS or w in _HALF or w in _NONE or w in _NUMBERS.table or w in _NUMBERS.hundred


def amount(text: str) -> tuple[float | None, float | None, bool]:
    """(kattha, share of the field, an amount was meant but cannot be used). The number has to stand right before the unit."""
    folded = _fold(text)
    share = next((v for pattern, v in _PART_OF_FIELD if pattern.search(folded)), 0.5 if _FIELDS_HALF.search(folded) else None)
    words = re.findall(r"\d+\.\d+|-(?=\d)|[\w\u0900-\u0963\u0966-\u097f]+", re.sub(r"(\d)([^\d.\s-])", r"\1 \2", folded))
    acre = 0.404686 * C.get("katha_per_ha")
    said: list[float] = []
    unusable = False
    for i, w in enumerate(words):
        unit = next((k for pattern, k in ((_KATTHA, 1.0), (_BIGHA, 20.0), (_ACRE, acre), (_DHUR, 0.05)) if pattern.match(w)), None)
        if unit is None:
            continue
        end = i
        while end > 0 and words[end - 1] in _FILL:
            end -= 1
        start = end
        while start > 0 and _is_number(words[start - 1]):
            start -= 1
        if end - start > 1 and (words[start] in _DO and start > 0 and words[start - 1] in _VERB
                                or words[start] in _A and (_one(words[start + 1:end]) or 0) >= 3):
            start += 1  # "kar do, 5 kattha", "a 5 kattha field"
        after = words[i + 1] if i + 1 < len(words) else ""
        if start == end or after in _NOT and not (after in _TAG and i + 2 == len(words)) or start > 0 and words[start - 1] == "not":
            continue  # no number here, or not this one
        n = _one(words[start:end])
        if n is None or start > 0 and (words[start - 1] == "-" or words[start - 1] in _LESS_THAN_NONE):
            unusable = True
        elif unit == 0.05 and said:
            said[-1] += n * unit  # "5 kattha 10 dhur"
        else:
            said.append(n * unit)
    if len({round(x, 2) for x in said}) > 1 or any(x < 0.95 for x in said):
        unusable = True
    if unusable:
        return None, None, True
    # Whole kattha, a half upwards: what is read out is then exactly what is booked.
    return (min(float(int(said[0] + 0.5)), MOST_KATTHA), None, False) if said else (None, share, False)


# ---- Words that look like one thing and mean another ----
_BUT = ("बाकी", "बांकी", "बाँकी", "baki", "baaki", "baanki")
_ACCOUNT = ("कितना", "कितने", "कतेक", "केतना", "हिसाब", "बकाया", "बैलेंस", "बता", "देखा", "मेरा", "मेरे", "हमर", "हमार", "हमरा", "kitna", "katek", "ketna", "hisab", "hisaab", "bakaya",
            "balance", "bata", "mera", "mere", "hamar", "how much", "my", "due")
_PRICE_WORDS = ("दाम", "रेट", "भाव", "खर्च", "पैसा", "पैसे", "पइसा", "टाका", "टका", "रुपय", "रुपिया", "price", "rate", "cost", "daam", "bhav", "paisa", "paise", "rupee", "rupaya", "taka", "money")
_MARKET_PRICE = ("भाव", "दाम", "रेट", "price of", "rate of", "bhav", "daam", "price", "rate")
_GRAIN = ("गेहूँ", "गेहूं", "गहूम", "धान", "चावल", "मक्का", "मकई", "मकै", "आलू", "अल्लू", "सरसों", "मसूर", "प्याज", "आटा", "gehu", "gehoon", "dhan", "chawal", "makka", "makai", "aloo", "sarson",
          "wheat", "paddy", "rice", "maize", "potato", "mustard", "onion", "flour")
_IRRIGATE = ("पानी", "पानि", "पटा", "पटव", "पटौ", "सिंचा", "लगेगा", "लागत", "लागी", "लगतै", "देना", "देब", "घंटा", "घंटे", "कट्ठा", "pani", "paani", "water", "irrigat", "patwan", "sinchai", "lagega", "lagat", "lagi", "kattha", "hour",
             "ghanta", "book", "बुक", "time", "समय", "टाइम", "same")
_MEASURE = ("इंच", "फीट", "फुट", "गहर", "एचपी", "हॉर्स", "हार्स", "वोल्ट", "किलोवाट", "किलोमीटर", "दूर", "मोट", "लंबा", "चौड़ा", "लोग", "किसान", "आदमी", "साल", "उमर", "उम्र", "inch", "feet", "foot", "deep", "gahra",
            "gehra", "horse", "hp", "volt", "kilowatt", "kw", "km", "far", "door", "wide", "thick", "people", "farmers", "years", "old", "log", "kisan", "aadmi")
_WITH_GOODS = re.compile(_fold(r"(धान|चावल|गेहूं|गेहूँ|गहूम|मकई|मक्का|अनाज|अन्न|भूसा|आलू|dhan|chawal|gehu|makai|anaaj|anaj|bhusa) (में|मे|से|सं|दे|दऽ|देकर|me|mein|se|de)(?![\w\u0900-\u097f])"
                               r"|\b(in|with|by|give|giving) (my )?(rice|wheat|paddy|grain|maize|straw|potatoes|kind)\b"))


# Paying later, beyond the fixed phrases of INTENTS: when the crop is cut or sold, half now and half later, no money at the moment.
_AFTER_SALE = ("फसल बेच", "फ़सल बेच", "फसल बिक", "फ़सल बिक", "बेच के", "बेचकर", "बेच कर", "बेचि क", "बेचि कऽ", "बिकला पर", "बिकला के", "बिकलाक", "बिकने पर", "बिकने के", "कटनी", "कटाई", "कटला", "कटलाक", "काटि क", "काट के", "काटकर", "कटने पर", "कटने के", "कटे पर", "कटे के", "फसल के बाद", "फसलक बाद", "फसल पर",
               "fasal bech", "phasal bech", "bech ke", "bechkar", "bech kar", "bikla par", "bikne par", "bikne ke", "katni", "kataai", "katla par", "katne ke baad", "katne par", "fasal par", "after harvest", "after the harvest", "after i sell", "after selling", "when i sell", "sell my crop", "sell the crop", "sell the wheat", "sell my wheat", "crop is sold", "when the crop", "at harvest")
_PAYS = (*_PRICE_WORDS, "पाइ", "दूँगा", "दूंगा", "दूँगी", "देंगे", "देब", "देम", "देबै", "दे देब", "दे देंगे", "चुका", "भुगतान", "paai", "dunga", "doonga", "dungi", "denge", "deb", "dem", "pay", "give")
_HALF_WORD = ("आधा", "आधे", "अधा", "अदहा", "aadha", "adha", "aadhe", "half")
_AFTERWARDS = ("बाद", "फिर", "फेर", "पाछाँ", "पाछू", "पीछे", "baad", "bad me", "phir", "pachha", "later", "afterwards", "after", "rest")
# "After Holi", "when my son sends money", "in instalments", "on credit".
_ON_CREDIT = ("उधार", "उधारी", "उधारे", "किस्त", "क़िस्त", "udhar", "udhaar", "udhari", "kist", "kisht", "on credit", "instalment", "installment", "in parts")
_NOT_NOW = ("होली के बाद", "छठ के बाद", "दिवाली के बाद", "बाद में", "बाद मे", "बाद चुका", "बैसाख", "वैशाख", "चैत", "जेठ", "अगले महीने", "अगिला महीना", "महीना बाद", "महीने बाद", "बिकेगा तब", "बिकेगी तब", "बिकाई तब", "बिकत तखन", "भेजी तब", "भेजी, तब", "भेजेगा तब", "भेजत तखन", "बाकी फसल", "holi ke baad", "baad me", "baad mein", "agle mahine", "bikega tab", "bhejega tab", "next month", "pay later", "come after", "after harvest", "later on")
_EMPTY = ("जेब में कुछ नहीं", "जेब खाली", "हाथ खाली", "हाथ तंग", "तंगी", "पैसे की कमी", "सब खर्च", "कतय सँ आनब", "कहाँ से लाऊँ पैस", "jeb khali", "jeb me kuch nahi", "haath khali", "hath khali", "haath tang", "tangi", "sab kharch", "pocket is empty", "broke")
_NO_MONEY = re.compile(_fold(r"(पैसा|पैसे|पइसा|पाइ|टाका|टका|रुपया|रुपये|रुपिया|paisa|paise|paisaa|paai|pai|taka|rupaya|rupya) (तो |त |तऽ |तँ |अभी |अबहीं |एखन |अखन |हाथ में |हाथ मे |पास |अभिए |to |ta |abhi |ekhan |akhan |haath me )*(नहीं|नही|नहि|नै|नइखे|ना|nahi|nahin|nai|naikhe)(?! ?(देब|देम|देंगे|दूंगा|दूंगी|देबै|deb|dem|denge|dunga|dungi)) ?(है|हैं|अछि|छै|बा|hai|achhi|chhai|ba)?(?![\w\u0900-\u097f])")
                       + r"|\b(no|not have|don't have|dont have|short of) (any |the |enough )?(money|cash)\b|(can ?not|can't|cant) pay (now|today|right now|at once|all|full)")


def pays_later(text: str) -> bool:
    """ "I will pay when the crop is sold", "half now, half later", "I have no money today"."""
    tl = clean(text).lower()
    if any(_has(tl, w) for w in _PAYS) and (any(_has(tl, w) for w in _AFTER_SALE) or any(_has(tl, w) for w in _HALF_WORD) and any(_has(tl, w) for w in _AFTERWARDS)):
        return True
    if sum(tl.count(w) for w in _HALF_WORD) > 0 and any(_has(tl, w) for w in (*_AFTER_SALE, "बाद में", "बाद मे", "baad me", "later")):
        return True
    if any(_has(tl, w) for w in _EMPTY) or any(_has(tl, w) for w in _ON_CREDIT) or any(_has(tl, w) for w in (*_PAYS, "लेत", "बिकेगा", "let")) and any(_has(tl, w) for w in _NOT_NOW) \
            and not any(_has(tl, w) for w in ("पहले", "पहिले", "पहिने", "pahle", "pehle", "pahile", "first")):  # "water first, money later" has its own answer
        return True
    return _NO_MONEY.search(_fold(text)) is not None


def _not_meant(text: str, tl: str, found: list[str]) -> set[str]:
    """Intents whose word is in the sentence but not their meaning."""
    out: set[str] = set()
    if "balance" in found and not any(_has(tl, k) for k in INTENTS["balance"] if k not in _BUT) and not any(_has(tl, k) for k in _ACCOUNT):
        out.add("balance")  # Bhojpuri "हँ बाकी ...": "yes, but ..."
    if "price" in found and any(_has(tl, k) for k in _MEASURE) and not any(_has(tl, k) for k in _PRICE_WORDS):
        out.add("price")  # "how many inches is the pipe?"
    if "pay" in found and _WITH_GOODS.search(_fold(text)):
        out.add("pay")  # "can I pay in rice?" is for a person to answer
    return out


def parse(text: str, default_lang: str = "hi") -> Parsed:
    t = clean(text)
    tl = t.lower().translate(DEVANAGARI_DIGITS)
    found = [i for i in PRIORITY if any(_has(tl, kw) for kw in INTENTS[i])]
    found = [i for i in found if i not in _not_meant(t, tl, found)]
    if "harvest" not in found and not {"cancel", "issue", "advice"} & set(found) and pays_later(t):
        found = ["harvest", *found]
    if "price" in found and "advice" not in found and any(_has(tl, k) for k in _MARKET_PRICE) and any(_has(tl, k) for k in _GRAIN) \
            and not any(_has(tl, k) for k in _IRRIGATE):
        found = ["advice", *found]  # the price of wheat today, not of water for it
    intent = found[0] if found else {"1": "yes", "2": "no"}.get(tl, "unknown")  # the key alone; "at 2 o'clock" is no answer
    # A bare yes/no outranks weaker cues ("हाँ बुक करो" is a yes to a pending offer).
    if "yes" in found and any(_has(tl, k) for k in ("हाँ", "हां", "haan", "yes", "हँ", "ji", "जी")) and \
            not {"cancel", "issue", "why", "price", "balance", "harvest"} & set(found):
        intent = "yes"
    if "no" in found and intent in ("book", "when", "yes") and any(_has(tl, k) for k in ("नहीं", "nahi", "no", "not", "dont", "don't", "नै", "ना")):
        intent = "no"
    m3 = None
    hours = None
    mm = re.search(r"(\d+(?:\.\d+)?)\s*(m3|m³|घन\s*मीटर|cubic|क्यूबिक|kyubik)", tl)
    if mm:
        m3 = min(float(mm.group(1)), MOST_M3)
    kattha, share, which_amount = amount(t)
    if kattha == 1 and intent == "price":
        kattha = None  # "what is one kattha?" asks for the rate
    mh = re.search(r"(\d+(?:\.\d+)?)\s*(घंटा|घंटे|घंटा|ghanta|ghante|hour|hours|hr)", tl)
    if mh:
        hours = float(mh.group(1))
    mb = re.search(r"\b(b\d{7})\b", tl)
    return Parsed(intent=intent, language=detect_language(t, default_lang), m3=m3, hours=hours,
                  kattha=kattha, share=share, which_amount=which_amount,
                  booking_id=mb.group(1).upper() if mb else None, all_intents=found,
                  injection_flag=bool(INJECTION.search(t)), text=t, other_day=any(_has(tl, w) for w in OTHER_DAY))
