"""The questions farmers ask before they trust a new pump: why pay first, what is an hour, why not me, why dearer than
the neighbour, why not an electric pump, who took extra money. Each has one short true answer; an open offer stays open behind it.

The words in Maithili and Bhojpuri must be reviewed by native speakers before field use (docs/decisions/0005-languages.md).
"""

from __future__ import annotations

import re

from sinchai_schemas import constants as C

from .. import db, promise_live
from ..state import get_state
from ..tools import ToolContext
from . import i18n, runtime
from .nlu import DEVA, DEVANAGARI_DIGITS, Parsed, has_any

# Every topic is a list of ways to ask it. One way is heard when each of its groups has a word in the sentence. The words are
# stems: endings that grow onto them ("रातिमे", "अलगसँ") are heard as well.
WHY = ("क्यों", "क्यूँ", "किएक", "किए", "काहे", "कैसे", "कइसे", "कोना", "की कारण", "किस हिसाब", "कवना हिसाब", "कौन हिसाब", "why", "kyon", "kyun", "kyu", "kiek", "kiyek", "kahe", "kaise", "how come", "kis hisab")
ASKING = (*WHY, "?", "can a", "क्या", "का बा", "सकता", "सकती", "सकैत", "सकेला", "मिली का", "भेटत", "कितना", "कतेक", "केतना", "how", "can you", "can i", "can we", "can it", "what", "who", "which", "should i",
          "will you", "will it", "will the", "is it", "possible", "whom", "कहाँ", "किधर", "केकरा", "किनका", "ककरा", "के लवट", "के घुरा", "नइखे का", "ना का", "का करीं", "का कइल", "की करी", "क्या करूँ", "क्या करें", "kahan", "kidhar", "kekra", "ka kari", "kya karu", "kya kare", "kya", "kitna", "katek", "ketna", "hoyat ki", "bhetat ki")
MONEY = ("पैसा", "पैसे", "पइसा", "पाइ", "टाका", "टका", "रुपया", "रुपये", "रुपिया", "पेमेंट", "paisa", "paise", "rupaya", "rupaye", "rupya", "money", "pay", "payment", "rupee")
WATER = ("पानी", "पानि", "पटवन", "पटौनी", "पंप", "पम्प", "pani", "paani", "pain", "water", "pump")
FIRST = ("पहले", "पहिने", "पहिले", "पहिनहि", "पहिलहीं", "पहिलही", "पहलेही", "अगाउ", "अगते", "अग्रिम", "एडवांस", "एडवान्स", "pahle", "pehle", "pahine", "pahile", "first", "advance", "before", "money now")
AFTER = ("तब नू", "तब ने", "तब न", "तखन ने", "तखने", "बाद में", "बादे", "के बाद", "क बाद", "after", "baad")
BACK = ("वापस", "वापिस", "लौटा", "लौटेगा", "लवटा", "लवटी", "घुरत", "घुरि", "फिरता", "घुरा", "घुमा", "डूब", "किसको पकड़", "wapas", "vapas", "wapis", "vapis", "return", "refund", "back", "lauta", "lavta", "lawta", "doob")
WHERE = ("किधर", "कहाँ जा", "कतऽ जा", "कतय जा", "केने जा", "केहर जा", "का होई", "क्या होगा", "की हेतै", "की होएत", "kidhar", "kahan ja", "kya hoga", "where will", "where does", "what happens")
UNSEEN = ("बिना", "बगैर", "बिनु", "bina", "without")
HOUR = ("घंटा", "घंटे", "घंटाक", "घण्टा", "ghanta", "ghante", "hour", "hours", "कितनी देर", "कतेक देर", "केतना देर", "कतेक काल", "कतेक समय", "टाइम कितना", "कितना टाइम",
        "कितना समय", "केतना टाइम", "kitni der", "kitna time", "how long")
HOW_MUCH = ("कितना", "कितने", "कितनी", "कतेक", "केतना", "कै घंटा", "कय घंटा", "दाम", "रेट", "भाव", "के हिसाब", "क हिसाब", "क्या पड़", "का पड़", "की पड़", "kitna", "kitne", "kitni", "katek", "ketna", "bhav", "ke hisab", "rate", "how much", "how many", "price", "how long")
COSTLY = ("महँगा", "महंगा", "महँग", "महंग", "सस्ता", "सस्त", "सस्ते", "mahanga", "mehnga", "mahang", "sasta", "saste", "dearer", "expensive", "costly", "cheaper", "cheap")
LOWER = ("कम में", "कम दाम", "कम रेट", "कम पैसा", "कम पइसा", "कम खर्च", "कम मे", "कमे में", "कमे मे", "कमहि", "आधे दाम", "आधा दाम", "kam me", "kam mein", "kam daam", "kam rate", "aadhe daam", "less", "half the price", "low rate", "low price", "पचासे", "एतना ना ले", "एतेक कहाँ")
LESS = (*LOWER, "only")
HIGH = ("ऊँच", "ऊंच", "ऊँचा", "तेज", "so high", "too high", "very high", "itna tej")
MORE = ("ज़्यादा", "ज्यादा", "बेसी", "जादे", "जादा", "zyada", "jyada", "besi", "jade", "more", "इतना")
OTHERS = ("पड़ोसी", "पड़ोसिया", "पड़ोसिया", "बगल वाला", "बगल बला", "बगल के", "बगल मे", "दूसरा", "दूसरे", "दोसर", "दूसर", "आओर", "डीजलो", "बोरिंग", "padosi", "dosar", "doosra", "dusra", "neighbour", "neighbor",
          "other pump", "other side", "others", "another")
