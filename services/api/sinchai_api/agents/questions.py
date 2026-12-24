"""The questions farmers ask before they trust a new pump: why pay first, what is an hour, why not me, why dearer than
the neighbour, why not an electric pump, who took extra money. Each has one short true answer; an open offer stays open behind it.

The words in Maithili and Bhojpuri must be reviewed by native speakers before field use (docs/decisions/0005-languages.md).
"""

from __future__ import annotations

from sinchai_schemas import constants as C

from .. import db, promise_live
from ..state import get_state
from ..tools import ToolContext
from . import i18n, runtime
from .nlu import Parsed, has_any

MONEY = ("पैसा", "पैसे", "पइसा", "पाइ", "टाका", "रुपया", "रुपये", "पेमेंट", "paisa", "paise", "rupaya", "rupaye", "money", "pay", "payment")
WATER = ("पानी", "पानि", "pani", "paani", "water")
# "The power is cut" is news about the feeder, not a question about buying water from an electric pump.
POWER_CUT = ("बिजली नहीं", "बिजली नै", "बिजली नइखे", "बिजली ना", "बिजली गुल", "बिजली कट", "बिजली चली", "बिजली चल गे", "बिजली चल गइ", "बिजली गई", "बिजली गेल",
             "बिजली गइल", "बिजली बंद", "बिजली कब", "बिजली कहिया", "बिजली आई", "बिजली आयी", "बिजली आइल", "बिजली आयल", "bijli nahi", "bijli nai", "bijli gul", "bijli kat", "bijli chali", "bijli gayi",
             "bijli gai", "bijli band", "bijli kab", "bijli aai", "bijli aayi", "power cut", "power is cut", "power is gone", "power is off", "no power", "no electricity",
             "electricity is gone", "electricity is off")
WORDS: dict[str, tuple[tuple[str, ...], ...]] = {  # a question is heard when every group has a word in it
    "overcharge": (("ज़्यादा", "ज्यादा", "बेसी", "जादे", "जादा", "अलग से", "ऊपर से", "एक्स्ट्रा", "घूस", "extra", "zyada", "jyada", "besi", "jade", "bribe"),
                   ("मांग", "माँग", "ले रह", "लेत", "लिया", "लेलक", "लेलस", "mang", "maang", "asking", "asks", "asked", "took", "takes", "wants", "le rah")),
    "pay_first": (("पहले", "पहिने", "पहिले", "एडवांस", "pahle", "pehle", "pahine", "pahile", "first", "advance", "before"), MONEY),
    "per_hour": (("घंटा", "घंटे", "घंटाक", "घण्टा", "ghanta", "ghante", "hour", "hours"),
                 ("कितना", "कितने", "कितनी", "कतेक", "केतना", "दाम", "रेट", "kitna", "kitne", "katek", "ketna", "rate", "how much", "how many", "price")),
    "why_not_me": (("क्यों", "किएक", "काहे", "कैसे", "why", "kyon", "kyu", "kiek", "kahe"),
                   ("मुझे नहीं", "मुझे क्यों", "मेरा क्यों नहीं", "हमरा किएक", "हमरा काहे", "हमरा नै", "हमरा ना", "उसको", "उनको", "ओकरा", "हुनका", "बड़े किसान",
                    "बड़का", "not me", "big farmer", "bigger farmer", "him and not", "mujhe nahi", "mujhe kyon", "mujhe kyu", "hamra kiek",
                    "hamra kahe", "usko", "okra", "bada kisan")),
    "electric": (("बिजली", "बिजुली", "इलेक्ट्रिक", "कनेक्शन", "नलकूप", "ट्यूबवेल", "bijli", "bijlee", "bijuli", "electric", "farm power", "power line",
                  "power connection", "farm connection", "power pump", "nalkoop", "nalkup", "tubewell", "tube well"),),
    "dearer": (("महँगा", "महंगा", "महँग", "महंग", "सस्ता", "सस्त", "पड़ोसी", "पड़ोसिया", "mahanga", "mehnga", "mahang", "sasta", "padosi",
                "dearer", "expensive", "costly", "cheaper", "neighbour", "neighbor"),),
    "evening": (("शाम", "साँझ", "सांझ", "रात", "राति", "shaam", "sham", "saanjh", "raat", "evening", "night"), WATER),
    "other_crop": (("तम्बाकू", "तंबाकू", "तमाकू", "सरसों", "सरिसो", "गन्ना", "ऊख", "मसूर", "मसुरी", "चना", "हल्दी", "हरदी", "केला", "लीची", "प्याज", "पियाज",
                    "tambaku", "tobacco", "sarson", "sarso", "mustard", "ganna", "sugarcane", "masoor", "masur", "lentil", "haldi", "turmeric",
                    "kela", "banana", "litchi", "onion", "pyaz"),),
}


