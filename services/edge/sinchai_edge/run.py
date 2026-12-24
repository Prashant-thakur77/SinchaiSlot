"""Run the edge controller as a process: Modbus to the (simulated) drive, MQTT to the platform.

    uv run python -m sinchai_edge.run --pump P1 --drive tcp://localhost:5020 --mqtt localhost:1883

With --demo-clock 60 the plan's own day passes at 60 times the real speed, over and over, whatever the date is today.
Start the drive simulator with the same --speed, so its sun is at the same time of day.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import time
from datetime import date, datetime
from pathlib import Path

from sinchai_devices.adapter import AltivarModbusAdapter
from sinchai_devices.demo_clock import DemoClock

from .controller import EdgeController, MqttUplink

KEEP_EVENTS = 200


class RealDay:
    def __init__(self, ec: EdgeController):
        self.ec = ec

    def now(self) -> datetime:
        return datetime.now()

    def step(self) -> None:
        self.ec.step(self.now())
        del self.ec.events[:-KEEP_EVENTS]  # they are in the outbox; this list only shows the latest


class DemoDay(RealDay):
    """The day of the plan, played again and again. Each time it begins the day's totals start at zero, as they would on
    a new morning. The platform has receipts for this day already, so the repeats add none."""

    def __init__(self, ec: EdgeController, clock: DemoClock):
        super().__init__(ec)
        self.clock = clock
        self.file = ec.state_dir / "demo_lap.txt" if ec.state_dir else None
        self.lap = self.file.read_text() if self.file and self.file.exists() else ""

    def now(self) -> datetime:
        plan = self.ec.plan
        day = date.fromisoformat(plan.slots[0].start[:10]) if plan and plan.slots else date.today()
        n, now = self.clock.read(day)
        lap = f"{day} {n}"
        if lap != self.lap:
            self._begin(lap)
        return now

    def _begin(self, lap: str) -> None:
        ec = self.ec
        if ec._last_ts is not None:
            ec.finish_day(ec._last_ts)
        if ec.tripped:
            ec.acknowledge()
        for totals in (ec.delivered_m3, ec.kwh_by_booking, ec.run_start, ec.switches):
            totals.clear()
        ec.budget_used_m3 = ec._underload_s = ec._low_s = 0.0
        ec._last_ts = ec._saved_at = ec._started_at = None
        ec._mill_off_until = ""
        self.lap = lap
        ec._persist()
        if self.file:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(lap)


def connect_drive(url: str) -> AltivarModbusAdapter:
    host, port = url.removeprefix("tcp://").split(":")
    while True:
        try:
            drive = AltivarModbusAdapter(host, int(port))
            drive.commission()
            return drive
        except Exception as e:  # noqa: BLE001 - the drive may start later than this computer
            print(f"waiting for drive: {e}", flush=True)
            time.sleep(2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pump", default=os.getenv("PUMP_ID", "P1"))
    ap.add_argument("--drive", default=os.getenv("DRIVE_URL", "tcp://localhost:5020"))
    ap.add_argument("--mqtt", default=os.getenv("MQTT_HOST", "localhost:1883"))
    ap.add_argument("--state-dir", default=os.getenv("EDGE_STATE_DIR", "/tmp/sinchai-edge"))
    ap.add_argument("--period", type=float, default=2.0)
    ap.add_argument("--demo-clock", type=float, default=0.0, metavar="SPEED",
                    help="play the plan's day at this many times the real speed (0 = use the real date and time)")
    a = ap.parse_args()

    drive = connect_drive(a.drive)
    mh, _, mp = a.mqtt.partition(":")
    up = MqttUplink(mh, int(mp or 1883), client_id=f"edge-{a.pump}")
    secret = (os.getenv("EDGE_SECRET") or "dev-only-secret").encode()
    ec = EdgeController(a.pump, drive, secret, up, state_dir=Path(a.state_dir))
    with contextlib.suppress(ValueError, KeyError, TypeError):  # a damaged file: the platform sends the plan again
        ec.load_cached_plan()
    day = DemoDay(ec, DemoClock(a.demo_clock)) if a.demo_clock > 0 else RealDay(ec)
    up.subscribe(f"sinchai/{a.pump}/plan", ec.receive_plan)

    def on_cmd(msg: dict) -> None:
        if msg.get("type") == "unlock":
            ec.enter_code(msg["booking_id"], msg["code"])
        elif msg.get("type") == "stop":
            drive.stop()
        elif msg.get("type") == "reset_fault":
            ec.acknowledge(day.now())

    up.subscribe(f"sinchai/{a.pump}/cmd", on_cmd)
    print(f"edge {a.pump} running", flush=True)
    last = ""
    while True:
        try:
            day.step()
            last = ""
        except Exception as e:  # noqa: BLE001 - keep the field device alive; say it once and go on
            if str(e) != last:
                print(f"step error: {e}", flush=True)
            last = str(e)
        time.sleep(a.period)


if __name__ == "__main__":
    main()
