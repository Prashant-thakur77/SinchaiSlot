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
    "करो करू करूं करीं करिए करिये कीजिए कीजिये करदो करदीजिए दो दीजिए दीजिये दीं दें दिअ दियौ दिऔ द कर कs क कय दीहीं लिख लो लिअ दिहीं दी लिखि लीजिए लिजिए करि देल जाउ जाए चलिए",
    "karo karu karoo karin kariye kijiye keejiye kardo kardijiye do dijiye dijie deejiye din dia diya diyau diau di da kar kr "
    "ka kay likh likho lo lijiye lijie kari dihin deehin dihi chaliye kariyau",
    "go proceed गो",
)
BOOK = _words("बुक", "book buk")
CANCEL = _words("रद्द कैंसल कैन्सल केंसल कैंसिल हटा हटाओ हटाउ", "cancel radd rad raddh hata hatao")

# "Tell them": a yes to "shall I ask the other pump?", and a word of a plain no ("no, tell them nothing").
TELL = _words("बोल बोलो बोलिए बोलू बता बताइए बताउ बताईं कह कहि कहिए कहियौ कहियनु दियनि दियनु दियौन भेज भेजो भेजिए बुला बुलाइए",
              "bol bolo boliye bata batao bataiye kah kahi kahiye kahiyau diyani diyanu bhej bhejo bhejiye bula bulaiye", "ask tell call send")
THEM = _words("उन्हें उनको उनका उनसे हुनका उसको उससे ओकरा उनका उनकरा हुनकासँ ओकरासँ", "unhe unko unka unse hunka usko usse okra unkara", "him her them")
# Whether to ask another pump is a question of its own. "Write it down", "give it", "book it" and "take it" are no answer to it:
# whoever says that wants solar water, or the waiting list. "Tell" alone may mean "tell me". So here a yes is a plain yes, the
# key, or "ask them".
ASK = _words("पूछ पूछो पूछिए पूछू पुछि पुछू पूछीं पूछि पुछियौन पुछियनु बोल बोलो बोलिए बोलू कह कहि कहिए कहियौ कहियनु बता भेज भेजो भेजिए बुला बुलाइए बुलाउ",
             "puch pucho puchh puchho puchhiye puchiye puchhu poochh poocho bol bolo boliye kah kahi kahiye kahiyau bata bhej bhejo bhejiye bula bulaiye bulao", "ask tell call send")
FOR_ME = _words("दो दीजिए दीजिये दीजिएगा दीं दें दिअ दियौ दिऔ दs दऽ द दिहीं दीहीं दियनि दियनु दियौन लीजिए लो लिअ लीं ली कर करो करू करीं", "do dijiye dijie deejiye din dia diya diyau diyani diyanu da lijiye lo li kar karo karu karin", "please")
THAT_PUMP = re.compile("(?<![\\w\u0900-\u097f])(" + _fold("दूसरे|दूसरा|दोसर|दूसर|dusre|dusra|doosre|dosar|dusar|the other|other|another") + ") (" + _fold("पंप|पम्प|pump") + ")(?![\\w\u0900-\u097f])")
THERE = _words("डीजल डीज़ल डीजले डीजलो", "diesel deejal dizal")
AROUND_ASK = _words("के का को कें केँ कs से सं सा ही वाला वाले वला बला पंप पम्प आप हमार हमर मेरे मेरा तैयार", "ke ka ko ken se sa san hi wala wale bala pump aap hamar hamra mera mere taiyar", "go ahead then to the kindly you can and his pump")

# The owner of the pump is named, or "the diesel", or "them": then a request is enough, in whatever words it stands ("yes son, ask
# Bhola, the field is cracking"). Asking binds nobody: the operator asks the owner, and the farmer keeps the place on the list.
# What makes it no yes is listed instead: a doubt, a condition, a question, another day, another price, solar water, somebody else.
REQUEST = _words("पूछ पुछ पूछि पुछि बोल बोलि बोला बुला बजा कह कहि कs बता भेज भेजि भेजवा भिजवा भेजबा पठा पठबा करवा करबा करा करि कर लगवा लगबा लगा मंगवा मंगबा मंगा बुलवा चलवा चलबा दिलवा दिला पटवा पटबा पटा बुक पक्का फाइनल तय बात गप खबर इत्तला फोन लिखि लिख",
                 "puch puchh pooch poochh puchi puchhi bol bula baja kah kahi bata bhej bhejwa bhijwa patha karwa karba kara kar kari lagwa lagba laga mangwa manga bulwa chalwa dilwa dila patwa patba pata book pakka final baat bat gap khabar phone")
