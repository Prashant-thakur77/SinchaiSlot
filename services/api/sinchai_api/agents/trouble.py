"""A bad day on the phone: the water did not all come, a neighbour cut the ditch, the pump smokes, the crop died, a wrong number,
abuse. Every complaint is written down with the farmer's own words and a person rings back; nobody hears "nothing booked".

The words in Maithili and Bhojpuri must be reviewed by native speakers before field use (docs/decisions/0005-languages.md).
"""

from __future__ import annotations

import re

from .. import tools
from ..state import get_state
from ..tools import ToolContext
from . import i18n, runtime
from .consent import plain_no
from .nlu import INTENTS, Parsed, clean, has_any
from .questions import BACK, CROPS, HOUR, HOW_MUCH, MONEY, OTHERS, POWER_CUT, WATER, is_question

METER = ("मीटर", "लीटर", "बूँद", "बूंद", "meter", "litre", "liter", "drop")
CHANNEL = ("नाली", "नाला", "पाइप", "nali", "naali", "channel", "ditch", "pipe")
FIELD = ("खेत", "जमीन", "ज़मीन", "कोना", "कोन", "कोने", "हिस्सा", "भाग", "khet", "field", "land", "corner", "part", "portion", "patch", "side", "जड़", "roots")
FARMED = (*CROPS, "फसल", "फ़सल", "गेहूँ", "गेहूं", "गहूम", "धान", "fasal", "phasal", "gehu", "gehun", "crop", "wheat", "paddy", "plants")
# The water did not come, or not all of it.
SHORT = ("नहीं आया", "नही आया", "नहीं आयी", "नहीं आई", "नहीं आता", "नहीं आ रहा", "नहीं पहुँच", "नहीं पहुंच", "पहुँचा नहीं", "पहुंचा नहीं", "पहुँचा ही नहीं", "पहुंचा ही नहीं", "आया नहीं", "आया ही नहीं", "मिला नहीं", "मिला ही नहीं",
         "नहीं मिला", "पूरा नहीं हुआ", "कम आ", "कम मिला", "कम दिया", "कम पानी", "पानी कम", "पानि कम", "कम गिर", "नहीं गिरा", "गिरा नहीं", "गिरा ही नहीं", "ना गिरल", "नै खसल", "आधा पानी", "आधा ही", "बीच में ही", "बीच में बंद", "बीच में रुक", "बीचहि", "जल्दी बंद", "नहीं दिया", "दिया नहीं",
         "नै आयल", "नहि आयल", "नै आएल", "नहि आएल", "नै अयल", "नै आबि", "नहि आबि", "नै पहुँच", "नहि पहुँच", "नै भेटल", "नहि भेटल", "नै देल", "नहि देल", "कम भेटल", "कम आयल", "कम देल", "अदहे", "आधे पानि", "पानि आधे", "बीचे मे",
         "ना आइल", "नइखे आइल", "आइल ना", "ना पहुँच", "नइखे पहुँच", "पहुँचल ना", "ना मिलल", "मिलल ना", "नइखे मिलल", "कम मिलल", "कम आइल", "आधे पानी", "पानी आधे", "ना दिहल", "ना देल", "बीचे में", "ना आवत", "नइखे आवत",
         "nahi aaya", "nahin aaya", "nahi aya", "nahi mila", "nahi pahuncha", "nahi pahucha", "pura nahi", "poora nahi", "kam aaya", "kam mila", "pani kam", "paani kam", "nai ayal", "nai aayal", "nahi aayal", "nai bhetal", "na aail", "na ail", "na milal", "kam milal",
         "aadha hi", "did not come", "didn't come", "did not all", "did not reach", "didn't reach", "not come", "not enough", "less water", "was less", "got less", "came less", "less came", "too little", "stopped early", "stopped in the middle", "never came", "never reached",
         "never arrived", "did not arrive", "didn't arrive", "no water reached", "no water came", "got nothing", "got no water", "only half", "half the water", "did not get", "didn't get", "not reach")
