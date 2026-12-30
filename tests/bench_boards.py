"""Both boards of the bench in the ESP32 emulator, joined by their RS-485 ports:

    this program -> UART0 of A (stands in for MQTT)      A UART2 <- Modbus RTU -> UART2 B      this program -> UART0 of B (its console)

The binaries are the ones of services/edge/bench built as *_emulated: no radio, display, keypad, pump or sensors, the rest is the code
that is loaded into the real boards. Time is real time here.
"""

from __future__ import annotations

import contextlib
import json
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from firmware_bench import find_qemu, free_port

BENCH = Path(__file__).resolve().parents[1] / "services" / "edge" / "bench"
SECRET = "test-secret"


def sources(env: str) -> list[Path]:
    if env == "drive_emulated":
        return [BENCH / "src" / "drive.cpp", BENCH / "platformio.ini"]
    fw = BENCH.parent / "firmware"
    return [BENCH / "src" / "controller.cpp", BENCH / "platformio.ini", *(BENCH / "controller").glob("*.h"), *(fw / "src").glob("*"), *(fw / "include").glob("*")]


def available() -> str | None:
    for env in ("controller_emulated", "drive_emulated"):
        image = BENCH / ".pio" / "build" / env / "firmware.bin"
        if not image.exists() or image.stat().st_mtime < max(f.stat().st_mtime for f in sources(env)):
            return f"{env} is not built from the code as it is now: make bench-check"
    return None if find_qemu() else "no emulator with an esp32 machine (set ESP32_QEMU)"


def flash_image(env: str) -> bytes:
    build = BENCH / ".pio" / "build" / env
    boot_app0 = next((Path.home() / ".platformio/packages/framework-arduinoespressif32/tools/partitions").glob("boot_app0.bin"))
    img = bytearray(b"\xff" * (4 * 1024 * 1024))
    for off, f in ((0x1000, build / "bootloader.bin"), (0x8000, build / "partitions.bin"), (0xE000, boot_app0), (0x10000, build / "firmware.bin")):
        data = f.read_bytes()
        img[off:off + len(data)] = data
    return bytes(img)


class Board:
    """One emulated ESP32. Its flash stays while the power is off."""

    def __init__(self, env: str, uart2: str, folder: Path):
        self.flash, self.uart2 = folder / f"{env}.bin", uart2
        self.flash.write_bytes(flash_image(env))
        self.log: list[str] = []
        self.proc: subprocess.Popen | None = None
        self.sock: socket.socket | None = None

    def on(self) -> None:
        with socket.create_server(("127.0.0.1", 0)) as srv:
            srv.settimeout(20)
            self.proc = subprocess.Popen(
                [find_qemu(), "-nographic", "-machine", "esp32", "-nic", "none", "-monitor", "none", "-drive", f"file={self.flash},if=mtd,format=raw",
                 "-global", "driver=timer.esp32.timg,property=wdt_disable,value=true",
                 "-serial", f"tcp:127.0.0.1:{srv.getsockname()[1]}", "-serial", "null", "-serial", self.uart2],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.sock, _ = srv.accept()
        threading.Thread(target=self._read, args=(self.sock,), daemon=True).start()

    def _read(self, sock: socket.socket) -> None:
        with contextlib.suppress(OSError, ValueError), sock.makefile("r", errors="replace") as f:
            for line in f:
                self.log.append(line.rstrip())

    def off(self) -> None:
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc = None
        if self.sock:
            self.sock.close()
            self.sock = None

    def write(self, data: bytes) -> None:
        for i in range(0, len(data), 32):  # a UART, not a socket: give the FIFO time to drain
            self.sock.sendall(data[i:i + 32])
            time.sleep(0.005)

    def wait(self, what, seconds: float, why: str):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if got := what():
                return got
            if self.proc and self.proc.poll() is not None:
                raise AssertionError(f"the emulator ended while waiting for {why}")
            time.sleep(0.05)
        raise AssertionError(f"timed out waiting for {why}; last lines:\n" + "\n".join(self.log[-25:]))


class Boards:
    def __enter__(self) -> Boards:
        self._folder = tempfile.TemporaryDirectory()
        folder, cable = Path(self._folder.name), free_port()
        self.b = Board("drive_emulated", f"tcp:127.0.0.1:{cable},server=on,wait=off", folder)
        self.a = Board("controller_emulated", f"tcp:127.0.0.1:{cable}", folder)
        try:
            self.b.on()
            self.b.wait(lambda: any("Bench drive starts" in x for x in self.b.log), 60, "board B to start")
            self.a.on()
            self.a.wait(lambda: self.events("boot"), 60, "board A to start")
            self.ask("provisioned", type="provision", secret=SECRET, contactors=False, litres=0.001)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self.a.off()
        self.b.off()
        self._folder.cleanup()

    def messages(self, kind: str) -> list[dict]:
        out = []
        for x in list(self.a.log):
            topic, _, body = x.partition(" ")
            if topic == f"@sinchai/P1/{kind}":
                with contextlib.suppress(json.JSONDecodeError):
                    out.append(json.loads(body))
        return out

    def events(self, type_: str) -> list[dict]:
        return [e for e in self.messages("event") if e.get("type") == type_]

    def bench(self) -> dict:
        return (self.messages("bench") or [{}])[-1]

    def send(self, kind: str, msg: dict) -> None:
        self.a.write(b"\n" + f"sinchai/P1/{kind} ".encode() + json.dumps(msg, separators=(",", ":")).encode() + b"\n")

    def ask(self, event: str, **cmd) -> None:
        n = len(self.events(event))
        self.send("cmd", cmd)
        self.a.wait(lambda: len(self.events(event)) > n, 10, event)

    def console(self, line: str) -> None:
        self.b.write(line.encode() + b"\n")

    def pump(self) -> int:
        """PWM of the pump in %, as board B says it on its own console."""
        n = len(self.b.log)
        self.console("status")
        line = self.b.wait(lambda: next((x for x in self.b.log[n:] if x.startswith("state ")), None), 5, "the console of B")
        return int(line.rsplit("PWM ", 1)[1].split()[0])