def heard(p: Parsed) -> str | None:
    """Which of these questions was asked, if any."""
    k = next((k for k, groups in WORDS.items() if all(has_any(p.text, g) for g in groups)), None)
    if k == "electric" and (has_any(p.text, POWER_CUT) or p.intent == "issue"):
        return None
    return None if k == "other_crop" and p.intent in ("advice", "quality", "schemes") else k


def usual_price() -> tuple[int, float]:
    """Rupees and m3 for one watering of one kattha."""
    m3 = C.get("buyer_depth_mm") * 10 / C.get("katha_per_ha")
    return round(m3 * C.get("sinchaislot_tariff_rs_per_m3")), m3


def field_size(on_file: int, said: int, farmer_id: str, lang: str, who: i18n.Line, run: runtime.Run, ctx: ToolContext) -> i18n.Line:
    """The farmer says the field is bigger than the one on our list: a person checks it."""
    run.call("report_issue", {"farmer_id": farmer_id, "kind": "field", "note": f"says {said} kattha, we have {on_file}"}, ctx)
    return i18n.say("field_size", lang, kattha=on_file, operator=who)


def reply(key: str, p: Parsed, farmer_id: str, lang: str, who: i18n.Line, run: runtime.Run, ctx: ToolContext) -> i18n.Line:
    per, m3_kattha = usual_price()
    st = get_state()
    with db.session() as s:
        plot = s.query(db.Plot).filter(db.Plot.farmer_id == farmer_id).order_by(db.Plot.need_m3.desc(), db.Plot.id).first()
        m3 = (plot.need_m3 if plot else 0.0) or m3_kattha * (plot.area_ha * C.get("katha_per_ha") if plot else 1.0)
        crop = plot.crop if plot else "wheat"
        kattha = max(round(m3 / (promise_live.m3_per_kattha(plot, m3) if plot else m3_kattha)), 1)
        promised = len(promise_live.promised_fields(st, s, plot.pump_id if plot else st.pump_id))
        other = promise_live.diesel_seller(s, m3)
    full_sun = C.get("pump_rated_flow_m3h")
    if key == "overcharge":
        r = run.call("report_issue", {"farmer_id": farmer_id, "kind": "overcharge", "note": p.text}, ctx)
        return i18n.say(key, lang, per=per, issue_id=r.get("issue_id", "-"), operator=who)
    if key == "per_hour":
        return i18n.say(key, lang, per=per, k=f"{full_sun / m3_kattha:.1f}".removesuffix(".0"), kattha=kattha, hours=f"{max(round(m3 / full_sun * 2) / 2, 0.5):g}")
    if key in ("dearer", "electric"):
        line = i18n.say(key, lang, per=per, kattha=kattha, price=round(m3 * C.get("sinchaislot_tariff_rs_per_m3")))
        return line if not other else line + " " + i18n.say("best_other", lang, seller=i18n.person(other["name"], lang), price=other["price_rs"])
    if key == "why_not_me":
        return i18n.say(key, lang, n=promised)
    if key == "other_crop":
        run.call("report_issue", {"farmer_id": farmer_id, "kind": "field", "note": p.text}, ctx)
        return i18n.say(key, lang, crop=i18n.crop_name(crop, lang), per=per, operator=who)
    return i18n.say(key, lang)