CHARGE = ("रेट", "दाम", "रुपय", "सौ", "लेत बानी", "लेते", "ले रहे", "rate", "charg", "taking", "price")
YOU = ("आप", "अहाँ", "रउआ", "रउरा", "राउर", "तुम", "you", "aap", "ahan", "rauwa")
WORKER = ("पंप वाला", "पंप वाले", "पंप बला", "पंप पर जे", "पंप पर जो", "पंप परक", "pump wala", "pump wale", "pump bala", "ऑपरेटर", "आपरेटर", "चलावे वाला", "चलबए बला", "चलाबए बला", "चलाने वाला", "जो लड़का", "ऊ आदमी", "दीदी", "मिस्त्री", "सौर मित्र", "operator", "pump boy", "pump man",
          "saur mitra", "driver", "didi", "chalane wala", "मोटर वाला", "मोटर बला", "मशीन वाला", "मशीन बला", "motor wala", "motor bala", "motor man")
ON_TOP = ("अलग से", "अलगा से", "अलगे से", "अलगसँ", "से उपर", "से ऊपर", "सँ ऊपर", "सँ उपर", "फाजिल", "se upar", "ऊपर से", "ऊपरसँ", "उपर से", "एक्स्ट्रा", "घूस", "चाय पानी", "चाय-पानी", "चाह-पानि", "चाह पानि", "extra", "bribe", "in hand", "alag se", "upar se")
ASKS = ("मांग", "माँग", "मँगै", "मँगल", "मंगै", "माँगी", "ले रह", "लेत", "लिया", "लेलक", "लेलस", "लिहलस", "कहैत", "बोलता", "कहता", "mang", "maang", "asking", "asks", "asked", "took", "takes", "wants",
        "le rah", "bolta", "le liya", "ऐंठे", "ऐंठल", "ऐंठि", "वसूल", "ainth", "vasool", "wasool")
SAYS = ("बोल रह", "कह रह", "bol rah", "kah rah", "बोलेगा", "बोले", "कहे", "कहत", "कहि", "कहै", "says", "say", "tells", "bole", "kahe")
GIVE = ("दें", "दूँ", "दूं", "देब", "दीं", "दी", "give", "pay", "dun", "den", "deb")
ME = ("मुझे", "मुझको", "मेरा", "मेरी", "मेरे", "हमको", "हमें", "हमारा", "हमारी", "हमारे", "हमरा", "हमरे", "हमर", "हमार", "हमसे", "me", "my", "mujhe", "mera", "hamko", "hamra",
      "hamar", "hamse", "hamara")
LEFT_OUT = ("नहीं मिल", "नै भेट", "नहि भेट", "ना मिल", "नइखे मिल", "छोड़ दे", "छोड़ द", "कट गइ", "कट गय", "कटि गे", "सुखले", "सूखा रह", "रहि गेल", "नाम छल", "नाम था", "नाम रहे", "नंबर नहीं", "नम्बर नहीं", "नंबर नहि", "नंबर नै", "नंबर ना", "नंबर नइखे", "बारी नहीं", "पारी नहि", "पारी ना", "number nahi", "nahi mil", "nai bhet",
            "chhod di", "not get", "did not come", "left out", "left me")
BEFORE_ME = ("हमसे पहले", "मुझसे पहले", "मेरे से पहले", "हमसे पहिले", "हमरा से पहिले", "हमरासँ पहिने", "हमरा सँ पहिने", "hamse pehle", "hamse pahle", "mujhse pehle", "hamra se pahile", "hamra sa pahine",
             "before me", "water first", "got it first", "ahead of me")
WAITING = ("मुँह ताक", "मुंह ताक", "आस लग", "राह देख", "बाट ज", "बाट ताक", "इंतजार", "इंतज़ार", "still waiting", "keep waiting", "am waiting", "intezar", "intjar")
FAVOUR = ("मुँह देख", "मुंह देख", "मुँहदेख", "भेदभाव", "पक्षपात", "अपने आदमी", "अपन लोक", "bhedbhav", "muh dekh", "favour", "favor", "partial", "unfair")
BIG = ("मुखिया", "बड़का", "बड़े लोग", "बड़े किसान", "बड़े आदमी", "पैसा वाला", "mukhiya", "bade log", "bade kisan", "badka", "big farmer", "big people", "rich")
GOT_IT = ("पट गय", "पट भी गय", "पटि गेल", "पटेला", "पट गइल", "भर गय", "मिल गय", "भेट गेल", "मिल गइल", "got water", "got his water", "pat gaya", "mil gaya")
I_WAS_FIRST = ("मैं पहले था", "मैं पहले थी", "पहले मैं", "हम पहले थे", "हम पहिने छल", "हम पहिले रह", "हम पहिले से", "main pehle", "main pahle", "ham pahile", "ham pahine", "i was first", "i came first", "i called first")
NOT_ME = ("मुझे क्यों", "मेरा क्यों नहीं", "हमरा किएक", "हमरा काहे", "हमरा नै", "हमरा ना", "उसको", "उनको क्यों", "ओकरा", "हुनका", "बड़े किसान", "बड़का", "not me", "big farmer", "bigger farmer",
          "him and not", "mujhe kyon", "mujhe kyu", "hamra kiek", "hamra kahe", "usko", "okra", "bada kisan")
