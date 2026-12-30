"""Both boards of the bench as one program, to try the page and to rehearse while the hardware is being built.

    uv run python -m sinchai_edge.bench_twin --mqtt localhost:1883

The controller is the Python one that speaks the same protocol as the ESP32 firmware, on the simulated Altivar, by the real clock. It
says `board: simulated` in every message, and the page shows that. Water and current are made up here from the speed.
The keypad is this window: type a code and press Enter. `dry` and `wet` move the float switch, `0` is the reset at the machine.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
import threading
import time
from datetime import UTC, datetime
from queue import SimpleQueue
from zoneinfo import ZoneInfo

from sinchai_devices.adapter import InProcessAltivar
from sinchai_devices.altivar_model import AltivarModel

from .controller import EdgeController, EdgePlan, MqttUplink, Uplink
from .run import serve

IST = ZoneInfo("Asia/Kolkata")
ML_MIN = 1200.0  # at full speed


def _tick() -> float:
    return time.monotonic()


class Twin:
    def __init__(self, uplink: Uplink, secret: bytes, pump_id: str = "P1"):
        self.model = AltivarModel(pv_kw=lambda t: 5.0)
        self.up, self.pump_id = uplink, pump_id
        self.ec = EdgeController(pump_id, InProcessAltivar(self.model), secret, uplink)
        self.litres: dict[str, float] = {}
        self.last_run: str | None = None
        self.skew = 0.0  # a clock that the app has set
        self._last = _tick()

    def now(self) -> datetime:
        return datetime.fromtimestamp(time.time() + self.skew, IST).replace(tzinfo=None)

    def on_cmd(self, msg: dict) -> None:
        if msg.get("type") == "time" and isinstance(msg.get("local_epoch"), int):
            self.skew = msg["local_epoch"] - datetime.now(IST).replace(tzinfo=UTC).timestamp()
            return
        self.ec.command(msg, self.now())

    def dry(self, on: bool) -> None:
        """The float says that the well is empty: the drive stops at once and says so, as board B does."""
        self.model.set_dry_run(on)

    def typed(self, text: str) -> None:
        if text in ("dry", "wet"):
            self.dry(text == "dry")
        elif text == "0":
            self.ec.acknowledge(self.now())
        elif text:
            self.ec.enter_code_any(text)

    def step(self) -> None:
        t = _tick()
        dt, self._last = min(t - self._last, 5.0), t
        ec, a = self.ec, self.ec.active
        if a and a.booking_id:
            self.last_run = a.booking_id
        if a and a.booking_id and self.model.flow_m3h > 0:
            self.litres[a.booking_id] = self.litres.get(a.booking_id, 0.0) + self.model.freq_hz / 50 * ML_MIN * dt / 60 / 1000
        if self.model.dry_run and self.model.freq_hz > 0:
            self.model.inject_fault("ULF")
        ec.step(self.now())
        self.up.publish(f"sinchai/{self.pump_id}/bench", self.reading())

    def reading(self) -> dict:
        ec, now = self.ec, self.now().isoformat(timespec="minutes")
        slot = next((s for s in (ec.plan or EdgePlan(self.pump_id, 0, [], 0.0)).slots if s.kind == "water" and now < s.end), None)
        running = ec.active is not None
        phase = "stopped" if ec.held or ec.tripped else "running" if running else "idle" if slot is None else "waiting" if slot.paid else "locked"
        n = self.model.freq_hz / 50
        out = {"pump_id": self.pump_id, "board": "simulated", "phase": phase, "clock": True, "plan_version": ec.plan.version if ec.plan else None,
               "stop_n": ec.stop_n, "held": ec.held, "float_water": not self.model.dry_run, "float_fitted": True, "flow_fitted": True,
               "ma": round(300 * n), "mv": 5000, "ml_min": round(ML_MIN * n) if not self.model.dry_run else 0, "pwm_pct": round(100 * n)}
        if ec.tripped:
            out["tripped"] = ec.tripped
        if slot is not None and slot.booking_id:
            out |= {"booking_id": slot.booking_id, "litres": round(self.litres.get(slot.booking_id, 0.0), 3)}
        if self.last_run:
            out["last"] = {"booking_id": self.last_run, "litres": round(self.litres.get(self.last_run, 0.0), 3)}
        return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mqtt", default=f"{os.getenv('MQTT_HOST') or 'localhost'}:{os.getenv('MQTT_PORT') or 1883}")
    a = ap.parse_args()
    host, _, port = a.mqtt.partition(":")
    up = MqttUplink(host, int(port or 1883), client_id="edge-P1", user=os.getenv("MQTT_USER") or "sinchai",
                    password=os.getenv("MQTT_PASSWORD") or "dev-only-password")
    twin = Twin(up, (os.getenv("EDGE_SECRET") or "dev-only-secret").encode())
    inbox: SimpleQueue = SimpleQueue()
    for topic, handle in (("plan", twin.ec.receive_plan), ("cmd", twin.on_cmd)):
        up.subscribe(f"sinchai/P1/{topic}", lambda msg, handle=handle: inbox.put((handle, msg)))

    def keypad() -> None:
        with contextlib.suppress(ValueError, OSError):
            for line in sys.stdin:
                inbox.put((twin.typed, line.strip().rstrip("#")))

    threading.Thread(target=keypad, daemon=True).start()
    print("simulated bench: type the code of a booking here, as on the keypad", flush=True)
    while True:
        twin.step()
        serve(inbox, 0.5)


if __name__ == "__main__":
    main()
