"""Numbers as farmers say them, in Hindi, Maithili, Bhojpuri and English: "dedh baje", "bahattar", "ek sau nau"."""

from __future__ import annotations

_DEVANAGARI = """एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस
इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ
इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी
इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"""
_LATIN = """ek do teen char paanch chhah saat aath nau das gyarah barah terah chaudah pandrah solah satrah atharah unnis bees
ikkis bais teis chaubis pachchis chhabbis sattais atthais untis tees iktis battis taintis chauntis paintis chhattis saintis adtis untalis chalis
iktalis bayalis taintalis chauvalis paintalis chhiyalis saintalis adtalis unchas pachas ikyavan bavan tirpan chauvan pachpan chhappan sattavan atthavan unsath saath
iksath basath tirsath chaunsath painsath chhiyasath sadsath adsath unhattar sattar ikhattar bahattar tihattar chauhattar pachhattar chhihattar satahattar athhattar unasi assi
ikyasi bayasi tirasi chaurasi pachasi chhiyasi sattasi atthasi navasi nabbe ikyanve banve tiranve chauranve pachanve chhiyanve sattanve atthanve ninyanve"""
_ENGLISH = """one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen
eighteen nineteen twenty"""
_MORE = {
    "chaar": 4, "panch": 5, "chah": 6, "chhe": 6, "che": 6, "sat": 7, "ath": 8, "dus": 10, "egarah": 11, "chhattees": 36,
    "chaubees": 24, "bis": 20, "tis": 30, "pachis": 25, "pachees": 25, "chalees": 40,
    # Maithili and Bhojpuri, also with the ending that means "only": "teene kattha", just three.
    "दू": 2, "दुइ": 2, "दुई": 2, "दुइए": 2, "दुइये": 2, "दूए": 2, "तीने": 3, "तिने": 3, "चारि": 4, "चारे": 4, "चारिए": 4, "पाँचे": 5, "छौ": 6, "छव": 6, "छवे": 6, "साते": 7, "आठे": 8, "नौए": 9, "दसे": 10,
    "dui": 2, "duiye": 2, "teene": 3, "tine": 3, "chaari": 4, "chari": 4, "chhau": 6,
    "छः": 6, "छे": 6, "छ": 6, "एगारह": 11, "बहत्तरि": 72,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_TENS = {20, 30, 40, 50, 60, 70, 80, 90}
_HUNDRED = {"सौ", "सय", "सै", "sau", "say", "hundred"}
_HALF = {"डेढ़": (1, 30), "dedh": (1, 30), "derh": (1, 30), "ढाई": (2, 30), "अढ़ाई": (2, 30), "dhai": (2, 30), "adhai": (2, 30)}
_WITH_NEXT = {"साढ़े": (0, 30), "sadhe": (0, 30), "saadhe": (0, 30), "सवा": (0, 15), "sava": (0, 15), "sawa": (0, 15),
              "पौने": (-1, 45), "paune": (-1, 45)}


def build(fold) -> tuple[dict[str, int], set[str], dict[str, tuple[int, int]], dict[str, tuple[int, int]]]:
    table = {fold(w): i + 1 for block in (_DEVANAGARI, _LATIN, _ENGLISH) for i, w in enumerate(block.split())}
    table |= {fold(k): v for k, v in _MORE.items()}
    return (table, {fold(w) for w in _HUNDRED}, {fold(k): v for k, v in _HALF.items()},
            {fold(k): v for k, v in _WITH_NEXT.items()})


class NumberWords:
    def __init__(self, fold) -> None:
        self.table, self.hundred, self.half, self.with_next = build(fold)

    def read(self, words: list[str], skip: frozenset[str] = frozenset()) -> tuple[set[int], set[int]]:
        """(the numbers said, the positions of the words that said them). Words in `skip` are not numbers here."""
        said: set[int] = set()
        used: set[int] = set()
        i = 0
        while i < len(words):
            w = words[i]
            nxt = self._value(words[i + 1], skip) if i + 1 < len(words) else None
            if w in self.half:
                said |= set(self.half[w])
                used.add(i)
                i += 1
            elif w in self.with_next and nxt:
                hour, minute = self.with_next[w]
                said |= {nxt + hour, minute}
                used |= {i, i + 1}
                i += 2
            elif w == "half" and words[i + 1:i + 2] == ["past"] and i + 2 < len(words) and self._value(words[i + 2], skip):
                said |= {self._value(words[i + 2], skip), 30}
                used |= {i, i + 1, i + 2}
                i += 3
            elif self._value(w, skip) is not None:
                n, j = self._value(w, skip), i + 1
                if n in _TENS and j < len(words) and (self._value(words[j], skip) or 99) < 10 and not words[j].isdecimal():
                    n, j = n + self._value(words[j], skip), j + 1
                if j < len(words) and words[j] in self.hundred:
                    n, j = n * 100, j + 1
                    if j < len(words) and (self._value(words[j], skip) or 100) < 100:
                        n, j = n + self._value(words[j], skip), j + 1
                said.add(n)
                used |= set(range(i, j))
                i = j
            else:
                i += 1
        return said, used

    def _value(self, w: str, skip: frozenset[str]) -> int | None:
        if w in skip:
            return None
        return int(w) if w.isdecimal() else self.table.get(w)