REFUSED = ("मना कर", "मना कि", "मना कऽ", "नहीं दे", "नै दऽ", "नै द", "नहि द", "ना दे", "ना देब", "mana kar", "mana ki", "nahi de", "nai de", "na de", "refuse", "cannot give", "can't give", "say no", "said no", "told no")
LATER = ("रुक सक", "रुकि सक", "रुक जा", "रुकि जा", "रुक लेब", "ठहर", "ठहरि", "इंतजार कर", "इंतज़ार कर", "प्रतीक्षा कर", "दिन बाद", "दिनक बाद", "दिन के बाद", "दिन में", "दिन मे", "हफ्ते", "हफ्ता", "हफ़्ते", "सप्ताह",
         "can wait", "could wait", "will wait", "i wait", "days later", "in two days", "in a day", "next week", "ruk sak", "ruk ja", "thahar", "intezar kar", "intjar kar", "din baad", "din bad", "din me", "din mein", "hafte", "hafta")
DAY_WORDS = ("दिन", "दिनक", "कल", "काल्हि", "काल्ह", "परसों", "हफ्ता", "हफ्ते", "हफ़्ते", "सप्ताह", "din", "kal", "kalhi", "hafta", "hafte", "day", "days", "tomorrow", "week")
TO_OTHERS = ("दूसरे को", "दूसरों को", "दोसर के", "दोसर केँ", "दोसरा के", "दोसर सब", "औरों को", "और लोग", "आन केँ", "आन के", "सबको", "सब के त", "dusre ko", "dusro ko", "doosron ko", "dosar ke", "dosra ke", "auron ko", "others", "other people", "everybody", "everyone")
GET = ("मिलत", "मिलेगा", "मिलेगी", "मिली", "मिल सक", "मिल जा", "भेटत", "भेटि", "भेट सक", "दे दो", "दे सक", "milat", "milega", "mili", "mil sak", "mil jaye", "bhetat", "bhet sak", "get", "give", "come",
       "o'clock", "o clock", "बजे")
CALL_ME = (("फोन", "फ़ोन", "कॉल", "phone", "call"), ("जगह", "खाली", "जब", "जखन", "बाद में", "jagah", "khali", "jab", "when", "later", "free"))
GRID = ("सरकारी बोरिंग", "सरकारी पंप", "राजकीय", "लाइन वाला", "लाइन बला", "लाइन के मोटर", "लाइन वाली", "sarkari boring", "line wala", "line wali", "line ke motor", "government boring", "government pump", "नलकूप", "ट्यूबवेल", "कनेक्शन", "बिजली वाला", "बिजली बला", "बिजली के पंप", "बिजली का पंप", "बिजली पंप", "बिजली के मोटर", "nalkoop", "nalkup", "tubewell", "tube well", "farm connection",
        "power connection", "farm power", "power line", "power pump", "electric pump", "bijli ka pump", "bijli bala", "bijli wala")
CURRENT = ("बिजली", "बिजुली", "करंट", "करेंट", "इलेक्ट्रिक", "लाइन ले", "bijli", "bijlee", "bijuli", "electric", "current")
# "The power is cut" is news about the feeder, not a question about buying water from an electric pump.
POWER_CUT = ("बिजली नहीं", "बिजली नै", "बिजली नइखे", "बिजली ना", "बिजली गुल", "बिजली कट", "बिजली चली", "बिजली चल गे", "बिजली चल गइ", "बिजली गई", "बिजली गेल",
             "बिजली गइल", "बिजली बंद", "बिजली कब", "बिजली कहिया", "बिजली आई", "बिजली आयी", "बिजली आइल", "बिजली आयल", "bijli nahi", "bijli nai", "bijli gul", "bijli kat", "bijli chali", "bijli gayi",
             "bijli gai", "bijli band", "bijli kab", "bijli aai", "bijli aayi", "power cut", "power is cut", "power is gone", "power is off", "no power", "no electricity", "no current",
             "electricity is gone", "electricity is off", "लाइन कट", "line kat")
DARK = ("सूरज डूब", "सुरुज डूब", "सुरूज डूब", "सूर्यास्त", "अन्हार", "अंधेरा", "अँधेरा", "suraj doob", "suraj dub", "andhera", "anhar", "rait", "dark", "sunset", "शाम", "साँझ", "सांझ", "सँझिया", "संझिया", "रात", "राति", "रतिये", "shaam", "sham", "saanjh", "sanjh", "raat", "raait", "evening", "night", "after sunset", "7 pm", "8 pm", "6 pm", "7 बजे", "छह बजे")
LATE = tuple(f"{h} {w}" for h in ("पाँच", "पांच", "छह", "छः", "छौ", "छव", "सात", "आठ", "5", "6", "7", "8") for w in ("बजे के बाद", "बजे बाद", "बजेक बाद", "बजे क बाद", "बजला के बाद", "baje ke baad", "baje baad")) + tuple(
    f"after {h}" for h in ("5", "6", "7", "8", "five", "six", "seven", "eight"))
RUNS = ("चलेगा", "चलाओ", "चला दीजि", "चला दे", "चल सक", "चली", "चलेला", "चलतै", "चलत", "मिलेगा", "मिली", "मिल सक", "भेटत", "हेतै", "मोटर", "टाइम", "समय", "chalega", "chal sak", "milega", "mili", "bhetat", "motor", "time", "possible")
GONE = ("आया था", "आयी थी", "आया रहे", "आएल छल", "आयल छल", "आइल रहे", "भर गया", "भऽ गेल", "भर गइल", "हो गया", "लागल छल", "yesterday", "came", "aaya tha", "bhar gaya", "कल शाम", "कल रात", "काल्हि साँझ",
        "काल्हि राति", "काल्ह रात")