# The field is not full. Before a watering these words ask for one, after it they are a complaint.
DRY = ("सूखा", "सूखी", "सूखे", "सुखा", "सुखल", "सुखले", "सूखल", "सूखले", "खाली रह", "नहीं भर", "भरा नहीं", "आधा भर", "आधे भर", "अदहा भर", "नहीं पट", "पटा नहीं", "नै भरल", "नहि भरल", "नै पटल", "नहि पटल",
       "ना भरल", "नइखे भरल", "भरल ना", "ना पटल", "नइखे पटल", "sukha", "sookha", "nahi bhara", "nai bharal", "na bharal", "aadha bhara", "dry", "not full", "half full", "not filled", "unfilled", "not watered", "धूल", "धूरा", "धूरे", "धूर उड़", "दरार", "नहीं भीग", "नै भीज", "ना भीज", "dhool", "dhul", "dhoor", "darar", "dusty", "crack")
HALF = ("आधा", "आधे", "अधे", "अदहा", "अधूरा", "अधूरे", "aadha", "adha", "adhe", "adhura", "half", "unfinished", "सिर्फ", "केवल", "एक कोना", "एके कोना", "one corner", "only")
REST = ("बाकी", "बाकि", "बाँकी", "बांकी", "बचल", "बचा हुआ", "बचे हुए", "baki", "baaki", "bachal", "remaining", "the rest")
STOPPED = ("बंद", "बन्न", "रुक ग", "रुकि ग", "band", "ruk gaya", "khatam", "खतम", "ख़त्म", "खत्म", "finished", "stopped", "closed", "switched off", "shut")
EARLY = ("समय से पहले", "समय सँ पहिने", "समय से पहिले", "जल्दी बंद", "जल्दी बन्न", "मिनट में बंद", "मिनट में बन्न", "मिनट मे बंद", "मिनट मे बन्न", "तुरंत बंद", "तुरते बंद", "jaldi band", "minute me band", "minute mein band", "too early", "closed early", "off early", "before time", "before the time", "not even one hour")
WANT = ("चाहिए", "चाही", "चाहीं", "पटाना", "पटाउ", "पटा दो", "पटा दी", "पटा दिअ", "भर दी", "बुक कर दी", "बुक कर द", "बुकिंग कर", "नामसँ लिखि", "नाम से लिख", "दे दीं", "पानी दीं", "बुक करि", "बुक करा", "बुक करना", "पानी लिख", "पानि लिखि", "पानी दे द", "पानी दे दी", "पानि दिअ",
        "chahiye", "chahi", "book kar", "need", "want", "to book", "please book", "book it", "book my", "book me", "book the", "book a", "book water", "book for", "give me water", "give water")
COMPLAINT = ("शिकायत", "सिकायत", "shikayat", "sikayat", "complain")
PAID = ("पूरा पैसा", "पूरे पैसे", "पैसा पूरा", "पैसे पूरे", "पूरा पइसा", "पइसा पूरा", "पूरा पाइ", "पाइ पूरा", "पूरा टाका", "टाका पूरा", "पूरा रुपया", "रुपया पूरा", "सब पैसा", "सब पाइ", "pura paisa", "poora paisa", "paisa pura",
        "paid in full", "paid the full", "paid full", "full money", "full price", "paid for all", "paid for the whole", "all the money", "whole price")
ELSEWHERE = ("दूसरे के खेत", "दूसरे खेत", "दुसरे के खेत", "किसी और के खेत", "बगल वाले के खेत", "बगल के खेत", "पड़ोसी के खेत", "गलत खेत", "ग़लत खेत", "मेरे खेत में नहीं", "मेरे खेत में तो नहीं", "दोसर के खेत", "दोसरा के खेत", "दोसर खेत", "दोसराक खेत",
             "आनक खेत", "आन खेत", "हमर खेत मे नै", "हमर खेत मे नहि", "हमरा खेत में ना", "हमार खेत में ना", "पड़ोसिया के खेत", "पड़ोसियाक खेत", "galat khet", "dusre ke khet", "dosra ke khet", "wrong field", "wrong plot", "wrong land",
             "someone else's field", "somebody else's field", "another field", "other field", "whose field", "केकर खेत", "ककर खेत", "किसका खेत", "neighbour's field", "neighbor's field", "not in my field", "not my field")
