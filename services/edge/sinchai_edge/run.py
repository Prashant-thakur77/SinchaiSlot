"""Run the edge controller as a process: Modbus to the (simulated) drive, MQTT to the platform.

    uv run python -m sinchai_edge.run --pump P1 --drive tcp://localhost:5020 --mqtt localhost:1883
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime
from pathlib import Path

from sinchai_devices.adapter import AltivarModbusAdapter, DriveAdapter
from sinchai_devices.edge_kit import EdgeKitAdapter, SimThirdPartyController

from .controller import EdgeController, MqttUplink


def make_adapter(adapter: str, drive_url: str = "tcp://localhost:5020", serial_port: str | None = None,
                 baudrate: int = 19200, with_flow_meter: bool = False) -> DriveAdapter:
    """Build either the native Altivar Solar adapter (TCP/RTU) or the controller-agnostic Edge kit."""
    if adapter == "edge-kit-sim":
        import math
        import time

        t0 = time.monotonic()
        # Clear-day solar envelope around noon when run standalone for simulator testing.
        ctl = SimThirdPartyController(
            pv_kw=lambda t: max(0.0, 4.5 * math.sin(min(math.pi, max(0.1, ((t - t0) % 3600) / 3600 * math.pi)))),
            clock=time.monotonic,
        )
        return EdgeKitAdapter(meter=ctl, relay=ctl, flow=ctl if with_flow_meter else None)
    if adapter == "altivar-rtu" or serial_port:
        return AltivarModbusAdapter(serial_port=serial_port or "/dev/ttyUSB0", baudrate=baudrate)
    host, port = drive_url.removeprefix("tcp://").split(":")
    return AltivarModbusAdapter(host, int(port))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pump", default=os.getenv("PUMP_ID", "P1"))
    ap.add_argument("--adapter", choices=["altivar-tcp", "altivar-rtu", "edge-kit-sim"],
                    default=os.getenv("EDGE_ADAPTER", "altivar-tcp"))
    ap.add_argument("--drive", default=os.getenv("DRIVE_URL", "tcp://localhost:5020"))
    ap.add_argument("--serial-port", default=os.getenv("EDGE_SERIAL_PORT"))
    ap.add_argument("--baudrate", type=int, default=int(os.getenv("EDGE_BAUDRATE", "19200")))
    ap.add_argument("--with-flow-meter", action="store_true",
                    default=os.getenv("EDGE_FLOW_METER", "").lower() in ("1", "true", "yes"))
    ap.add_argument("--mqtt", default=os.getenv("MQTT_HOST", "localhost:1883"))
    ap.add_argument("--state-dir", default=os.getenv("EDGE_STATE_DIR", "/tmp/sinchai-edge"))
    ap.add_argument("--period", type=float, default=2.0)
    a = ap.parse_args()

    drive = None
    while drive is None:
        try:
            drive = make_adapter(a.adapter, a.drive, a.serial_port, a.baudrate, a.with_flow_meter)
        except ConnectionError:
            print("waiting for drive...", flush=True)
            time.sleep(2)
    mh, mp = a.mqtt.split(":")
    up = MqttUplink(mh, int(mp), client_id=f"edge-{a.pump}")
    secret = os.getenv("EDGE_SECRET", "dev-only-secret").encode()
    ec = EdgeController(a.pump, drive, secret, up, state_dir=Path(a.state_dir))
    ec.load_cached_plan()
    up.subscribe(f"sinchai/{a.pump}/plan", ec.receive_plan)

    def on_cmd(msg: dict) -> None:
        if msg.get("type") == "unlock":
            ec.enter_code(msg["booking_id"], msg["code"])
        elif msg.get("type") == "stop":
            drive.stop()
        elif msg.get("type") == "reset_fault":
            drive.reset_fault()
            ec.tripped = None

    up.subscribe(f"sinchai/{a.pump}/cmd", on_cmd)
    print(f"edge {a.pump} running", flush=True)
    while True:
        try:
            ec.step(datetime.now())
        except Exception as e:  # keep the field device alive; report and continue
            print(f"step error: {e}", flush=True)
        time.sleep(a.period)


if __name__ == "__main__":
    main()