CROPS = ("तम्बाकू", "तंबाकू", "तमाकू", "सरसों", "सरिसो", "तोड़ी", "तोरी", "गन्ना", "ऊख", "मसूर", "मसुरी", "चना", "हल्दी", "हरदी", "केला", "लीची", "प्याज", "पियाज", "पियाजु", "आलू", "अलुआ", "मकई",
         "मकै", "मक्का", "गोभी", "कोबी", "टमाटर", "मिर्च", "मिरचाइ", "मरीचा", "बैंगन", "भांटा", "भाँटा", "परवल", "परोर", "अरहर", "राहड़", "मूंग", "मूँग", "लहसुन", "लहसुनि", "मखाना", "सब्जी", "तरकारी", "बगीचा", "tambaku", "tobacco", "sarson",
         "sarso", "mustard", "ganna", "sugarcane", "masoor", "masur", "lentil", "haldi", "turmeric", "kela", "banana", "litchi", "lychee", "onion", "pyaz", "aloo", "aalu", "potato", "makai", "makka",
         "maize", "my corn", "the corn", "for corn", "corn field", "gobhi", "gobi", "cauliflower", "cabbage", "tomato", "tamatar", "mirch", "chilli", "baingan", "brinjal", "sabzi", "sabji", "vegetable", "moong", "arhar", "garlic", "lahsun", "makhana")
FIELD = ("खेत", "लगाया", "लगाये", "लागल बा", "रोपले", "रोपने", "बाउग", "बोया", "बोये", "बोअले", "गेहूँ नहीं", "गहूम नहि", "गहूम नै", "एकरो खातिर", "khet", "lagaya", "boya", "ropl", "gehu nahi", "field", "garden", "not wheat",
         "i have", "i grow", "planted", "sown", "my crop")
MARKET = ("बजार", "बाजार", "मंडी", "भाव", "दाम नीक", "bazar", "bazaar", "mandi", "bhav", "market")
NUMBER = tuple("123456789")
SHARED = ("बटाई", "बटाइ", "बटैया", "बटइया", "बँटाई", "अधिया", "मनखप", "बटाईदार", "खेत मालिक", "खेत के मालिक", "खेत का मालिक", "खेतक मालिक", "जमीन मालिक", "ज़मीन मालिक", "जमीन के मालिक", "जमींदार", "ज़मींदार", "batai", "batiya", "bataiya", "adhiya", "khet malik", "khet ke malik",
          "zamindar", "sharecrop", "share crop", "share-crop", "landlord", "landowner", "land owner", "owner of the land", "owner of the field")
WHO = ("कौन", "केकर", "ककर", "किसको", "किसे", "किसका", "के देत", "के देतै", "के दी", "के देई", "केकरा", "ककरा", "किनका", "के आन", "के लान", "के लाब", "के ले आ", "के लगा", "के बिछा", "या मैं", "या मुझे", "कि हम", "मालिक देगा", "मालिक देंगे", "मालिक देत", "मालिक दी", "kaun", "kon", "ke det", "ke dega", "ke di", "ke aan", "ke laan", "ya main", "who", "whose", "or me", "or i", "do i", "should i", "must i")
COUNTS = ("कैसे", "कइसे", "कोना", "कि घंटा", "kaise", "kaisan", "kona", "how does", "how do", "how it", "how can")
PIPE = ("पाइप", "पैप", "पाईप", "नली", "pipe", "hose", "paip")
CARRY = ("लाएगा", "लाऊँ", "लाऊं", "लाना", "लगाएगा", "लगाना", "बिछाएगा", "बिछाना", "अपना पाइप", "अपनी पाइप", "अपन पाइप", "आपन पाइप", "आनत", "आनब", "आनऽ", "आनए", "लगावे", "लगाबए", "लगाबऽ", "लानत", "लाई", "लगाओत", "लगाई", "बिछाओत", "बिछाई", "laega", "layega", "lana", "lagaega", "bring", "carry", "lay", "lays", "my own pipe", "move the pipe", "moves the pipe")
KIN_ME = ("मैं उनका", "मैं उनकी", "मैं उसका", "मैं उसकी", "मैं इनका", "मैं इनकी", "हम हुनकर", "हम हिनकर", "हम उनकर", "हम इनकर", "main unka", "main unki", "ham hunkar", "ham unkar", "his wife", "her husband", "his son", "his daughter", "his mother", "his father", "his brother", "his sister", "her son", "her daughter",
          "her mother", "her father", "her brother", "her sister", "i am his", "i am her", "i'm his", "i'm her")
KIN = ("पति", "पत्नी", "घरवाला", "घरवाले", "घरवाली", "घरबला", "घरबाली", "मेहरारू", "मरद", "कनियाँ", "कनिया", "बेटा", "बेटी", "बहू", "पुतोहु", "पतोह", "पिताजी", "पिता", "पापा", "बाबूजी", "बाबू जी", "ससुर", "सास", "माँ", "माई", "माय", "pati", "patni", "gharwala", "gharwali", "mehraru", "beta", "beti", "bahu", "putohu",
       "papa", "pitaji", "babuji", "husband", "wife", "son", "daughter", "father", "mother", "brother", "sister", "in-law")