TO_SELF = ("अपनी तरफ", "अपने तरफ", "अपना तरफ", "अपनी ओर", "अपना ओर", "अपना दिस", "अपने खेत", "अपना खेत", "अपनी खेत", "apni taraf", "apna taraf", "apna dis", "apne khet", "apna khet", "his side", "his own", "his field", "their side", "their own", "their field")
CUT = ("मेंड़ काट", "मेड़ काट", "मेढ़ काट", "आरि काट", "आर काट", "नाली काट", "नाला काट", "पाइप काट", "मेंड़ तोड़", "नाली तोड़", "चुरा", "चोरी", "cut the", "broke the", "stole", "stolen", "steal", "mend kaat", "nali kaat", "chura", "chori")
TOOK = ("ले गया", "ले गए", "ले लिया", "मोड़ लिया", "मोड़ दिया", "लऽ गेल", "लs गेल", "ल गेल", "लऽ लेलक", "मोड़ि ले", "मोड़ि दे", "मोड़ लेल", "घुमा लि", "घुमा ले", "घुमा दि", "घुमा दे", "ले गइल", "ले लिहलस", "ले लेलस", "मोड़ लिहलस", "le gaya", "le gail", "la gel", "took", "taken", "takes", "diverted", "turned")
# What people talk about after a watering, and the words of somebody who tells what happened.
ABOUT_IT = (*WATER, *FIELD, *MONEY, *METER, "मसीन", "डीजल", "diesel", "पटौनी", "मोटर", "मशीन", "कियारी", "क्यारी", "माटी", "मिट्टी", "माटि", "बूँद", "बूंद", "हिसाब", "हिस्सा", "रुपिय", "अमाउंट", "कट्ठा", "motor", "machine", "kiyari", "mitti", "maati", "hisab", "rupiya", "amount", "charged", "kattha", "irrigation", "soil", "bed")
TELLS = ("गया", "गयी", "गई", "गए", "दिया", "दिए", "दी", "लिया", "लिए", "लिये", "पड़ा", "पड़ी", "था", "थी", "थे", "हुआ", "हुई", "आया", "आयी", "चला", "चली", "छोड़", "गेल", "देल", "देलिय", "देलक", "देलनि", "देलखिन", "देलहु", "लेल", "लेलिय", "लेलक", "लेलनि", "लेलखिन", "लेलहु", "भेल", "छल", "आयल", "कयल", "केलक", "केलिय", "केलहु", "गइल", "गइनी", "देहनी", "देहल", "देनी", "दिहल", "देलस", "लेलस", "लेहल", "लिहल",
         "भइल", "रहल", "चलल", "गिरा", "गिरल", "भरनी", "छूट", "छोड़ दे", "भेटल", "मिलल", "bhetal", "milal", "gaya", "gayi", "gaye", "diya", "diye", "liya", "liye", "tha", "thi", "hua", "hui", "aaya", "gel", "del", "bhel", "chhal", "gail", "gayil", "dihal", "delas", "lelas", "bhail", "rahal", "bharni", "gone", "went", "came", "come", "stopped", "finished", "charged", "paid", "was", "were",
         "got", "gave", "left", "did", "ran", "closed", "called", "reaching", "only", "still")
