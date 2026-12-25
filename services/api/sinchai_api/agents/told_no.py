"""The call after a no. The farmer has three ways left: the owner of another pump is asked (key 1), a part of the field is still
watered here in time (key 3), or the name stays on the waiting list (key 2). A yes to one of them is never taken for another: "write
my name down" is the waiting list, "give as much as you can" the part, and only a plain yes asks the other pump.

The words in Maithili and Bhojpuri must be reviewed by native speakers before field use (docs/decisions/0005-languages.md).
"""

from __future__ import annotations

import math

from .. import db
from ..state import get_state
from . import i18n
from .consent import plain_no
from .nlu import Parsed, has_any
from .questions import CALL_ME, DAY_WORDS, LATER, WATER, is_question

NAME = ("नाम", "नामो", "नंबर", "नम्बर", "नाँव", "naam", "nam", "name", "number", "nambar", "नोट", "note")
WRITE = ("लिख", "लिखि", "लिखो", "लिखू", "लिखीं", "लिखिए", "लिखल", "लिखा", "लीख", "रख", "रखि", "रखो", "रखू", "रखीं", "रखिए", "रखना", "रखले", "राख", "राखि", "राखू", "राखीं", "चढ़ा", "चढ़ाउ", "जोड़", "जोड़ि", "जोड़ो", "जोड़ू", "जोड़ीं", "डाल", "डालि", "डालो", "डालू", "डालीं", "दर्ज", "लगा", "लगाउ", "लगाए", "नोट", "note", "write", "put", "add", "keep", "take down", "likh", "rakh", "raakh", "chadha", "jod", "daal", "laga", "darj")
ON_LIST = ("सूची", "लिस्ट", "लाइन में", "लाइन मे", "कतार", "वेटिंग", "suchi", "soochi", "list", "waiting", "queue", "in line", "in the line", "line me", "line mein", "kataar")
RING = (*CALL_ME[0], "घंटी", "घण्टी", "रिंग", "खबर", "ख़बर", "बता", "बताउ", "बतइह", "इत्तला", "ghanti", "khabar", "bata", "ring", "tell me", "let me know", "inform")
SOLAR = ("सोलर", "सौर", "धूप वाला", "solar", "solor", "yours", "your pump")
ME = ("हमको", "हमरा", "हमरो", "हमहूँ", "हमें", "मुझे", "मुझको", "मेरा", "मेरी", "हमर", "हमार", "hamko", "hamra", "hamro", "mujhe", "mera", "hamar", "me", "my")
TURN = ("पारी", "बारी", "बेर आब", "मौका", "मोका", "मौक़ा", "कैंसिल", "कैंसल", "हट जाए", "हटि जाए", "हटे त", "हट जाई", "नंबर आ", "नम्बर आ", "अगली", "अगिला", "baari", "paari", "bari aa", "mauka", "moka", "cancel", "hat jaye", "agli", "agila", "number aa", "turn", "chance", "next slot")
STAY = ("भरोसे", "भरोसा", "रहने दो", "रहने दीजिए", "रहय दिअ", "रहे दीं", "में ही", "मे ही", "मे रह", "में रह", "ही लेंगे", "ही लूँ", "ही चाहिए", "bharose", "me hi", "mein hi", "rehne do", "rahne do", "hi lenge", "hi chahiye", "stay with", "stick with", "remain")
SOLAR_ONLY = ("सोलरे", "सोलरहि", "सौरे", "solare", "only solar", "solar only")
I_WAIT = ("अगोरब", "अगोरि", "अगोर ले", "अगोरत", "agorab", "agor le", "इंतजार", "इंतज़ार", "इन्तजार", "प्रतीक्षा", "बाट देख", "बाट ताक", "बाट जोह", "राह देख", "रुक ज", "रुकि ज", "रुके रह", "रुकल रह", "ठहर ज", "ठहरि ज", "wait", "intezar", "intzar", "intjar", "ruk ja", "ruk jaunga", "baat dekh", "raah dekh")
FREE_PLACE = ("जगह", "जगहि", "खाली", "ख़ाली", "जब होगा", "जब हो", "जब भी", "जखन", "जहिया", "जब", "jagah", "khali", "jab", "jakhan", "place", "free", "slot opens", "opens up", "comes up", "नंबर आ", "नम्बर आ", "पारी आ", "बारी आ", "number aa", "my turn", "turn comes", "कोई छोड़", "केओ छोड़", "कियो छोड़", "केहू छोड़", "कोई मना", "koi chhod", "someone leaves", "somebody leaves", "drops out", "cancels")
PLACE_COMES = ("जगह खाली", "जगह हो", "जगह मिल", "जगह बन", "जगह भेट", "जगह निकल", "खाली हो", "खाली भ", "कोई छोड़", "केओ छोड़", "कियो छोड़", "केहू छोड़", "jagah khali", "jagah ho", "jagah mil", "khali ho", "koi chhod", "place comes", "place becomes", "place is free", "pump is free", "gets free", "becomes free", "someone leaves", "someone cancels", "somebody cancels", "slot opens")
REFUSE = ("नहीं करा", "नहीं करवा", "नहीं लेना", "नहीं लेंगे", "नहीं लूँगा", "नहीं लूंगा", "नहीं लूँगी", "नहीं चाहिए", "नहीं बुलाना", "नहीं पूछ", "मत पूछ", "मत बोल", "मत बुला", "मत कर", "रहने दो", "रहने दीजिए", "रहने दें", "छोड़ दो", "छोड़ दीजिए", "छोड़िए", "छोड़ो", "रहय दिअ", "रहय दियौ", "रहऽ दिअ", "रहे दीं", "रहे द", "छोड़ि दिअ", "छोड़ि दियौ", "छोड़ू", "छोड़ दीं", "छोड़ीं", "नै लेब", "नहि लेब", "नै चाही", "नहि चाही", "नै करा", "नै पूछू", "नै पुछू", "नै बजाउ", "ना लेब", "ना चाहीं", "ना करवा", "ना करा", "ना पूछीं", "ना बोलाईं", "नइखे चाहीं", "nahi karana", "nahi karwana", "nahi lena", "nahi lenge", "nahi chahiye", "mat puch", "rehne do", "rahne do", "chhod do", "chhodo", "nai leb", "nai chahi", "na chahin", "na leb", "rahe di", "don't want", "dont want", "do not want", "don't need", "dont need", "no need", "not needed", "leave it", "don't ask", "do not ask", "forget it")
DIESEL = ("डीजल", "डीज़ल", "diesel", "deejal")
NOT_HIM = ("नहीं", "नही", "मत", "नै", "नहि", "नइ", "ना", "मना", "nahi", "nahin", "mat", "nai", "na", "mana", "not", "don't", "dont", "no", "never")
QUARREL = ("झगड़ा", "झगरा", "लड़ाई", "लड़ाय", "लड़ल", "झंझट", "दुश्मनी", "खटपट", "अनबन", "मुकदमा", "मुक़दमा", "कोर्ट", "डुबो", "डुबा", "डुबै", "खराब कर", "बर्बाद कर", "धोखा", "देर से आ", "mukadma", "court case", "dhokha", "dubo", "ruined", "flooded", "comes late", "always late", "मुँह नहीं देख", "मुँह नै देख", "मुँह ना देख", "बोलचाल", "बोल-चाल", "बातचीत बंद", "बात नहीं कर", "बात नहीं हो", "बात नै", "बात ना हो", "पटरी नहीं", "नहीं पटती", "नहीं पटता",
           "नहीं बनती", "नै बनै", "नै पटै", "ना पटे", "ना बने", "jhagda", "jhagra", "ladai", "dushmani", "khatpat", "bolchal", "nahi banti", "nahi patti", "quarrel", "fight", "fought", "enemy", "not on talking", "don't talk", "do not talk", "not talk", "bad terms", "dispute", "cheated", "ठग", "बेईमान", "बेइमान", "beiman")