AWAY = ("घर पर नहीं", "घर में नहीं", "घर पर नै", "घर पर नहि", "घर मे नै", "घरे नइखन", "घरे नइखे", "घर पर नइखन", "घर पर नइखे", "घरे ना", "बाहर", "परदेस", "परदेश", "बाजार ग", "बाज़ार ग", "सो रह", "सो गए", "सुतल", "सूतल", "काम पर", "ghar par nahi", "ghar pe nahi", "ghar par nai", "ghare naikh", "bahar", "so rahe", "not home",
        "not at home", "is away", "are away", "is out", "asleep", "sleeping", "out of town", "at work", "works in", "gone to")
MAY_I = ("बुक कर सकती", "बुक कर सकता", "बुक करा सकती", "बुक करा सकता", "बुक कऽ सकै", "बुक कs सक", "बुक क सकै", "बुक कर सकी", "बुक कर सकेनी", "बुक कर सकतानी", "पानी ले सकती", "पानी माँग सकती", "book kar sakti", "book kar sakta", "book kar saki", "may i book", "can i book", "may i ask for water", "allowed to book", "am i allowed")
HOLD_ON = ("रुकिए", "रुको", "रुकू", "रुकीं", "एक मिनट", "एक मिनिट", "मिनट", "wait", "hold on", "minute", "rukiye", "ruko")
WOMAN = ("मेहरारू लोग", "औरत", "औरतें", "महिला", "महिलाएँ", "जनानी", "जनी जाति", "स्त्री", "aurat", "mahila", "janani", "woman", "women")
DRINK = ("पीने", "पीबाक", "पीबै", "पीये", "पीए के", "पिए के", "पीयब", "पी सक", "पी लें", "पिला", "पियाब", "peene", "pine ke", "pine lay", "pibak", "piye", "pi sak", "drink")
LOSS = ("नुकसान", "नुक़सान", "नोकसान", "नुकसानी", "हर्जाना", "हरजाना", "मुआवजा", "मुआवज़ा", "भरपाई", "क्षतिपूर्ति", "बीमा", "nuksan", "nuqsan", "noksan", "harjana", "muavja", "muaavja", "bharpai", "bima", "compensat", "insurance", "for the loss", "for my loss", "pay for the crop", "pay for my crop")
CAN_WAIT = ("रुक सक", "रुकि सक", "रुक पाए", "रुक पाई", "रह सक", "रहि सक", "टिक", "ठहर सक", "ठहरि सक", "सह सक", "सहि सक", "चल सक", "इंतजार कर सक", "इंतज़ार कर सक", "ruk sak", "ruki sak", "rah sak", "tik", "thahar sak", "can wait", "wait", "last without", "survive", "hold out", "go without")
HOW_LONG = ("कितने दिन", "कितना दिन", "कब तक", "कै दिन", "कय दिन", "कतेक दिन", "कहिया धरि", "कतबा दिन", "केतना दिन", "कब ले", "kitne din", "kitna din", "kab tak", "katek din", "ketna din", "kab le", "how many days", "how many more days", "how long", "until when", "till when")
MY_CROP = (*CROPS, "गेहूँ", "गेहूं", "गहूम", "गेहूँ", "धान", "फसल", "फ़सल", "खेत", "gehu", "gehun", "gahum", "dhan", "fasal", "phasal", "khet", "wheat", "paddy", "crop", "field", "plants")
LAND_OWNER = ("मालिक", "जमींदार", "ज़मींदार", "malik", "zamindar", "landlord", "landowner", "land owner", "owner of the land", "owner of the field", "owner of my field")
MUST_ASK = ("पूछना पड़", "पूछना जरूरी", "पूछना ज़रूरी", "पूछना होगा", "पूछे के पड़", "पूछे पड़", "पूछल जरूरी", "पुछब जरूरी", "पुछय पड़", "पुछए पड़", "पुछऽ पड़", "पूछऽ पड़", "पूछना है", "पूछे बिना", "बिना पूछे", "बिनु पुछने", "इजाजत", "इजाज़त", "अनुमति", "मंजूरी", "सहमति", "puchna pad", "poochna pad", "puchna hoga", "puche ke pad", "puchhe ke pad", "puchhay pad", "bina puche", "ijazat", "ijajat", "anumati", "must i ask", "do i need to ask", "have to ask", "need permission", "need his permission", "permission", "without asking", "consent")
CASH = ("नकद", "नगद", "कैश", "हाथे हाथ", "हाथ में पैसा", "nakad", "nagad", "cash")
A_PERSON = ("आदमी से बात", "इंसान से बात", "किसी से बात", "किसी आदमी से", "आदमी से बतिया", "आदमी से बतियाव", "केहू से बात", "केहू आदमी से", "कवनो आदमी से", "केहू से बतिया", "लोक सँ बात", "लोकसँ बात", "आदमी सँ बात", "ककरो सँ बात", "ककरोसँ बात", "कोनो आदमी सँ", "मशीन से बात नहीं", "मशीन से बात ना", "मशीन सँ बात नै", "दीदी से बात", "दीदी सँ बात", "ऑपरेटर से बात", "मालिक से बात करा",
            "aadmi se baat", "admi se baat", "kisi se baat", "kehu se baat", "aadmi sa baat", "kakro sa baat", "didi se baat", "operator se baat", "talk to a person", "talk to a human", "speak to a person", "speak to a human", "talk to someone", "speak to someone", "talk to somebody", "speak to somebody", "real person", "talk to the operator", "speak to the operator", "talk to sunita", "not a machine")