PLEASED = ("धन्यवाद", "शुक्रिया", "बढ़िया", "बहुत अच्छा", "नीक", "खुश", "ठीक से आ", "अच्छे से", "पूरा आ गया", "पूरा भर गया", "पूरा भरि गेल", "पूरा भर गइल", "dhanyavad", "dhanyawad", "shukriya", "badhiya", "thank", "thanks", "very good", "well done", "happy", "all came", "fully watered")
FILLED = ("भर गया", "भर गइल", "भर गेल", "भरि गेल", "लबालब", "पट गया", "पटि गेल", "पट गइल", "पूरा मिला", "पूरा मिल", "पूरा भेटल", "पूरा आया", "पूरा आ गया", "पूरा आयल", "पूरा आइल", "सब ठीक", "सभ ठीक", "सब बढ़िया", "bhar gaya", "bhar gail", "bhari gel", "pura mila", "poora mila", "sab theek", "sab thik",
          "sab badhiya", "got full", "is full", "fully filled", "filled up", "all is well", "everything is fine", "everything is ok", "all fine", "all good")
# "No complaint": the "no" belongs to the complaint.
NO_FAULT = re.compile(r"(शिकायत|सिकायत|दिक्कत|परेशानी|समस्या|shikayat|dikkat|pareshani)( (\S*कायत|कोई|कुछ|कुछो|की|के|बात|भी|त|तो|कोनो|कवनो|kuch|koi|kono|ki|baat|bhi))* (नहीं|नही|नहि|नै|नइखे|ना|nahi|nahin|nai|naikhe|na)(?![\u0900-\u0963a-z])"
                      r"|\b(no|not any|without any) (complaints?|problems?|issues?|trouble)\b")
