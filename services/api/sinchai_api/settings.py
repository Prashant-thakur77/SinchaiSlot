"""Runtime settings. Every external service is optional; with no keys the whole platform runs on
local simulators (docs/decisions/0004-adapters-and-simulators.md)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
DEMO_TOKEN = "dev-operator-token"  # public on purpose: works on a developer's machine and inside a visitor's own village
DEMO_SECRET = "dev-only-secret"
DEMO_MQTT_PASSWORD = "dev-only-password"
log = logging.getLogger("sinchai.settings")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    database_url: str = f"sqlite:///{ROOT / 'data_cache' / 'sinchaislot.db'}"
    redis_url: str | None = None
    mqtt_host: str | None = None
    mqtt_port: int = 1883
    mqtt_user: str = "sinchai"  # the broker lets nobody in without a name and a password
    mqtt_password: str = DEMO_MQTT_PASSWORD

    # LLM: "rules" (offline, default) or "anthropic" (needs ANTHROPIC_API_KEY or an ant auth profile)
    llm_provider: str = "rules"
    anthropic_model: str = "claude-opus-5-5"

    # Speech: "auto" (calls with a real voice through Sarvam AI when there is a SARVAM_API_KEY, else "text"), "sarvam",
    # "text" (offline passthrough) or "http" (a hosted Indic ASR/TTS endpoint)
    speech_provider: str = "auto"
    sarvam_api_key: str | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"  # another one only for tests/fake_sarvam.py
    sarvam_voice: str = "shubh_hi_customer"  # reads Hindi, and Maithili and Bhojpuri too
    sarvam_voice_en: str = "dev_en_conversational"
    speech_asr_url: str | None = None
    speech_tts_url: str | None = None
    speech_api_key: str | None = None

    # Channels: "sim" (local simulators) or provider adapters
    ivr_provider: str = "sim"
    ivr_api_url: str | None = None
    ivr_api_key: str | None = None
    whatsapp_provider: str = "sim"
    whatsapp_token: str | None = None
    whatsapp_phone_id: str | None = None
    upi_vpa: str = "sinchaislot@testbank"  # test mode only, never a real VPA by default

    app_env: str = "dev"  # "production" switches off the public demo token in the shared village
    edge_secret: str = DEMO_SECRET
    ledger_key: str | None = None  # seals receipts; made from EDGE_SECRET when not set
    api_token: str = DEMO_TOKEN  # bearer token for operator / funder routes
    rate_limit_per_min: int = 120
    demo_speed: float = 1.0
    keep_day: bool = True  # after a restart the shared village goes on where it was; False begins its day again
    max_villages: int = 40  # private demo villages kept open at once (about 15 MB of disk each)
    live_sky: bool = True  # fetch today's real forecast for the site once an hour; off in the tests
    pump_id: str = "P1"
    bench_usb: str = ""  # Harsh's boards, only listened to: "auto", the port of ESP32 A, or "replay" to rehearse (bench_usb.py)
    bench: bool = False  # a real small pump on two ESP32 boards plays pump P1 (docs/bench.md); needs MQTT_HOST

    def ledger_secret(self) -> bytes:
        """The key that seals receipts. Whoever holds it can check and also write them; see sinchai_rasid.integrity."""
        return (self.ledger_key or "").encode() or hmac.digest(self.edge_secret.encode(), b"rasid ledger", hashlib.sha256)

    @property
    def sarvam_key(self) -> str | None:
        """The key when calls are to have a real voice, else None."""
        return (self.sarvam_api_key or "").strip() or None if self.speech_provider in ("auto", "sarvam") else None

    @property
    def public_ledger_key(self) -> bool:
        """True while receipts are sealed with the key that is printed in this repository."""
        return not self.ledger_key and self.edge_secret == DEMO_SECRET


def check(s: Settings) -> Settings:
    """In production nobody gets in with a token that is printed in this repository. A line left empty in .env means the default."""
    s.edge_secret = s.edge_secret or DEMO_SECRET
    s.mqtt_user, s.mqtt_password = s.mqtt_user or "sinchai", s.mqtt_password or DEMO_MQTT_PASSWORD
    if not s.api_token.strip():
        s.api_token = DEMO_TOKEN if s.app_env != "production" else ""
    if s.app_env == "production":
        if s.api_token in ("", DEMO_TOKEN):
            s.api_token = secrets.token_urlsafe(32)
            log.warning("API_TOKEN is not set: a random one was made for this run, so the operator routes of the shared "
                        "village are closed. Set API_TOKEN to use them.")
        if s.edge_secret == DEMO_SECRET:
            log.warning("EDGE_SECRET is not set: plans, unlock codes and receipt seals use the key printed in the repository.")
        if s.mqtt_host and s.mqtt_password == DEMO_MQTT_PASSWORD:
            log.warning("MQTT_PASSWORD is not set: the broker takes the password printed in the repository.")
    return s


@lru_cache(maxsize=1)
def settings() -> Settings:
    return check(Settings())