_PLEASE = _words("दो दीजिए दीजिये दीजिएगा दिजिए दीं दें दिहीं दीहीं दिअ दिऔ दियौ दियनि दियनु दियौन दs द लो लीजिए लीजिये लिजिए लीं लिअ लिहीं करो करिए कीजिए करू करीं करिऔ करियौ",
                 "do dijiye dijie dijiyega deejiye di din dihin dia diya diau diyau diyani diyanu da lo li lijiye lijie lin lihin lia karo kariye kijiye karu karin kariyau")
_BETWEEN = _words("कर कs क के कें कय", "kar ka ke kay")
_ASKED = _words("पूछियौ पुछियौ पूछिहऽ लगाइए लगाउ लगाईं लगाओ पूछो पूछिए पूछिये पूछू पुछू पूछीं पुछियौन पुछियनु बोलो बोलिए बोलू बोलीं कहो कहिए कहियौ कहियनु कहीं भेजो भेजिए भेजू भेजीं बुलाओ बुलाइए बुलाउ बुलाईं बजाउ मंगवाइए मंगवाईं करवाइए करवाउ करवाईं कराउ लगवाइए लगवाईं पठाउ",
                "puchhiyau lagaiye lagao lagau pucho puchho puchhiye puchiye puchhu puchhin poochho bolo boliye bolu bolin kaho kahiye kahiyau kahin bhejo bhejiye bheju bhejin bulao bulaiye bulain bajau mangwaiye karwaiye karwau karwain karau", "ask tell call book send get hire arrange fetch phone go proceed contact bring")
