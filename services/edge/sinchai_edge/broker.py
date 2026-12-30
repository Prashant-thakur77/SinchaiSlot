"""The message broker of the bench, in Python, so that a laptop needs neither Docker nor Mosquitto at the venue.

    uv run python -m sinchai_edge.broker --port 1883        name and password from MQTT_USER and MQTT_PASSWORD

It listens on every network of the laptop, because the boards come over Wi-Fi, and lets nobody in without the password. It is for
the table; docker compose and a real site use Mosquitto.
"""

from __future__ import annotations

import argparse
import asyncio
import hmac
import logging
import os
import signal
from dataclasses import dataclass, field
from typing import Any

from amqtt.broker import Broker
from amqtt.plugins.base import BaseAuthPlugin

log = logging.getLogger("sinchai.broker")


class PasswordPlugin(BaseAuthPlugin):
    """One name and one password for everybody at the bench."""

    @dataclass
    class Config:
        user: str = field(default="")
        password: str = field(default="")

    async def authenticate(self, *, session: Any) -> bool:
        given = [str(x or "").encode() for x in (session.username, session.password)]
        good = [x.encode() for x in (self.config.user, self.config.password)]
        ok = bool(good[1]) and all([hmac.compare_digest(a, b) for a, b in zip(given, good, strict=True)])
        log.info("%s %s", session.client_id, "connected" if ok else "refused: wrong name or password")
        return ok


def config(port: int, user: str, password: str, host: str = "0.0.0.0") -> dict:  # noqa: S104 - the boards come from outside
    return {"listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}", "max_connections": 50}}, "timeout_disconnect_delay": 2,
            "plugins": {f"{PasswordPlugin.__module__}.{PasswordPlugin.__qualname__}": {"user": user, "password": password}}}


async def serve(port: int, user: str, password: str) -> None:
    broker = Broker(config(port, user, password))
    await broker.start()
    over = asyncio.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(s, over.set)
    print(f"broker on port {port}", flush=True)
    await over.wait()
    await broker.shutdown()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT") or 1883))
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="broker: %(message)s")
    log.setLevel(logging.INFO)
    # The same names and defaults as in services/api/sinchai_api/settings.py.
    asyncio.run(serve(a.port, os.getenv("MQTT_USER") or "sinchai", os.getenv("MQTT_PASSWORD") or "dev-only-password"))


if __name__ == "__main__":
    # by its full name, so that the plugin has the name under which the broker looks for it
    from sinchai_edge.broker import main as run

    run()