NOT_THIS_ONE = ("उससे नहीं", "उसका नहीं", "उसको नहीं", "उसे नहीं", "उनसे नहीं", "उनका नहीं", "ओकरा सँ नै", "ओकरासँ नै", "ओकर नै", "ओकर नहि", "हुनका सँ नै", "हुनकासँ नै", "ओकरा से ना", "ओकर ना", "उनका से ना", "उनकरा से ना", "us se nahi", "usse nahi", "uska nahi", "unse nahi", "okra se na", "okra sa nai",
                "not him", "not his", "not from him", "not that one", "not that fellow", "not this one")
SOMEONE_ELSE = ("ककरो लग", "केकरो लगे", "किसी के पास और", "दोसर पंप", "दूसर पंप", "दूसरे पंप", "दूसरा पंप", "dosar pump", "dusar pump", "dusra pump", "dusre pump", "kakro lag", "औरों", "और लोग", "बाकी लोग", "अउर आदमी", "अउर केहू", "केहू अउर", "अउर कोई", "अउर के", "कवनो अउर", "अउर कवनो", "आन लोक", "आन आदमी", "दूसरे से", "दूसरा दिला", "तीसरा", "तीसरे", "तेसर", "ककर ककर", "ककर-ककर", "केकर केकर", "केकर-केकर", "किस किस", "किस-किस", "किसका पंप", "किसके पास", "ककर पंप", "ककरा लग", "केकर पंप", "केकरा लगे", "छोड़ के", "छोड़कर", "छोड़ि क", "के अलावा", "auron", "aur log", "teesra", "tisra", "kiska pump", "kiske paas", "kakar pump", "kekar pump", "chhod ke", "chhodkar", "ke alawa", "third pump", "others", "the rest of them", "except him", "besides him", "apart from him", "कोई और", "और कोई", "किसी और", "और किसी", "कोनो आओर", "आओर कोनो", "आओर के", "दोसर कोनो", "कोनो दोसर", "कोनो आन", "आन कोनो", "दोसर के", "दोसर ककरो", "ककरो आओर", "ककरो आन", "केहू और", "और केहू", "कवनो और", "और कवनो", "कवनो दोसर", "दोसर कवनो", "दोसर केहू", "केहू दोसर", "दूसर केहू",
                "और कौन", "और किस", "कोई दूसरा", "दूसरा कोई", "किसी दूसरे", "दूसरे किसी", "दूसरा वाला", "दूसरे वाले", "दोसर बला", "दोसर वाला", "आओर कतेक", "और कितने पंप", "और पंप", "और भी पंप", "koi aur", "aur koi", "kisi aur", "aur kaun", "aur kon", "koi dusra", "koi doosra", "dusra koi", "kono dosar", "dosar kono", "dosar ke", "kehu aur", "kavno aur", "kehu dosar",
                "kavno dosar", "someone else", "somebody else", "anyone else", "anybody else", "any other", "another one", "other one", "who else", "other owner", "other person", "some other", "other pumps", "different pump", "different one", "cheaper one", "other fellow", "other man")