WHETHER = ("कि नहीं", "कि नही", "कि नै", "कि नहि", "कि ना", "या नहीं", "ki nahi", "ki nai", "ki na", "or not", "whether")
ARRIVED = ("पहुँच", "पहुंच", "चहुँप", "चढ़ ग", "जमा भे", "जमा भइ", "जमा हु", "reached", "arrived", "received", "come through")
WHEN = ("कब", "कखन", "कहिया", "kab", "kakhan", "kahiya", "when")
NEXT = (*WHEN, "अगली", "अगिला", "फिर से", "फेर सँ", "फेर से", "दोबारा", "agli", "agla", "phir se", "dobara", "next", "again")
IF = ("अगर", "यदि", "जँ", "जौं", "जों", "जदि", "मान लीजिए", "मान लो", "agar", "yadi", "jadi", "if", "suppose", "in case")
THEN = ("तो", "तऽ", "तँ", "त", "then")
WILL = ("आएगा", "आयेगा", "जायेगा", "आओत", "aayega", "ayega", "jayega", "मिलेगा", "मिलेगी", "मिलेंगे", "होगा", "जाएगा", "लौटेगा", "लौटेंगे", "करोगे", "करेंगे", "दोगे", "भेटत", "घुरत", "हेतै", "होएत", "देब", "मिली", "लवटी", "होई", "करब", "milega", "hoga", "bhetat", "mili", "लागी", "पड़ी", "लागत", "लगेगा", "पड़ेगा", "पड़त", "will", "would", "do i get", "can i get")
# The rest of a bad day: what is heard, in this order.
WORDS: dict[str, tuple[tuple[tuple[str, ...], ...], ...]] = {
    "danger": ((("धुआँ", "धुआं", "धुँआ", "धुंआ", "चिंगारी", "चिनगी", "करंट मार", "करेंट मार", "करंट लग", "झटका", "आग लग गई", "आग लग गइल", "आगि लागि", "जलने की", "dhuan", "dhua", "chingari", "current mar", "smoke", "smoking", "spark", "electric shock", "got a shock",
                 "burning", "on fire", "caught fire"),),),
    "noisy": ((("आवाज", "आवाज़", "खड़खड़", "खटखट", "घरघर", "कंपन", "काँप", "थरथर", "awaz", "awaaz", "khadkhad", "noise", "noisy", "rattl", "shaking", "vibrat", "grinding"), ("पंप", "पम्प", "मोटर", "मशीन", "pump", "motor", "machine")),),
    "crop_died": ((FARMED, ("सूख गई", "सूख गया", "सूख गये", "सूख गए", "मर गई", "मर गया", "मर गइल", "बरबाद", "बर्बाद", "नष्ट", "जल गई", "जल गया", "सुखा गेल", "सूखि गेल", "सुखि गेल", "मरि गेल", "जरि गेल", "सूख गइल", "जर गइल", "sukh gayi", "sookh gayi", "mar gayi",
                            "barbad", "sukha gel", "mar gail", "died", "has died", "is dead", "are dead", "destroyed", "withered", "ruined", "is lost")),),
    "nobody_came": ((("सुबह से", "सबेरे से", "सवेरे से", "भोरे सँ", "भोरेसँ", "भोर सँ", "भिनसरे सँ", "भिनसर सँ", "बिहाने से", "बिहान से", "भोरे से", "फजिरे से", "घंटे से", "घंटा से", "घंटा सँ", "घंटासँ", "कब से", "कखन सँ", "कहिया सँ", "subah se", "sabere se", "bihane se", "bhore sa", "bhore se", "kab se", "ghante se", "ghanta se",
                      "since morning", "since the morning", "since dawn", "for hours", "for two hours", "for three hours", "all morning", "whole morning", "all day", "whole day"),
                     ("कोई नहीं आ", "कोई आया नहीं", "कोई नही आ", "कोई नहीं है", "केओ नै आ", "केओ नहि आ", "कियो नै आ", "कियो नहि आ", "केओ नै अ", "कियो नै अ", "केहू ना आ", "केहू नइखे", "केहू ना बा", "केहू आइल ना", "koi nahi aa", "koi nahin aa", "koi aaya nahi", "kehu na aa", "kehu naikhe", "keo nai aa", "kiyo nai aa", "nobody", "no one", "no body", "noone",
                      "बैठ", "बइठ", "बैस", "खड़ा", "खड़ी", "ठाढ़", "इंतजार", "इंतज़ार", "baith", "bais", "khada", "khadi", "thadh", "sitting", "sat here", "standing", "waiting")),),
    "sick": ((("बीमार", "बिमार", "तबीयत", "तबियत", "मोन खराब", "मन खराब", "बुखार", "बोखार", "अस्पताल", "bimar", "beemar", "tabiyat", "tabiat", "bukhar", "aspatal", "i am ill", "i'm ill", "am sick", "i'm sick", "is ill", "is sick", "fever", "hospital"),),),
    "wrong_number": ((("गलत", "ग़लत", "रॉन्ग", "रांग", "रौंग", "राँग", "galat", "wrong", "rong"), ("नंबर", "नम्बर", "ठाम", "जगह", "आदमी", "number", "nambar", "jagah", "person", "place")), (("किसान नहीं हूँ", "not a farmer", "फोन नहीं किया", "फ़ोन नहीं किया", "फोन नै केन", "फोन ना कइन", "never called", "did not call"),)),
    "abuse": ((("चोर", "लुटेरा", "लूट", "ठग", "धोखा", "धोखेबाज", "बेकार", "कोनो काजक नै", "भाड़ में", "भाड़ मे", "भाँड़ मे", "साले", "साला", "कमीने", "कमीना", "हरामी", "हरामखोर", "बेवकूफ", "आग लगा द", "निकम्म", "नालायक", "बकवास", "झूठे", "झुट्ठा", "मूर्ख", "दिमाग खा", "दिमाग मत", "शर्म", "nikamm", "nalayak", "bakwas", "jhoothe", "dimag", "eat my head", "shut up", "nonsense", "chor", "loot", "lut", "thag", "dhokha", "bekar", "bhad me", "bhaad mein",
                "saale", "kamine", "harami", "bewkoof", "thief", "thieves", "robber", "cheat", "useless", "go to hell", "idiot", "stupid", "bloody", "liar", "liars", "fraud", "shame on"),),),
}
CANNOT_HEAR = ("आवाज़ नहीं", "आवाज नहीं", "आवाज नै", "आवाज नइखे", "आवाज ना", "सुनाई नहीं", "सुनाइ नै", "सुनाई नै", "सुनात नइखे", "सुनाई नइखे", "नहीं सुन", "awaz nahi", "awaaz nahi", "awaz nai", "awaz naikhe", "sunai nahi", "sunai nai", "can't hear", "cannot hear", "can not hear",
               "hear nothing", "hear anything", "हैलो", "हेलो", "हलो", "hello", "helo")
