"""Run the edge controller as a process: Modbus to the (simulated) drive, MQTT to the platform.

    uv run python -m sinchai_edge.run --pump P1 --drive tcp://localhost:5020 --mqtt localhost:1883
    uv run python -m sinchai_edge.run --pump P1 --serial-port /dev/ttyUSB0 --mqtt localhost:1883

The second line is for a drive on a serial cable (RS-485 adapter), with the format of the wiring plan: 8 data bits, even parity.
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
from queue import Empty, SimpleQueue

from sinchai_devices.adapter import AltivarModbusAdapter
from sinchai_devices.changeover import Changeover, SimContactors
from sinchai_devices.demo_clock import DemoClock
from sinchai_devices.flow_meter import RegisterFlowMeter
from sinchai_devices.sim_server import SIM_METER

from .controller import DEAF_S, LISTEN_EVERY_S, EdgeController, MqttUplink

KEEP_EVENTS = 200


class RealDay:
    def __init__(self, ec: EdgeController):
        self.ec = ec

    def now(self) -> datetime:
        return datetime.now()

    def step(self) -> None:
        self.ec.step(self.now())
        self.keep_short()

    def keep_short(self) -> None:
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

    def step(self) -> None:
        now = self.now()
        self.ec.step(now)
        if self.ec.waiting_ready:  # nobody stands at a simulated mill
            self.ec.press_ready(now, by="simulated helper")
        self.keep_short()

    def _begin(self, lap: str) -> None:
        ec = self.ec
        ec.finish_day(ec._last_ts)
        if ec.tripped:
            ec.acknowledge()
        for totals in (ec.delivered_m3, ec.kwh_by_booking, ec.run_start, ec.run_last, ec.drive_m3, ec.estimated, ec.switches):
            totals.clear()
        ec.budget_used_m3 = ec._underload_s = ec._low_s = 0.0
        ec._last_ts = ec._saved_at = ec._started_at = None
        ec._weak_sun_until.clear()
        ec._forget_ready()
        self.lap = lap
        ec._persist()
        if self.file:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(lap)


def connect_drive(url: str, serial_port: str | None = None, baudrate: int = 19200) -> AltivarModbusAdapter:
    host, port = url.removeprefix("tcp://").split(":")
    since = time.monotonic()
    while True:
        try:
            drive = AltivarModbusAdapter(host, int(port), serial_port=serial_port, baudrate=baudrate)
            drive.commission()
            return drive
        except Exception as e:  # noqa: BLE001 - the drive may start later than this computer
            print(f"waiting for drive: {e}", flush=True)
            # A drive that runs and hears us, but whose answers are lost, must be left alone long enough to stop by itself.
            time.sleep(2 if time.monotonic() - since < DEAF_S else LISTEN_EVERY_S)


def serve(inbox: SimpleQueue, seconds: float) -> None:
    """Handle messages as they come for this long. They wait here for the control loop, because the network runs in its own
    thread and two threads must not talk on the drive's cable at once."""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        try:
            handle, msg = inbox.get(timeout=left)
        except Empty:
            return
        try:
            handle(msg)
        except Exception as e:  # noqa: BLE001 - one bad message must not end the loop
            print(f"ignored a message: {type(e).__name__}: {e}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pump", default=os.getenv("PUMP_ID", "P1"))
    ap.add_argument("--drive", default=os.getenv("DRIVE_URL", "tcp://localhost:5020"))
    ap.add_argument("--serial-port", default=os.getenv("EDGE_SERIAL_PORT"), metavar="DEVICE",
                    help="the drive hangs on this serial cable, for example /dev/ttyUSB0; --drive is then not used")
    ap.add_argument("--baudrate", type=int, default=int(os.getenv("EDGE_BAUDRATE", "19200")),
                    help="speed of the serial cable, the same as TBR in the drive")
    ap.add_argument("--mqtt", default=os.getenv("MQTT_HOST", "localhost:1883"))
    ap.add_argument("--mqtt-ca", default=os.getenv("MQTT_CA"), metavar="FILE",
                    help="the broker's CA certificate: speak TLS, on port 8883 unless --mqtt names another")
    ap.add_argument("--state-dir", default=os.getenv("EDGE_STATE_DIR", "/tmp/sinchai-edge"))
    ap.add_argument("--period", type=float, default=2.0)
    ap.add_argument("--contactors", choices=("none", "simulated"), default=os.getenv("CONTACTORS", "none"),
                    help="simulated: this computer also switches the simulated drive between pump, mill and cutter. On a real "
                         "site the ESP32 firmware does this; here the pump is wired straight to the drive (none)")
    ap.add_argument("--water-meter", choices=("none", "simulated"), default=os.getenv("WATER_METER", "none"),
                    help="simulated: read the pulses of the simulated drive's water meter. On a real site the meter is wired to the "
                         "ESP32; without one the water is estimated from the drive (none)")
    ap.add_argument("--demo-clock", type=float, default=0.0, metavar="SPEED",
                    help="play the plan's day at this many times the real speed (0 = use the real date and time)")
    a = ap.parse_args()

    drive = connect_drive(a.drive, a.serial_port, a.baudrate)
    mh, _, mp = a.mqtt.partition(":")
    # The same development defaults as in services/api/sinchai_api/settings.py, so that a fresh copy runs without a .env file.
    up = MqttUplink(mh, int(mp or (8883 if a.mqtt_ca else 1883)), client_id=f"edge-{a.pump}", user=os.getenv("MQTT_USER") or "sinchai",
                    password=os.getenv("MQTT_PASSWORD") or "dev-only-password", ca=a.mqtt_ca)
    secret = (os.getenv("EDGE_SECRET") or "dev-only-secret").encode()
    output = Changeover(drive, SimContactors(), current=None) if a.contactors == "simulated" else None
    meter = RegisterFlowMeter(lambda: drive.read_register(SIM_METER)) if a.water_meter == "simulated" else None
    ec = EdgeController(a.pump, drive, secret, up, state_dir=Path(a.state_dir), output=output, flow_meter=meter,
                        bus_clock=time.monotonic, stop_seen=a.contactors == "simulated")  # nobody can press a simulated red button
    with contextlib.suppress(ValueError, KeyError, TypeError):  # a damaged file: the platform sends the plan again
        ec.load_cached_plan()
    day = DemoDay(ec, DemoClock(a.demo_clock)) if a.demo_clock > 0 else RealDay(ec)
    inbox: SimpleQueue = SimpleQueue()
    for topic, handle in (("plan", ec.receive_plan), ("cmd", lambda msg: ec.command(msg, day.now()))):
        up.subscribe(f"sinchai/{a.pump}/{topic}", lambda msg, handle=handle: inbox.put((handle, msg)))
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
        serve(inbox, min(a.period, 1.0) if ec.switching else a.period)


if __name__ == "__main__":
    main()