AS_MUCH = ("जितना हो सके", "जितना हो", "जितना भी", "जितना बन", "जितना दे सक", "जितना मिल", "जितनी", "जतबा", "जतेक भ", "जतेक भऽ", "जतेक हो", "जतेक द", "जेतना हो", "जेतना भी", "जेतना दे", "जेतना मिल", "उतना ही", "उतने", "ओतबे", "ओतने", "ओतनहि", "ओतबा", "ओतना", "ओतनो", "ततबे", "थोड़ा ही", "थोड़ा सही", "थोड़ा तो", "थोड़े", "थोड़बे", "थोड़बो", "थोरबे", "थोड़को", "कनिए", "कनियो", "कनेक", "तनिके", "तनिको", "तनी मनी",
           "कुछ तो", "कुछो", "किछु तँ", "किछुओ", "कुछ नहीं से", "वही दे", "वही कर", "वही सही", "ओहे", "उहे दे", "उहे कर", "सैह", "jitna ho", "jitna bhi", "jitna de", "jitna mil", "utna hi", "utna", "jatba", "otbe", "jetna", "otne", "thoda hi", "thoda sahi", "kuch to", "kuchh to", "wahi de", "whatever", "as much as", "that much", "that part", "at least", "the part", "even a little", "some water is better", "something is better", "those", "partial")
QUANTITY = (("जितना", "जितनी", "जितने", "जतबा", "जतबे", "जतबहि", "जतेक", "जतना", "जेतना", "जेतने", "जेतनो", "jitna", "jitni", "jatba", "jatbe", "jatek", "jetna", "jetne", "whatever", "as much", "how much ever", "however much"),
            ("हो", "भऽ", "भ'", "भ", "हेतै", "हेत", "होएत", "बन", "दे", "द'", "दऽ", "मिल", "भेट", "सक", "सके", "पाए", "पावे", "possible", "can", "ho", "de", "mil", "bhet", "bha", "hetai", "ban", "sak"))