NOT_YET = _words(
    # question, condition, "but", "first"
    "क्या क्यों कितना कितने कितनी कब कहां कौन किसका किस कैसे कैसा की कतेक कतबा कखन कहिया कतय कतs ककर किए कोना केतना कइसन काहे कवन अगर यदि जौं जों जदि बशर्ते लेकिन मगर मुदा बाकिर परंतु पहिले पहले पहिने तभी तब शर्त",
    "kya kyon kyu kitna kitne kab kahan kaun kiska kaise katek kakhan kahiya katay kakar kiye kona ketna kaise kahe agar yadi jaun lekin magar muda bakir pahile pahle pehle pahine tab",
    "if unless but when how much what why who which where whether first before until after then",
    # thinking it over, or somebody else decides
    "सोच सोचने सोचकर सोचब सोचे सोचि सोचै देखते देखता देखती देखेंगे देखूंगा देखब देखल देखि देखिहें विचार रुक रुको रुकिए रुकीं रुकू ठहर ठहरिए बताऊंगा बताऊंगी बताती बताता बताएंगे बताएब बताएम कहूंगा कहूंगी कहेंगे कहब कहबै कहेम पूछूंगा पूछूंगी पूछकर पूछके पूछना पूछने पूछब पूछबै लेना करना समझ बुझि मालिक घरबला घरवाला घरवाली पति पत्नी मरद शायद कदाचित",
    "soch sochne sochkar sochab soche sochi dekhte dekhenge dekhunga dekhab dekhi ruk ruko rukiye rukin thahar bataunga bataungi batayenge batab kahunga kahenge kahab puchhunga puchkar puchhkar puchhke puchna puchab lena samajh malik gharwala gharwali shayad",
    "think thinking thought see wait maybe perhaps consider decide later husband wife landlord owner might let",
    # another price or another way to pay
    "कम सस्ता सस्ते घटा महंगा ज्यादा जादा बेसी छूट मोलभाव उधार उधारी उधारे कर्ज बाद बिकला बिकने बिकेगा बिकी कटनी कटाई कटला कटने कटे आधा आधे अदहा किस्त महीना महीने नंबर नम्बर रेट दाम भाव पता बारे खाता हिसाब",
    "kam sasta saste ghata mahanga mehnga jyada zyada besi chhoot udhar udhaar udhari baad bikla bikne bikega katni kataai katla aadha adha kist mahina mahine number nambar rate daam bhav bare hisab",
    "less cheaper cheap discount reduce lower half credit loan instalment installment month months number rate price about details",
    # solar water, undoing, a quarrel, telling what happened
    "सोलर सोलरे सौर सूरज बंद बन्द हटा हटाओ रद्द कैंसल वापस लौटा दिया दिये दिए दी थी था थे गया गयी गई गेल गेलै गइल देलक देलकै देलस लिया कहा पूछा झूठ झूठे ठग ठगत चोर पुलिस थाना सुनि सुन सुना आगां आगे मरजी भगवान",
    "solar solor band hata radd cancel wapas lauta tha thi gaya gayi gel gelai gail delak delas liya kaha puchha jhooth thag chor police suni sun suna aage marji bhagwan",
    "solar sun stop back return did said told asked was were heard listen police cheat cheated instead rather other another else someone",
)
_OTHER_DAY = _words("कल काल्ह काल्हि परसों परसू परसो बिहान बिहाने", "kal kalhi parso parson bihan", "tomorrow tonight")
_SPEAK = _words("बोलो बोलिए बोलू बोलीं कहो कहिए कहू", "bolo boliye bolu bolin kaho kahiye kahu")  # "yes, speak" is no yes to the question
_WORK = _words("पंप पम्प पाइप खेत मशीन आ आउ आबथि", "pump pipe khet machine aa aabathi", "come field bring")
_TO = _words("से को सं के कें स", "se ko san ke ken sa")
_THEN = _words("तो त तs तं ता", "to ta")
_IN_CASE = _words("होखे होए होइ हो होगा होतै जाए जाएगा जेतै जाई करे करेगा करै करतै दे देगा देतै देई मिले मिलेगा भेटै आए आएगा आबै आई माने मानेगा रहे रहै छै है बा", "hokhe hoe ho hoga jaye jaaye jayega jetai kare karega karai de dega mile milega aaye aayega aabe mane rahe hai ba chhai")
_NO_OTHER_WAY = re.compile(_fold(r"(और |अउर |आर |आओर )?(कोई |कोनो |कवनो )?(दूसरा |दोसर )?(रास्ता|रस्ता|उपाय|चारा|साधन) (नहीं|नही|नै|नहि|नइखे|ना)( है| अछि| छै| बा)?|(और|अउर|आर) (क्या|का|की) (करें|करूं|करीं|करी|करब)")
                           + r"|\b(aur |aar )?(koi |kono |kavno )?(rasta|raasta|upay|chara) (nahi|nahin|nai|naikhe)( hai| chhai| ba)?\b|\baur kya kare(n|in)?\b|\bno (other|more) (way|choice|option)\b"
                           + r"|(देर|देरी|der|deri) (मत|नहीं|नही|नै|नहि|ना|mat|nahi|nai|na)( (करो|करू|करीं|कीजिए|karo|karu|karin))?|\b(don'?t|do not) (delay|wait)\b")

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


def _called(names: Iterable[str]) -> frozenset[str]:
    """How the owner's name is said: also "Bhola's", and with the endings of Maithili and Bhojpuri for "just him" and "of him"."""
    out: set[str] = set()
    for n in (_fold(x) for x in names):
        stem = n.removesuffix("ा")
        out |= {n, n + "s", n + "क", stem + "े", stem + "ेक", n + "वा", stem + "वा"}
    return frozenset(out) | (_words("जादव") if "यादव" in out else frozenset())


