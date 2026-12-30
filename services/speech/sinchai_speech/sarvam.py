"""Saathi's ears and voice on a call: Sarvam AI (https://docs.sarvam.ai), Saaras for hearing and Bulbul for speaking.

  hearing    Hindi, Maithili and English have a recogniser of their own. Bhojpuri has none, so the Hindi one listens.
  speaking   Bulbul has no Maithili or Bhojpuri voice, so a Hindi voice reads both; all three share the script.

What was said once is kept on disk under its text and its voice, so a rehearsed call costs nothing the second time and
is there when the network of the hall is not.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

log = logging.getLogger("sinchai.speech")

HEARS = {"hi": "hi-IN", "mai": "mai-IN", "bho": "hi-IN", "en": "en-IN"}
SPEAKS = {"hi": "hi-IN", "mai": "hi-IN", "bho": "hi-IN", "en": "en-IN"}
MAX_AUDIO = 2_000_000  # bytes; the service takes 30 seconds, which is far less in any format a browser records


class SpeechError(Exception):
    """The voice service did not do it. The message is one a person at the screen can act on."""


def for_voice(text: str, language: str) -> str:
    """The sentence as it is read out. Booking numbers and codes are said digit by digit, and English times as people say them."""
    text = re.sub(r"\b([A-Z]+)(\d{4,})\b", lambda m: f"{' '.join(m[1])} {' '.join(m[2])}", text)
    text = re.sub(r"(?<![\d.,])\d{5,}(?![\d.,]*\d)", lambda m: " ".join(m[0]), text)
    if language == "en":
        text = re.sub(r"\bRs\.? ?(\d[\d,.]*\d|\d)", r"\1 rupees", text)
        text = re.sub(r"(\d\d:\d\d)-(?=\d\d:\d\d)", r"\1 to ", text)
        text = re.sub(r"\b([01]\d|2[0-3]):([0-5]\d)\b", _spoken_time, text)
    return text


def _spoken_time(m: re.Match) -> str:
    h = int(m[1])
    return f"{(h + 11) % 12 + 1}{'' if m[2] == '00' else ':' + m[2]} {'am' if h < 12 else 'pm'}"


@dataclass
class Sarvam:
    api_key: str
    keep_in: Path | None = None
    base_url: str = "https://api.sarvam.ai"
    asr_model: str = "saaras:v4"
    tts_model: str = "bulbul:v4-flash"
    voice: str = "shubh_hi_customer"
    voice_en: str = "dev_en_conversational"
    pace: float = 0.95
    timeout_s: float = 20.0
    trouble: str | None = field(default=None, init=False)  # why the last request failed, None once one works again

    def hear(self, audio: bytes, mime: str = "audio/wav", language: str = "hi") -> str:
        """What was said, or an empty string for silence. No list of expected words (`keyterms`) goes with it: tried on Maithili
        it helped nowhere, and wrote "kattha" where nobody had said it."""
        mime = mime.split(";")[0].strip()
        r = self._post("/speech-to-text", files={"file": (f"answer.{mime.split('/')[-1]}", audio, mime)},
                       data={"model": self.asr_model, "mode": "transcribe", "language_code": HEARS.get(language, "hi-IN")})
        return str(r.get("transcript") or "").strip()

    def speak(self, text: str, language: str = "hi") -> bytes:
        """The sentence as MP3."""
        body = {"text": for_voice(text, language)[:2500], "language_code": SPEAKS.get(language, "hi-IN"), "model": self.tts_model,
                "speaker": self.voice_en if language == "en" else self.voice, "pace": self.pace, "speech_sample_rate": 24000,
                "output_audio_codec": "mp3"}
        kept = self._kept(body)
        if kept and kept.exists():
            return kept.read_bytes()
        audios = self._post("/text-to-speech", json=body).get("audios") or []
        audio = base64.b64decode(audios[0]) if audios else b""
        if not audio:
            raise SpeechError("The voice service sent no sound.")
        if kept:
            self._keep(kept, audio)
        return audio

    def _kept(self, body: dict) -> Path | None:
        name = hashlib.sha256((self.base_url + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:32]
        return self.keep_in / f"{name}.mp3" if self.keep_in else None

    def _keep(self, path: Path, audio: bytes) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(f".{time.time_ns()}.part")
            part.write_bytes(audio)
            part.replace(path)
        except OSError as e:  # a full or read-only disk costs the copy, never the call
            log.warning("the sound was not kept: %s", e)

    def _post(self, path: str, **kw) -> dict:
        """One try more when the service is busy: a caller waits a second longer, but not for ever."""
        for last in (False, True):
            try:
                r = httpx.post(self.base_url + path, headers={"api-subscription-key": self.api_key}, timeout=self.timeout_s, **kw)
            except httpx.HTTPError as e:
                if last or isinstance(e, httpx.TimeoutException):
                    raise self._failed("The voice service cannot be reached. Check the internet connection.", type(e).__name__) from e
                continue
            if r.status_code in (429, 500, 502, 503) and not last:
                time.sleep(0.6)
                continue
            if r.is_success:
                self.trouble = None
                return r.json()
            raise self._failed({
                401: "Sarvam does not know this key. Check SARVAM_API_KEY in .env.",
                403: "Sarvam does not know this key. Check SARVAM_API_KEY in .env.",
                402: "The Sarvam credits are used up.",
                429: "Sarvam gets too many requests from this key just now. Try again in a minute.",
            }.get(r.status_code, "The voice service could not do this."), f"{r.status_code} {r.text[:300]}")
        raise AssertionError("not reached")

    def _failed(self, say: str, why: str) -> SpeechError:
        self.trouble = say
        log.warning("sarvam: %s (%s)", say, why)
        return SpeechError(say)