JUST_THAT = ("जो हो सकता", "जो हो सके", "जो बन", "जे भऽ सक", "जे हो सक", "जे हो पाव", "जे भेट", "जे मिल", "jo ho sak", "jo ban", "je ho sak", "whatever little", "something is better", "better than nothing")
CAME = ("आया", "आयी", "आई", "आयल", "आएल", "आइल", "मिला", "भेटल", "मिलल", "गिरा", "aaya", "aayal", "aail", "mila", "bhetal", "milal", "came", "got", "reached")
WHAT_NOW = ("क्या करूँ", "क्या करूं", "क्या करें", "क्या करे", "क्या करना", "क्या उपाय", "क्या होगा", "कैसे बच", "का करीं", "का करी", "का करब", "का कइल", "का होई", "की करी", "की करब", "की करू", "की करबै", "की कएल", "की हेतै", "की होएत", "कोना बच", "कइसे बच", "कोई उपाय", "कोनो उपाय", "कवनो उपाय", "कोई रास्ता", "कोनो रस्ता", "कवनो रस्ता", "कोई चारा",
            "कहाँ से लाऊ", "कहाँ से पानी", "पानी कहाँ से", "पानी कहाँ", "कहाँ जाऊ", "कहाँ जाए", "कतऽ सँ", "कतय सँ", "कतएसँ", "कतयसँ", "कतऽसँ", "कतऽ जाउ", "कतय जाउ", "कहाँ जाईं", "कहाँ जाई", "केने जाईं", "कहँवा से", "किससे माँग", "ककरा सँ माँग", "केकरा से माँग",
            "kya karu", "kya karoon", "kya kare", "kya karein", "kya hoga", "ka kari", "ka karab", "ki kari", "ki karab", "ki karu", "koi upay", "koi rasta", "kahan se", "kaha se", "katay sa", "kahan jau", "kahan jaye", "kaise bach", "what should i do", "what do i do", "what shall i do", "what can i do", "what am i supposed", "what to do", "what now", "now what", "what will happen", "where do i get", "where should i", "where can i", "where will i", "where to get",
            "where else", "how will i save", "how do i save", "any way", "some way", "what other way", "what are my", "पानी कतऽ", "पानि कतय", "पानि कतऽ", "पानि कतए", "कतय भेट", "कतऽ भेट", "कतए भेट", "कहाँ मिल", "कहाँ भेट", "कहँवा मिल", "किधर मिल", "कहाँ से मिल", "कहाँ से आ", "kahan mil", "katay bhet", "kahan milega")
WAY_OUT = ("रास्ता", "रस्ता", "उपाय", "जोगाड़", "जुगाड़", "इंतजाम", "इंतज़ाम", "बंदोबस्त", "चारा", "साधन", "तरीका", "rasta", "raasta", "upay", "jogar", "jugaad", "jugad", "intezam", "intjam", "bandobast", "chara", "way out", "way left", "option", "choice", "solution")
HOW = ("कैसे", "कइसे", "कोना", "केना", "kaise", "kaisey", "kona", "kena", "how will", "how can", "how do", "how is", "how are")
ASKING_HOW = (*HOW, "कौन", "कोन", "कवन", "कौनो", "क्या", "की", "का", "बचा", "बचल", "बाँचल", "कोई", "कोनो", "कवनो", "kaun", "kon", "kaunsa", "kya", "bacha", "bachal", "koi", "kono", "what", "which", "any", "is there")
GETS_WATER = ("पानी", "पानि", "भेटत", "भेटतै", "मिलेगा", "मिली", "पटत", "पटतै", "पटेगा", "पटी", "बचेगा", "बचेगी", "बचत", "बची", "सींच", "पटाउ", "पटाएँ", "पटाईं", "pani", "paani", "bhetat", "milega", "patat", "patega", "bachega", "bachat", "sinch", "water", "save the crop", "save my")
FAR = ("कोन ठाम", "कौन जगह", "कवना जगह", "किधर", "कहाँ रख", "कहाँ लग", "kon tham", "kaun jagah", "kidhar", "kahan rakh", "kahan lag", "door to nahi", "लगमे", "लग मे", "लगे बा", "लगे है", "पास है कि", "नियरे", "नगीच", "कवना ओर", "कौन ओर", "कोन दिस", "कोन दिश", "कहाँ पड़ता", "lagme", "lag me", "niyare", "nagich", "kaune or", "kavna or", "kon dis", "lage ba", "exactly is", "near the", "near my", "nearby his", "close to", "कितनी दूर", "कितना दूर", "दूर है", "दूर पड़", "दूर हो", "नजदीक", "नज़दीक", "पास में है", "कहाँ है", "कहाँ पर है", "कहाँ पड़", "किस तरफ", "किस टोल", "किधर है", "किधर पड़", "कतेक दूर", "कतबा दूर", "दूर अछि", "दूर छै", "कतय अछि", "कतय छै", "कतऽ छै", "कतऽ अछि", "कतए छै", "कोन टोल", "केतना दूर", "दूर बा", "कहाँ बा", "कहँवा बा", "केने बा", "कवना टोल", "कौना टोल",
       "kitni door", "kitna door", "kitni dur", "kitna dur", "katek door", "katek dur", "ketna door", "ketna dur", "kahan hai", "kahan par hai", "kidhar hai", "kahan ba", "katay chhai", "kis taraf", "how far", "how close", "how near", "which side", "which tola", "where is", "where's", "far from", "is it near", "too far", "distance")