def _requested(words: list[str]) -> bool:
    """ "Ask them", "have it sent": a request, not the bare verb of a story."""
    for i, w in enumerate(words):
        if w in _ASKED:
            return True
        if w in REQUEST:
            k = i + 1 + (words[i + 1 : i + 2] != [] and words[i + 1] in _BETWEEN and words[i + 2 : i + 3] != [] and words[i + 2] in _PLEASE)
            if words[k : k + 1] and words[k] in _PLEASE:
                return True
    return False


def _them(words: list[str]) -> bool:
    """ "Tell them to bring the pipe": them and the request side by side, and about the work."""
    return any(w in _WORK for w in words) and any(w in THEM and (set(words[i + 1 : i + 3]) - _TO) & (REQUEST | _ASKED) or w in ("him", "them") and words[i - 1] in _ASKED for i, w in enumerate(words))


def _asks_the_other(text: str, names: Iterable[str], numbers: Iterable[int], others: Iterable[str]) -> str:
    """'yes', 'no' or 'unclear' to "shall I ask the owner of the other pump?". `names`: what that owner is called;
    `others`: the names of the other owners, who are not meant by it."""
    folded = _NO_OTHER_WAY.sub(" ", _NOT_A_NO.sub(" ", _fold(text)))
    without = THAT_PUMP.sub(" ", folded)
    words = re.findall(r"[\w\u0900-\u0963\u0966-\u097f]+", without)
    if not words:
        return "unclear"
    if len(words) > 1 and words[-1] in _TAIL_NA and words[-2] in FOR_ME | _PLEASE | _ASKED:
        words = words[:-1]  # "ask them, na": please do
    strong = any(w in STRONG for w in words) or all(w == "1" for w in words)
    if words == ["2"] or any(w in NO for w in words):
        return "unclear" if strong else "no"
    if "?" in text or "？" in text or words.count("ha") > 2:
        return "unclear"
    who = _called(names)
    there = any(w in THEM or w in who or w in THERE for w in words) or without != folded
    heard, at = _NUMBERS.read(words, skip=FOR_ME | _PLEASE | {"to"})
    rest = [w for i, w in enumerate(words) if i not in at]
    if heard - set(numbers) - {1}:
        return "unclear"  # "ask him to do it for 500"
    plain = all(w in STRONG | WEAK | SMALL | ASK | FOR_ME | THEM | who | AROUND_ASK | AROUND_NUMBER for w in rest)
    asks = any(w in ASK and (w not in _SPEAK or there) for w in words) and (strong or there or words[-1] in FOR_ME and words[-2:-1] not in (["बता"], ["bata"]))
    if plain and (asks or strong and (there or not any(w in _SPEAK for w in words))):
        return "yes"
    if any(w in _called(others) for w in words):
        return "unclear"
    named = any(w in who or w in THERE for w in words) or without != folded
    if not (named and _requested(words) or _them(words)):
        return "unclear"
    come = any(w in ("आ", "aa", "come") for w in words)  # "tell him to come tomorrow" is a yes, "ask him tomorrow" is not yet one
    if not come and any(w in _OTHER_DAY for w in words) or any(w in NOT_YET for w in words if w not in who):
        return "unclear"
    if any(w in _THEN and i and words[i - 1] in _IN_CASE for i, w in enumerate(words)):  # "if he does it ..., then"
        return "unclear"
    return "yes"


def consent(text: str, about: str = "book_slot", numbers: Iterable[int] = (), ends: Iterable[int] = (), names: Iterable[str] = (),
            others: Iterable[str] = ()) -> str:
    """'yes', 'no' or 'unclear' for the answer to a read-back.

    `about` is the action being confirmed, `numbers` the ones just read out to the farmer, `ends` those of them
    that are only the end of the time, `names` what the owner of another pump is called, and `others` the names of those who were not offered."""
    if about == "ask_seller":
        return _asks_the_other(text, names, numbers, others)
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
    act = {"book_slot": BOOK, "cancel_slot": CANCEL}.get(about, frozenset())
    command = any(w in act for w in words) or (len(words) > 1 and words[-1] in DO)
    strong = command or strong_word or all(w == "1" for w in words)
    if not strong and not any(w in WEAK for w in words):
        return "unclear"
    allowed = STRONG | WEAK | DO | act | SMALL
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