WORDS: dict[str, tuple[tuple[tuple[str, ...], ...], ...]] = {  # the first topic that is heard is answered
    "drinking": ((DRINK, (*WATER, "जल", "jal")),),
    "crop_lost": ((LOSS, (*WHO, *GIVE, *ASKING, *GET)),),
    "person": ((A_PERSON,),),
    "no_owner_needed": ((LAND_OWNER, MUST_ASK),),
    "can_wait": ((HOW_LONG, CAN_WAIT, MY_CROP),),
    "overcharge": ((WORKER, ASKS, (*MORE, *MONEY, *ON_TOP)), (WORKER, SAYS, (*MORE, *ON_TOP)), (WORKER, ASKS, NUMBER), (ON_TOP, ASKS),
                   (("ले लिहलस", "ले लिया", "लेलक", "लेलस", "le liya", "took"), ("सौ", *MONEY, *MORE)),
                   (("ज़्यादा पैसा", "ज्यादा पैसा", "बेसी पाइ", "बेसी टका", "जादे पइसा", "extra money", "more money"), ASKS)),
    "why_not_me": ((BEFORE_ME,), (WHY, LEFT_OUT, ME), (WHY, NOT_ME), (WHY, REFUSED), (FAVOUR,), (BIG, FIRST), (WAITING, (*OTHERS, *BIG, *GOT_IT)), (I_WAS_FIRST, (*WHY, *NOT_ME))),
    "electric": ((GRID,), (CURRENT, (*COSTLY, *LESS, *WHY, "रुपिया", "यूनिट", "unit"))),
    "pay_first": ((FIRST, MONEY), (FIRST, WHY, ASKS), (("advance", "एडवांस", "एडवान्स", "अगाउ", "अग्रिम", "अगते"), WHY),
                  (AFTER, MONEY, ("देब", "दूँगा", "देंगे", "दूंगा", "ले लीजि", "दैत छी", "i will pay", "denge", "dunga")),
                  (BACK, MONEY), (BACK, WATER, ASKING), (MONEY, WHERE), (UNSEEN, MONEY, WHY)),
    "share_crop": ((SHARED, MONEY, (*WHO, "?")), (("मालिक", "malik"), MONEY, ("या मैं", "या मुझे", "कि हम", "ya main")), (SHARED, ("pays", "who pay"))),
    "pipe": ((PIPE, CARRY, (*WHO, *ASKING)), (PIPE, WHO)),
    "meter": ((("मीटर", "meter"), COUNTS),),
    "family": ((KIN_ME,), (KIN, AWAY), (KIN, MAY_I), (WOMAN, ("बुक", "फोन", "फ़ोन", "book", "call", "phone"), ASKING), (AWAY, MAY_I)),
    "per_hour": ((HOUR, HOW_MUCH),),
    "dearer": ((COSTLY,), (OTHERS, (*LESS, *MORE, *CHARGE)), (("रेट", "दाम", "भाव", "rate", "price", "charg"), (*MORE, *HIGH)),
               (YOU, MORE, ("लेत बानी", "ले रहे", "लैत छी", "लेते", "charg", "taking"))),
    "evening": ((DARK, (*WATER, *RUNS)), (LATE, (*WATER, *RUNS, *ASKING))),
    "other_crop": ((CROPS, (*FIELD, *ASKING)),),
    "cash": ((CASH,),),
}


# Who holds the phone, when a sentence says it. The first that fits counts: "my husband is away" is said by his wife.
SPEAKERS = {
    "wife": ("मेरे पति", "मेरे घरवाले", "हमर पति", "हमर घरबला", "हमार मरद", "हमार मालिक", "हमार पति", "मैं उनकी पत्नी", "उनकी घरवाली", "हुनकर कनिया", "हुनकर पत्नी", "हुनकर घरबाली", "उनकर मेहरारू", "उनकर पत्नी", "mere pati", "hamar pati", "unki patni",
             "my husband", "his wife"),
    "husband": ("मेरी पत्नी", "मेरी घरवाली", "हमर कनिया", "हमर पत्नी", "हमार मेहरारू", "उनका पति", "meri patni", "my wife", "her husband"),
    "daughter": ("उनकी बेटी", "हुनकर बेटी", "उनकर बेटी", "मैं बेटी", "हम बेटी", "unki beti", "hunkar beti", "his daughter", "her daughter", "their daughter", "the daughter"),
    "son": ("उनका बेटा", "हुनकर बेटा", "उनकर बेटा", "मैं बेटा", "हम बेटा", "unka beta", "hunkar beta", "his son", "her son", "their son", "the son"),
    "mother": ("उनकी माँ", "हुनकर माय", "उनकर माई", "मैं माँ", "unki maa", "his mother", "her mother"),
    "father": ("उनका पिता", "हुनकर पिता", "उनकर बाबूजी", "his father", "her father"),
    "sister": ("उनकी बहन", "हुनकर बहिन", "उनकर बहिन", "unki bahan", "his sister", "her sister"),
    "brother": ("उनका भाई", "हुनकर भाइ", "उनकर भाई", "unka bhai", "his brother", "her brother"),
    # A woman says so in the verb, or is a daughter-in-law.
    "woman": ("सकती हूँ", "सकती हूं", "रही हूँ", "रही हूं", "चाहती हूँ", "चाहती हूं", "बोल रही", "उनकी बहू", "हुनकर पुतोहु", "उनकर पतोह", "मैं औरत", "मैं महिला", "sakti hu", "sakti hoon", "rahi hu", "rahi hoon", "chahti hu", "unki bahu", "i am a woman", "daughter-in-law"),
}


def speaker(p: Parsed) -> str | None:
    """One of db.BOOKED_BY when the caller says who they are. A voice alone is never judged."""
    return next((who for who, said in SPEAKERS.items() if has_any(p.text, said)), None)