KIND = {"danger": "machine", "noisy": "machine", "crop_died": "crop"}


def not_heard(p: Parsed) -> bool:
    """Silence, or "hello? I cannot hear you": what was said last is said again."""
    return not any(ch.isalnum() for ch in p.text) or has_any(p.text, CANNOT_HEAR)


def pleased(p: Parsed) -> bool:
    """Praise, also when a "not" follows: "very good, this time I did not have to run after a pump"."""
    first = " ".join(p.text.split()[:5])
    return (has_any(p.text, PLEASED) and "no" not in p.all_intents or has_any(first, PLEASED) and not has_any(first, INTENTS["no"])
            ) and not has_any(p.text, (*SHORT, *DRY, *HALF))


def all_well(p: Parsed) -> bool:
    """ "The field is full, I have no complaint": the words of a complaint, and none."""
    text = clean(p.text).lower()
    rest = NO_FAULT.sub(" ", text)
    return ((rest != text or has_any(rest, FILLED)) and not is_question(p) and not has_any(rest, (*SHORT, *DRY, *HALF, *WANT, *OTHERS, *ELSEWHERE))
            and not has_any(re.sub(r"^((नहीं|नही|नै|ना|no|nahi|nai|na)[\s,]+)+", "", rest), INTENTS["no"]))


def asks_after_payment(p: Parsed) -> bool:
    """ "I paid in cash yesterday, has it arrived?" """
    asks = has_any(p.text, WHETHER) or is_question(p) and has_any(p.text, ARRIVED) and "no" not in p.all_intents
    return asks and has_any(p.text, (*MONEY, "नगद", "नकद", "cash")) and not has_any(p.text, (*WATER, *FIELD, *BACK))


def asks_next(p: Parsed) -> bool:
    """ "When is my next turn?" and nothing about what came or what was paid."""
    return has_any(p.text, WHEN) and not has_any(p.text, (*TELLS, *MONEY, *DRY))


def two_sizes(p: Parsed) -> bool:
    """ "I paid for twelve kattha and seven kattha got water": about water, not about a price."""
    return len(re.findall("कट्ठ|कठ्ठ|kattha|katha", p.text.lower())) > 1 and has_any(p.text, (*WATER, *MONEY, "दाम")) and has_any(p.text, TELLS)


def _ways(p: Parsed, *ways: tuple[tuple[str, ...], ...]) -> bool:
    return any(all(has_any(p.text, g) for g in way) for way in ways)


def has_condition(p: Parsed) -> bool:
    return has_any(p.text, IF)


def _supposed(p: Parsed) -> bool:
    """ "If the water does not come, do I get my money back?" asks, and complains about nothing yet."""
    return has_condition(p) or is_question(p) and has_any(p.text, WILL) and has_any(p.text, THEN)


def _tells_of_it(p: Parsed) -> bool:
    """A longer sentence about what happened, in words we do not know. After a watering that is a complaint, unless it praises,
    or asks for something: it is never "nothing booked" or "your field has enough"."""
    return (len(p.text.split()) > 3 and p.intent in ("no", "unknown", "book", "when", "balance", "pay", "price", "issue", "greet", "diesel") and has_any(p.text, ABOUT_IT)
            and (has_any(p.text, TELLS) or "no" in p.all_intents and not plain_no(p.text)) and not pleased(p) and not has_any(p.text, WANT) and not (is_question(p) and has_any(p.text, (*NEXT, *WILL, *HOW_MUCH))) and not has_any(p.text, WHETHER))


