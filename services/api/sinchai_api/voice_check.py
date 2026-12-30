"""Does the Sarvam key work, and does Saathi understand what comes back? Run: make voice-check

Saathi says a farmer's yes in each language, the recogniser writes it down, and the rule that guards every booking reads it.
Costs well under a rupee."""

from __future__ import annotations

import sys
import time

from sinchai_speech.sarvam import Sarvam, SpeechError

from .agents.consent import consent
from .settings import settings

SAID = {"hi": "हाँ, बुक कर दीजिए।", "mai": "हँ, बुक करू।", "bho": "हाँ, बुक कर दीं।", "en": "Yes, book it."}


def main() -> int:
    s = settings()
    if not s.sarvam_key:
        print("No key: put SARVAM_API_KEY=... into the file .env beside the Makefile (and SPEECH_PROVIDER=auto, or leave it out).")
        return 1
    v = Sarvam(s.sarvam_key, base_url=s.sarvam_base_url, voice=s.sarvam_voice, voice_en=s.sarvam_voice_en)
    good = True
    for lang, text in SAID.items():
        try:
            t0 = time.monotonic()
            sound = v.speak(text, lang)
            t1 = time.monotonic()
            heard = v.hear(sound, "audio/mpeg", lang)
            t2 = time.monotonic()
        except SpeechError as e:
            print(f"{lang:4} {e}")
            return 1
        yes = consent(heard, "book_slot") == "yes"
        good &= yes
        print(f"{lang:4} said {text}  heard {heard}  {'counts as a yes' if yes else 'NOT a clear yes: Saathi would ask again'}"
              f"  (speaking {t1 - t0:.1f} s, hearing {t2 - t1:.1f} s)")
    return 0 if good else 2


if __name__ == "__main__":
    sys.exit(main())