KNOWN_CROPS = {"potato": ("आलू", "अलुआ", "aloo", "aalu", "potato"), "maize": ("मकई", "मकै", "मक्का", "makai", "makka", "maize", "corn"),
               "veg_summer": ("सब्जी", "तरकारी", "sabzi", "sabji", "vegetable", "गोभी", "कोबी", "टमाटर", "gobhi", "tomato")}


def heard(p: Parsed, crops: tuple[str, ...] = ()) -> str | None:
    """Which of these questions was asked, if any. `crops`: what grows on the farmer's fields as we know them."""
    k = next((k for k, ways in WORDS.items() if any(all(has_any(p.text, g) for g in way) for way in ways)), None)
    if k == "overcharge" and (has_any(p.text, LOWER) or all(has_any(p.text, g) for g in (FIRST, WHY, GIVE))):
        k = "dearer" if has_any(p.text, LOWER) else "pay_first"  # "the other pump man takes less", "someone took money, why should I pay first?"
    if k == "pay_first" and has_any(p.text, DARK) and not has_any(p.text, MONEY):
        k = "evening"  # what goes down here is the sun, not the money
    if k == "pay_first" and has_any(p.text, BACK) and not has_any(p.text, (*FIRST, *AFTER, *WHY, *UNSEEN, *WHERE, "डूब", "doob")):
        k = "money_back"  # only whether, not why first
    if k == "electric" and (has_any(p.text, POWER_CUT) or p.intent == "issue") or k == "family" and has_any(p.text, HOLD_ON):
        return None  # news about the feeder; "one minute, my son is out with the phone"
    if k == "pay_first" and p.intent == "harvest":
        return None  # "I will pay after the harvest" has an offer of its own
    if k == "evening" and has_any(p.text, GONE):
        return None  # "the water came yesterday evening" is news
    if k == "cash" and p.intent in ("issue", "balance", "harvest"):
        return None  # "I paid in cash yesterday, has it come?"
    if k == "other_crop" and (p.intent in ("advice", "quality", "schemes") or has_any(p.text, MARKET)
                              or any(has_any(p.text, KNOWN_CROPS.get(c, ())) for c in crops)):
        return None  # the crop we have on the list anyway
    return k


def after_a_no(asked: str | None, p: Parsed, seller_open: bool = True) -> str | None:
    """The same question means something else to a farmer who was just told no: the price is the other pump's, and "tomorrow?"
    or "not even a little?" asks why there is no water. `seller_open`: the offer to ask another pump still stands."""
    if seller_open and (asked in ("dearer", "per_hour") or asked is None and p.intent == "price"):
        return "no_place_price"
    if asked in (None, "evening") and later(p):
        return "too_late"
    if asked is None and (p.intent == "why" or has_any(p.text, TO_OTHERS) or has_any(p.text, LEFT_OUT) and has_any(p.text, ME)):
        return "why_not_me"
    if asked in (None, "evening") and (seller_open and p.intent not in ("issue", "harvest", "pay") or p.intent == "unknown") and is_question(p) and has_any(p.text, GET):
        return "why_not_me"
    return asked


def later(p: Parsed) -> bool:
    """ "Tomorrow?", "I can wait two days"."""
    return (p.other_day or has_any(p.text, LATER)) and not has_any(p.text, CALL_ME[0])


def call_me_later(p: Parsed) -> bool:
    """ "Phone me when there is place": no to the other pump, and exactly what we do anyway."""
    return not is_question(p) and all(has_any(p.text, g) for g in CALL_ME)


_WATER = r"(?:सिंचाई|सिचाई|पटवन|पटौनी|पानी|पानि|खेत|पंप|पम्प|sinchai|sinchaai|sichai|patwan|patvan|paani|pani|khet|pump|irrigation|field|water)"
_CAME = (r"(?:हुई|हुआ|हो गई|हो गयी|हो गया|हो गइल|भेल|भऽ गेल|भ गेल|भइल|भ गइल|चला|चली|चलल|पटा|पटल|पटि गेल|पट गया|लगा|लागल|"
         r"hui|hua|ho gayi|ho gai|ho gaya|bhel|bhail|bha gel|chala|chalal|pata|patal|laga)")
_OR_NOT = r"(?:या|कि|की|आ कि|ya|ki)\s+(?:नहीं|नही|नहि|नै|नइँ|नञि|ना|न|nahi|nahin|nai|na)"
_TO_COME = re.compile(r"(?:एगा|एगी|ेगा|ेगी|होगा|होगी|सकत|चाहि|चाही|चाहीं|chahi|\bhoga|\bhogi|ega\b|egi\b)")
_IT_CAME_OR_NOT = re.compile(rf"{_WATER}.*{_CAME}\s+{_OR_NOT}(?![{DEVA}a-z])")
_HAS_IT_COME = re.compile(rf"^(?:क्या|की|का|kya)\s(?!हुआ|भेल|भइल).*{_WATER}.*{_CAME}(?:\s+(?:है|अछि|बा|hai))?\s*[?।]?$")
_DID_IT = re.compile(r"^(?:did|was|has|is|have)\b.*\b(?:irrigation|irrigated|field|pump|watered)\b.*(?:happen|run|ran|done|watered|irrigated|finished|over)?\s*\??$")
_EN_DONE = re.compile(r"\b(?:happen|run|ran|done|watered|irrigated|finished)\b")