def _short_after(p: Parsed, water: dict) -> bool:
    """Words that only complain once the water has come: half the field, the rest of it, stopped early, paid for twelve and got seven."""
    if has_any(p.text, WHETHER):
        return False
    rest = water["came_kattha"] >= water["kattha"] and _ways(p, (REST, (*FIELD, "कट्ठा", "kattha"))) and not has_any(p.text, HOW_MUCH)
    return rest or two_sizes(p) or not has_any(p.text, HOW_MUCH) and _ways(p, ((*FIELD, *WATER), HALF, (*TELLS, *MONEY)), (STOPPED, HOUR, (*TELLS, *MONEY))) or not is_question(p) and has_any(p.text, EARLY)


def heard(p: Parsed, water: dict | None) -> str | None:
    """What went wrong, if anything. `water`: what this farmer paid for in the last days (tools.last_water); "my field is not
    full" and "I want my money back" are about that."""
    if _supposed(p) or asks_after_payment(p):
        return None
    came = water is not None and water["came_kattha"] > 0
    if came and _short_after(p, water) and not has_any(p.text, WANT) and not all_well(p):
        return "short_water"
    if has_any(p.text, POWER_CUT):
        return None
    if _ways(p, ((*WATER, *METER), SHORT), (CUT, (*WATER, *OTHERS, *TO_SELF)), ((*WATER, *CHANNEL), TOOK, (*OTHERS, *ELSEWHERE, *TO_SELF))) or _ways(p, (WATER, ELSEWHERE)) and not has_any(p.text, WANT):
        return "short_water"
    if water and not all_well(p) and (_ways(p, (PAID,), (COMPLAINT, (*WATER, *FIELD)), (BACK, (*MONEY, "amount", "रकम")), (("refund",),)) and not (is_question(p) and has_any(p.text, WILL))
                    or _ways(p, ((*FIELD, *CHANNEL), DRY), (ELSEWHERE,)) and not has_any(p.text, WANT)):
        return "short_water"
    found = next((k for k, ways in WORDS.items() if _ways(p, *ways)), None)
    if found == "sick" and has_any(p.text, FARMED) or found == "noisy" and has_any(p.text, CANNOT_HEAR):
        return None  # a sick crop is a question for the farm adviser; a bad line is not a bad pump
    return "short_water" if found is None and came and _tells_of_it(p) and not all_well(p) else found


def counted(w: dict, lang: str) -> i18n.Line:
    """What the meter says about the water the farmer paid for."""
    if not w["came_kattha"]:
        return i18n.say("counted_none", lang, when=i18n.when(w, get_state().day, lang))
    return i18n.say("counted_all" if w["came_kattha"] >= w["kattha"] else "counted_part", lang, done=w["came_kattha"], all=w["kattha"])


def reply(key: str, words: str, farmer_id: str, lang: str, who: i18n.Line, run: runtime.Run, ctx: ToolContext) -> i18n.Line:
    """Write it down first, then say so, and who rings."""
    water = tools.last_water(farmer_id) if key == "short_water" else None
    kind = KIND.get(key, "other") if key != "short_water" else "short_water" if water else "no_water"
    r = run.call("report_issue", {"farmer_id": farmer_id, "kind": kind, "note": words}, ctx)
    if key in ("sick", "wrong_number"):
        return i18n.say(key, lang, operator=who)
    line = i18n.say("written", lang, issue_id=r["issue_id"])
    if water:
        return line + " " + counted(water, lang) + " " + i18n.say("looks_at_field", lang, operator=who)
    first = {"danger": "keep_away", "crop_died": "sorry_crop", "abuse": "sorry_angry"}.get(key)
    return (i18n.say(first, lang) + " " if first else i18n.Line("", "")) + line + " " + i18n.say("operator_rings", lang, operator=who) + (
        " " + i18n.say("crop_lost", lang) if key == "crop_died" else "")
