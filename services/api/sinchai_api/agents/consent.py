"""Did the farmer say yes? The only gate between an offer and a booking, a cancellation or a debt.

The rule is a closed vocabulary, not a keyword search: an answer counts as yes only when it holds a
yes-word (or "do it") and every other word is a known harmless one. One unknown word, a "no", a
question, a condition, another day or another amount makes it unclear, and Saathi asks again. So
"theek hai, book kar do" books, while "theek hai, kal dekhte hain" and "is the water salty" cannot.
A farmer may repeat the time or price just read out; any other number is not a yes.

Missing a yes costs the farmer one more key press. Inventing one costs them money.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from .number_words import NumberWords

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# Speech-to-text and keyboards disagree on these marks, so they are folded before matching.
_FOLD = str.maketrans({"ँ": "ं", "़": None, "\u200d": None, "\u200c": None, "'": None, "’": None, "ऽ": None})


def _fold(text: str) -> str:
    return unicodedata.normalize("NFD", text).translate(_FOLD).lower().translate(_DIGITS)


def _words(*lines: str) -> frozenset[str]:
    return frozenset(w for line in lines for w in _fold(line).split())


# A plain yes, whatever harmless words surround it.
STRONG = _words(
    "हाँ हां हँ हं हाँजी जरूर अवश्य बिल्कुल बिलकुल मंजूर पक्का यस कन्फर्म कंफर्म",
    "haan han haa hanh haanji hanji hn zaroor jarur jaroor bilkul manzoor manjoor manjur pakka",
    "yes yess yeah yep yup ya sure done correct confirm confirmed definitely absolutely agree agreed",
)
# "OK": a yes on its own, but also what people say while they think or say goodbye.
WEAK = _words("जी ठीक ठिक बेस हा ओके", "ठीके नीक", "ji jee ha theek thik theeke thike thek teek tik bes nik neek", "ok okay okey fine alright good")
# "Do it": a command is a yes when it answers "shall I book it?".
DO = _words(
    "करो करू करूं करीं करिए करिये कीजिए कीजिये करदो करदीजिए दो दीजिए दीजिये दीं दिअ दियौ दिऔ द कर कs क कय दीहीं लिख लो लिअ दिहीं दी लिखि लीजिए लिजिए करि देल जाउ जाए चलिए",
    "karo karu karoo karin kariye kijiye keejiye kardo kardijiye do dijiye dijie deejiye din dia diya diyau diau di da kar kr "
    "ka kay likh likho lo lijiye lijie kari dihin deehin dihi chaliye kariyau",
    "go proceed गो",
)
BOOK = _words("बुक", "book buk")
CANCEL = _words("रद्द कैंसल कैन्सल केंसल कैंसिल हटा हटाओ हटाउ", "cancel radd rad raddh hata hatao")

# "Tell them": a yes to "shall I ask the other pump?".
TELL = _words("बोल बोलो बोलिए बोलू बता बताइए बताउ बताईं कह कहि कहिए कहियौ कहियनु दियनि दियनु दियौन भेज भेजो भेजिए बुला बुलाइए",
              "bol bolo boliye bata batao bataiye kah kahi kahiye kahiyau diyani diyanu bhej bhejo bhejiye bula bulaiye", "ask tell call send")
THEM = _words("उन्हें उनको उनका उनसे हुनका उसको ओकरा", "unhe unko unka unse hunka usko okra", "him her them")

# Words that carry no decision of their own.
SMALL = _words(
    "भाई भैया भइया भाय बाबू साहब साहेब सर मैडम दीदी जी यौ हौ हो है हइ अछि अइ बा बाटे छै तो त ही ई ये यह इसे एकरा अच्छा बढ़िया सही यही इहे इएह एही बड्ड बहुत सब सभ अरे जल्दी एखने अभी बहिनी बहिन अं हम्म",
    "bhai bhaiya bhaia bhaiyya babu sahab saheb sir madam didi yau hau ho hai h achhi achi aichh ba baate to ta hi ye yeh yah "
    "yahi yehi ihe eha ehi bahut badd sab sabh are arre jaldi abhi ekhne bahini bahin e umm um hmm "
    "ise ekra accha acha achha badhiya badhiyan sahi",
    "it that is and kindly very same only just now quickly fast ji madam please plese pls plz इट प्लीज अहेड",
)
# Harmless next to a plain yes, but not next to a mere "OK" ("paani theek hai", "ok thank you").
TOPIC = _words(
    "के लिए लेल खातिर का को में मे पर से वाला वला पानी पानि सोलर पंप स्लॉट समय टाइम बुकिंग कृपया कृपा कए करके धन्यवाद शुक्रिया आज दाम रेट",
    "ke liye lel khatir ka ko mein me pe par pani paani solar pump slot time booking kripya kripa karke dhanyavad dhanyavaad dhanyawad dhanyabad shukriya aaj aai aaju "
    "rate",
    "the this a for ahead slot water thanks thank you i am with today in at of timing rate",
)
# "Yes, my booking is there" states a fact; "yes, book it for me" decides.
MINE = _words("मेरा मेरे मेरी मुझे हमर हमरा हमार नाम चाहिए चाही चाहीं",
              "mera mere meri mujhe hamar hamra hamaar naam chahiye chahi chahin", "my me")
ACCEPT = _words("मंजूर manzoor manjoor manjur agree agreed")
# Only with a number that was read out in the offer.
AROUND_NUMBER = _words("बजे बाला वाला वला से सं तक धरि ले रुपये रुपया रुपए रुपिया टाका टका घन मीटर दोपहर",
                       "कट्ठा कट्ठे kattha katha kathha घंटा घंटे ghanta ghante",
                       "baje bala wala wale se sa san tak dhari le rupaye rupaya rupiya rupya rs taka ghan meter dopahar "
                       "duphariya", "to till until o clock oclock am pm rupees cubic metre metres meters by past")

NO = _words(
    "नहीं नही नहि ना न नै नइ नइखे मत रहने छोड़ो छोड़िए छोड़ू छोड़ीं छोड़",
    "nahi nahin nahee nhi nai naikhe nay na naa no nope not never mat rehne rahne rahe chhodo chodo chhoro chhod dont wont "
    "cannot cant didnt",
)
# What else people say when all they say is no: "I need no water today", "no, not now, thank you".
NO_TALK = _words(
    "जरूरत दरकार काम काज लगेगा लगाना लगवाना लेना लेंगे लेब लूंगा लूंगी करना करवाना देना दबाया दिया अब अखन एखन एहन फिर फेर बाद रहे रहय देत दे दऽ दs बा नइखीं हम मैं हमें हमको मुझको इसकी एकर कोई कोनो कवनो कुछ किछु मन इच्छा",
    "jarurat zarurat darkar kaam kaaj lagega lagana lena lenge leb lunga lungi karna karwana dena ab akhan ekhan phir fir baad hum ham main mai hame hamko mujhko iski ekar koi kono kavno kuch kichu man",
    "want need take have interested leave drop skip today now later any anything we us don",
)
_TAIL_NA = _words("ना न na naa")  # "kar do na": please do it
# "No problem", "don't delay": a negative word that does not refuse.
_NOT_A_NO = re.compile(_fold(
    r"(कोई|कोनो|कवनो) (दिक्कत|परेशानी|बात) (नहीं|नही|नै|नइखे|ना)|देर (मत|नहीं|ना) (करो|करू|करीं|कीजिए)"
    r"|\b(koi|kono|kavno|kawno) (dikkat|pareshani|baat) (nahi|nahin|nai|naikhe|na)\b|\bder (mat|na) (karo|karu|kariye)\b"
    r"|\bno (problem|issue|issues|worries)\b"))

_NUMBERS = NumberWords(_fold)


def offer_numbers(offer: dict) -> frozenset[int]:
    """The numbers Saathi read out: start and end time (12 and 24 hour clock), price, kattha and hours."""
    out: set[int] = set()
    for key in ("window_start", "window_end"):
        if offer.get(key):
            h, m = int(str(offer[key])[:2]), int(str(offer[key])[3:5])
            out |= {h, (h - 1) % 12 + 1, m}
    out |= {int(round(float(offer[k]))) for k in ("price_rs", "need_m3", "expected_m3_p50", "kattha", "today_kattha", "rest_kattha", "hours")
            if offer.get(k)}
    return frozenset(out)


def end_hours(offer: dict) -> frozenset[int]:
    """Hours that are only the end of the offered time. "Yes, at 5" to an offer of 10:30 to 5 wants another time."""
    if not offer.get("window_end"):
        return frozenset()
    h = int(str(offer["window_end"])[:2])
    return frozenset({h, (h - 1) % 12 + 1}) - offer_numbers({**offer, "window_end": None})


def consent(text: str, about: str = "book_slot", numbers: Iterable[int] = (), ends: Iterable[int] = ()) -> str:
    """'yes', 'no' or 'unclear' for the answer to a read-back.

    `about` is the action being confirmed, `numbers` the ones just read out to the farmer and `ends` those of them
    that are only the end of the time."""
    folded = _NOT_A_NO.sub(" ", _fold(text))
    words = re.findall(r"[\w\u0900-\u0963\u0966-\u097f]+", folded)
    if not words:
        return "unclear"
    if len(words) > 2 and words[-1] in _TAIL_NA and words[-2] in DO:
        words = words[:-1]
    strong_word = any(w in STRONG for w in words)
    if words == ["2"] or any(w in NO for w in words):
        return "unclear" if strong_word else "no"  # "yes ... no" in one breath is neither
    if "?" in text or "？" in text or words.count("ha") > 2:  # "ha ha ha" may be laughing
        return "unclear"
    act = {"book_slot": BOOK, "book_seller": BOOK | TELL, "cancel_slot": CANCEL}.get(about, frozenset())
    command = any(w in act for w in words) or (len(words) > 1 and words[-1] in DO)
    strong = command or strong_word or all(w == "1" for w in words)
    if not strong and not any(w in WEAK for w in words):
        return "unclear"
    allowed = STRONG | WEAK | DO | act | SMALL | (THEM if about == "book_seller" else frozenset())
    if strong:
        allowed |= TOPIC
    if command or any(w in ACCEPT for w in words):
        allowed |= MINE
    heard, at = _NUMBERS.read(words, skip=DO)
    if heard and not all(w == "1" for w in words):
        if heard <= set(numbers) and strong and not heard <= set(ends):
            allowed |= AROUND_NUMBER | {words[i] for i in at}
        elif heard == {1} and "1" in words and not any(w in AROUND_NUMBER for w in words):
            allowed |= {"1"}  # "haan, 1": the key, not one o'clock
    return "yes" if all(w in allowed or w == "1" and len(set(words)) == 1 for w in words) else "unclear"


def plain_no(text: str) -> bool:
    """A no and nothing else: it starts or ends with the no, or holds no word that we do not know. "The water did not all
    reach my field" also holds a "not", but it says something else."""
    words = re.findall(r"[\w\u0900-\u0963\u0966-\u097f]+", _fold(text))
    if not any(w in NO for w in words):
        return words == ["2"]
    known = NO | WEAK | DO | BOOK | TELL | THEM | SMALL | TOPIC | MINE | CANCEL | NO_TALK
    return words[0] in NO and words[1:2] != ["water"] or all(w in known for w in words)