def asks_if_watered(p: Parsed) -> bool:
    """"Did my irrigation happen or not?": about the water of a booking, never about water to come."""
    t = " ".join(p.text.lower().split())
    if _TO_COME.search(t):
        return False
    return bool(_IT_CAME_OR_NOT.search(t) or _HAS_IT_COME.search(t) or _DID_IT.search(t) and _EN_DONE.search(t))


_HOURS = {1: "एक ek one", 2: "दो दू do du two", 3: "तीन teen tin three", 4: "चार chaar char four", 5: "पाँच पांच paanch panch five", 6: "छह छः छौ छव छे chhah chah six",
          7: "सात saat sat seven", 8: "आठ aath ath eight", 9: "नौ नव nau nine", 10: "दस das ten", 11: "ग्यारह एगारह इगारह gyarah egarah eleven", 12: "बारह barah twelve"}
_HOUR_OF = {w: h for h, words in _HOURS.items() for w in words.split()} | {str(h): h for h in _HOURS}
_AT = re.compile(rf"(?<![{DEVA}a-z0-9:])({'|'.join(sorted(_HOUR_OF, key=len, reverse=True))})\s*(?:बजे|बजेक|baje|o'?\s?clock|am\b|pm\b)")
_AFTERNOON = ("शाम", "साँझ", "सांझ", "दोपहर", "दुपहर", "बेरिया", "shaam", "sham", "dopahar", "evening", "afternoon", "pm")


def hour_named(p: Parsed) -> int | None:
    """The one hour of the day a farmer asks for, 6 to 17; None when there is none or more than one."""
    said = {_HOUR_OF[m] for m in _AT.findall(p.text.lower().translate(DEVANAGARI_DIGITS))}
    if len(said) != 1 or has_any(p.text, ("साढ़े", "साढे", "सवा", "पौने", "sadhe", "saadhe", "sawa", "sava", "paune", "half past")):
        return None
    h = said.pop()
    h = h + 12 if h < 6 or h < 12 and has_any(p.text, _AFTERNOON) else h
    return h if 6 <= h < 18 else None


def is_question(p: Parsed) -> bool:
    """Something is asked, even when we cannot say what: never a no, and the open offer stays open."""
    return has_any(p.text, ASKING) or "?" in p.text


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
        per_kattha = promise_live.m3_per_kattha(plot, m3) if plot else m3_kattha
        kattha = max(round(m3 / per_kattha), 1)
        waiting = len(promise_live.promised_fields(st, s, plot.pump_id if plot else st.pump_id))
        room = promise_live.room_for(st, s, plot) if plot and plot.id in st.no_place else None
        ready = promise_live.too_late(st, s, plot, m3) if plot and key == "too_late" else None
        other = promise_live.diesel_seller(s, m3)
    full_sun = C.get("pump_rated_flow_m3h")
    if key in ("per_hour", "dearer", "electric", "no_place_price"):
        price = round(run.call("quote_price", {"farmer_id": farmer_id, "m3": m3}, ctx)["price_rs"])
    if key == "overcharge":
        r = run.call("report_issue", {"farmer_id": farmer_id, "kind": "overcharge", "note": p.text}, ctx)
        return i18n.say(key, lang, per=per, issue_id=r.get("issue_id", "-"), operator=who)
    if key == "per_hour":
        return i18n.say(key, lang, per=per, k=f"{full_sun / m3_kattha:.1f}".removesuffix(".0"), kattha=kattha, hours=f"{max(round(m3 / full_sun * 2) / 2, 0.5):g}")
    if key in ("dearer", "electric"):
        line = i18n.say(key, lang, per=per, kattha=kattha, price=price)
        return line if not other else line + " " + i18n.say("best_other", lang, seller=i18n.person(other["name"], lang), price=other["price_rs"])
    if key == "no_place_price":
        return i18n.say(key, lang, price=price)
    if ready and room:
        return i18n.say("too_late", lang, crop=i18n.crop_name(crop, lang), kattha=kattha, ready=i18n.day_word(ready, st.day, lang), day=i18n.day_word(room.by, st.day, lang))
    if key in ("why_not_me", "too_late"):
        if room and room.sun < m3:  # the field alone is more than the sun can fill in time
            return i18n.say("too_big", lang, kattha=kattha, by=i18n.by_day(room.by, st.day, lang), can=int(room.sun / per_kattha))
        if room and room.free < m3:
            sun, promised = int(room.sun / per_kattha), round(room.promised / per_kattha)
            return i18n.say("no_room", lang, crop=i18n.crop_name(crop, lang), day=i18n.day_word(room.by, st.day, lang), sun=sun, promised=promised,
                            free=max(sun - promised, 0), kattha=kattha)
        return i18n.say("why_not_me", lang, n=waiting)
    if key == "can_wait":
        return i18n.say(key, lang, crop=i18n.crop_name(crop, lang), day=i18n.day_word(plot.need_by, st.day, lang)) if plot and plot.need_by >= st.day else i18n.say("need_met", lang, crop=i18n.crop_name(crop, lang))
    if key == "person":
        run.call("report_issue", {"farmer_id": farmer_id, "kind": "other", "note": f"Wants to talk to a person: {p.text}"}, ctx)
    if key in ("person", "cash"):
        return i18n.say(key, lang, operator=who)
    if key == "other_crop":
        run.call("report_issue", {"farmer_id": farmer_id, "kind": "field", "note": p.text}, ctx)
        return i18n.say(key, lang, crop=i18n.crop_name(crop, lang), per=per, operator=who)
    return i18n.say(key, lang)
