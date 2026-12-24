"""Bench for the ESP32 firmware: the compiled binary runs in the ESP32 emulator, wired to the Altivar simulator.

    host                                             emulated ESP32 (the .bin that would be flashed)
    AltivarModel <- Modbus RTU frames, TCP socket -> UART2 (the RS-485 port on a real board)
    this bench   <- one text line per message     -> UART0 (stands in for MQTT: the emulator has no radio)

The flash image is a file, so `power_cut()` kills the board and starts it again with the same flash.
Time runs 60x faster on both sides.
"""

from __future__ import annotations

import asyncio
import calendar
import contextlib
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from pymodbus import FramerType
from pymodbus.server import StartAsyncTcpServer
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.sim_server import build_device

FW = Path(__file__).resolve().parents[1] / "services" / "edge" / "firmware"
BUILD = FW / ".pio" / "build" / "emulated"
SCALE = 60


def find_qemu() -> str | None:
    cands = [os.getenv("ESP32_QEMU"), str(Path.home() / "tools/esp-qemu/qemu/bin/qemu-system-xtensa"),
             shutil.which("qemu-system-xtensa")]
    for c in cands:
        if c and Path(c).exists():
            out = subprocess.run([c, "-M", "help"], capture_output=True, text=True).stdout
            if "\nesp32 " in out:
                return c
    return None


def available() -> str | None:
    """Reason the bench cannot run, or None."""
    if not (BUILD / "firmware.bin").exists():
        return "firmware not built: cd services/edge/firmware && pio run -e emulated"
    return None if find_qemu() else "no emulator with an esp32 machine (set ESP32_QEMU)"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def flash_image(path: Path) -> None:
    """The same four parts at the same offsets that `pio run -t upload` writes."""
    boot_app0 = next((Path.home() / ".platformio/packages/framework-arduinoespressif32/tools/partitions").glob("boot_app0.bin"))
    img = bytearray(b"\xff" * (4 * 1024 * 1024))
    for off, f in ((0x1000, BUILD / "bootloader.bin"), (0x8000, BUILD / "partitions.bin"), (0xE000, boot_app0),
                   (0x10000, BUILD / "firmware.bin")):
        data = f.read_bytes()
        img[off:off + len(data)] = data
    path.write_bytes(img)


class Bench:
    def __init__(self, workdir: Path, pv_kw: float = 4.0):
        self.dir = workdir
        self.pv_kw = pv_kw
        t0 = time.monotonic()
        self.model = AltivarModel(pv_kw=lambda t: self.pv_kw, clock=lambda: t0 + (time.monotonic() - t0) * SCALE)
        from sinchai_devices import altivar_map as M
        self.model.regs[M.addr("ADD")] = 1
        self.log: list[str] = []
        self.messages: list[tuple[str, dict]] = []
        self.proc: subprocess.Popen | None = None
        self.modbus_port, self.uart_port = free_port(), free_port()
        self.boots = 0
        flash_image(self.dir / "flash.bin")
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._serve, daemon=True).start()
        self._srv = socket.create_server(("127.0.0.1", self.uart_port))
        self._sock: socket.socket | None = None

    # ------------------------------------------------ drive side
    def _serve(self) -> None:
        asyncio.set_event_loop(self._loop)

        async def main():
            async def ticker():
                while True:
                    self.model.tick()
                    await asyncio.sleep(0.05)
            self._loop.create_task(ticker())
            await StartAsyncTcpServer(context=build_device(self.model), address=("127.0.0.1", self.modbus_port),
                                      framer=FramerType.RTU)
        self._loop.run_until_complete(main())

    # ------------------------------------------------ board
    def power_on(self) -> None:
        log = (self.dir / f"qemu{self.boots}.log").open("w")  # noqa: SIM115 - the emulator writes to it until power_cut()
        self.proc = subprocess.Popen(
            [find_qemu(), "-nographic", "-machine", "esp32", "-nic", "none", "-monitor", "none",
             "-drive", f"file={self.dir / 'flash.bin'},if=mtd,format=raw",
             "-global", "driver=timer.esp32.timg,property=wdt_disable,value=true",
             "-serial", f"tcp:127.0.0.1:{self.uart_port}", "-serial", "null",
             "-serial", f"tcp:127.0.0.1:{self.modbus_port}"], stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        self._srv.settimeout(15)
        self._sock, _ = self._srv.accept()
        threading.Thread(target=self._read, args=(self._sock,), daemon=True).start()
        self.boots += 1
        self.wait(lambda: self.count("boot") >= self.boots, 40, "boot")

    def power_cut(self) -> None:
        self.proc.kill()
        self.proc.wait()

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.power_cut()
        self._srv.close()

    def _read(self, sock: socket.socket) -> None:
        f = sock.makefile("r", errors="replace")
        try:
            for line in f:
                line = line.rstrip()
                self.log.append(line)
                if line.startswith("@sinchai/"):
                    topic, _, body = line[1:].partition(" ")
                    with contextlib.suppress(json.JSONDecodeError):
                        self.messages.append((topic.rsplit("/", 1)[1], json.loads(body)))
        except OSError:
            pass

    # ------------------------------------------------ messages
    def send(self, kind: str, doc: dict) -> None:
        data = f"sinchai/P1/{kind} {json.dumps(doc, separators=(',', ':'))}\n".encode()
        for i in range(0, len(data), 32):  # a UART, not a socket: give the FIFO time to drain
            self._sock.sendall(data[i:i + 32])
            time.sleep(0.005)

    def cmd(self, **doc) -> None:
        self.send("cmd", doc)

    def set_clock(self, t: datetime) -> None:
        n = self.count("clock_set")
        self.cmd(type="time", local_epoch=calendar.timegm(t.timetuple()))
        self.wait(lambda: self.count("clock_set") > n, 15, "clock_set")

    def events(self, type_: str | None = None) -> list[dict]:
        return [m for k, m in self.messages if k == "event" and (type_ is None or m.get("type") == type_)]

    def telemetry(self) -> list[dict]:
        return [m for k, m in self.messages if k == "telemetry"]

    def count(self, type_: str) -> int:
        return len(self.events(type_))

    def wait(self, cond, timeout_s: float, what: str) -> None:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            if cond():
                return
            time.sleep(0.05)
        tail = "\n".join(self.log[-15:])
        raise AssertionError(f"timed out waiting for {what}; last lines:\n{tail}")