NOT_NOW = ("अभी", "अबहीं", "एखन", "अखन", "नहीं", "नै", "नहि", "नइखे", "abhi", "nahi", "nai", "naikhe", "now", "no", "not", "don't")
WARM = 4  # words: a longer sentence that only holds "wait" is about something else

# A topic of questions.py that sounds like it, and which the way out answers better.
INSTEAD_OF = {"wait": ("too_late", "why_not_me", "dearer", "no_place_price"), "other": ("dearer", "no_place_price", "why_not_me"), "seller": ("dearer", "no_place_price", "why_not_me", "too_late"), "what_now": ("why_not_me", "too_late"),
              "no": ("dearer", "no_place_price"), "part": ("why_not_me", "too_late", "no_place_price")}
SOLD = ("पानी", "पानि", "पंप", "पाइप", "pani", "paani", "water", "pump", "pipe")

KEYS = ("1", "2", "3")


def left_out_plot(s, st, farmer_id: str) -> db.Plot | None:
    """The field of this farmer that heard a no and still waits."""
    return next((p for p in s.query(db.Plot).filter(db.Plot.farmer_id == farmer_id).order_by(db.Plot.need_m3.desc()) if p.id in st.no_place), None)


def names(seller: str) -> tuple[str, ...]:
    """How people call the owner of a pump: the first name or the last, in both scripts."""
    return tuple(w for part in seller.split() for w in (part.lower(), i18n.PEOPLE.get(part, part)))


def named(p: Parsed, sellers: list[dict], offered: str | None = None) -> dict | None:
    """The owner whose name is said. A first name counts before a last name that two of them may share; "not Bhola, Dilip" and
    "is Dilip nearer than Bhola?" are about the one who was not named by us."""
    for k in (0, 1):
        hit = [x for x in sellers if len(x["name"].split()) > k and has_any(p.text, names(x["name"].split()[k]))]
        hit = [x for x in hit if x["seller_id"] != offered] if len(hit) > 1 else hit
        if len(hit) == 1:
            return hit[0]
    return None


def _which_way(p: Parsed) -> bool:
    """ "What way is left?", "how will the field get water in so few days?", in whatever words."""
    if has_any(p.text, (*SOLAR_ONLY, "घंटा", "ghanta", "hour")):
        return False
    return _all(p, WAY_OUT, ASKING_HOW) or _all(p, HOW, GETS_WATER)


def _all(p: Parsed, *groups: tuple[str, ...]) -> bool:
    return all(has_any(p.text, g) for g in groups)


def _rather_solar(p: Parsed) -> bool:
    """ "Give me the turn of whoever cancels", "I stay with solar". "Solar is good, start it" is somebody who did not hear the no."""
    if has_any(p.text, SOLAR) and has_any(p.text, (*TURN, *STAY)) or has_any(p.text, TURN) and has_any(p.text, ME):
        return True
    return has_any(p.text, SOLAR_ONLY) and p.kattha is None and not has_any(p.text, ("कट्ठा", "kattha", "katha"))


def wants_list(p: Parsed) -> bool:
    """ "Write my name down", "keep me on the list", "phone me when there is place", "I will wait"."""
    if is_question(p) and not _all(p, NAME, WRITE):
        return False
    waits = has_any(p.text, I_WAIT) and not has_any(p.text, DAY_WORDS)
    return (_all(p, NAME, WRITE) or has_any(p.text, ON_LIST) or _all(p, *CALL_ME) or _all(p, RING, FREE_PLACE) or _all(p, PLACE_COMES, (*ME, *SOLAR)) or waits or _rather_solar(p)
            or _all(p, WRITE, ME) and not has_any(p.text, SOLD) and p.kattha is None)


def meant(p: Parsed, offered: str | None, sellers: list[dict], part: int) -> str | None:
    """What a farmer who heard a no is talking about, when it is one of the ways out. None: something else, or a plain yes or no.
    `offered`: the owner whose pump was just named."""
    t = p.text.strip()
    if t == "3":
        return "part" if part else None
    if wants_list(p):
        return "wait"
    here = next((x for x in sellers if x["seller_id"] == offered), None)
    said = named(p, sellers, offered)
    if has_any(p.text, FAR) and (said or not has_any(p.text, WATER) or has_any(p.text, ("पंप", "पम्प", "pump"))):
        return "far"
    if said is not None and said is not here:
        return "seller"
    if has_any(p.text, QUARREL) or has_any(p.text, NOT_THIS_ONE) or has_any(p.text, SOMEONE_ELSE):
        return "other"
    as_much = has_any(p.text, AS_MUCH) or has_any(p.text, JUST_THAT) or _all(p, *QUANTITY)
    if part and (p.kattha is not None and round(p.kattha) <= part or p.share is None and p.kattha is None and as_much and not has_any(p.text, (*CAME, *REFUSE)) and (not is_question(p) or has_any(p.text, ("whatever",)))):
        return "part"
    if has_any(p.text, WHAT_NOW) or _which_way(p):
        return "what_now"
    if not is_question(p) and not has_any(p.text, SOLAR) and "harvest" not in p.all_intents and (has_any(p.text, REFUSE) and said is None or (said or has_any(p.text, DIESEL)) and has_any(p.text, (*REFUSE, *NOT_HIM))):
        return "no"
    return None


def not_that_one(p: Parsed) -> bool:
    return has_any(p.text, QUARREL) or has_any(p.text, NOT_THIS_ONE)


def chosen(p: Parsed, sellers: list[dict]) -> dict | None:
    """The pump that was picked from the list that was just read out: by its key, or by the owner's name and nothing against it."""
    t = p.text.strip()
    if t in KEYS and int(t) <= len(sellers):
        return sellers[int(t) - 1]
    if is_question(p) or not_that_one(p) or wants_list(p) or "no" in p.all_intents:
        return None
    return named(p, sellers)


def nobody(p: Parsed) -> bool:
    """None of the pumps on the list."""
    t = p.text.strip()
    return t == "0" or t != "2" and plain_no(p.text)


def all_sellers() -> list[dict]:
    with db.session() as s:
        return [{"seller_id": x.id, "name": x.display_name.split(" (")[0]} for x in s.query(db.Seller).filter(db.Seller.available.is_(True))]


def metres(plot: db.Plot, seller: db.Seller) -> int:
    east = (seller.lon - plot.lon) * 111_320 * math.cos(math.radians(plot.lat))
    return max(int(round(math.hypot(east, (seller.lat - plot.lat) * 111_320), -1)), 10)


def distance(m: int, lang: str) -> i18n.Line:
    """As people say it: metres up to a kilometre, then kilometres."""
    if m < 1000:
        return i18n.Line({"hi": f"{m} मीटर", "mai": f"{m} मीटर", "bho": f"{m} मीटर"}.get(lang, f"{m} m"), f"{m} m")
    km = f"{m / 1000:.1f}".removesuffix(".0")
    return i18n.Line({"hi": f"{km} किलोमीटर", "mai": f"{km} किलोमीटर", "bho": f"{km} किलोमीटर"}.get(lang, f"{km} km"), f"{km} km")


def far(farmer_id: str, seller_id: str, lang: str) -> i18n.Line:
    with db.session() as s:
        plot, x = left_out_plot(s, get_state(), farmer_id) or s.query(db.Plot).filter(db.Plot.farmer_id == farmer_id).first(), s.get(db.Seller, seller_id)
        return i18n.say("far", lang, seller=i18n.person(x.display_name.split(" (")[0], lang), far=distance(metres(plot, x), lang))


def one(x: dict, lang: str) -> dict:
    """What is read out about one other pump."""
    return {"seller": i18n.person(x["name"], lang), "hours": i18n.hours(x["hours"], x["days"], lang), "price": x["price_rs"]}


def listed(sellers: list[dict], lang: str) -> i18n.Line:
    """Up to three other pumps, each with its key."""
    out = i18n.say("others", lang)
    for key, x in zip(KEYS, sellers, strict=False):
        out = out + " " + i18n.say("others_one", lang, n=key, **one(x, lang))
    return out + " " + i18n.say("others_none", lang)


def later_words(p: Parsed) -> bool:
    """ "Tomorrow?", "in two days"."""
    return p.other_day or has_any(p.text, LATER)
