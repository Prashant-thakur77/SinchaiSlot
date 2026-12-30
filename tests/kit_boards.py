"""Harsh's two boards on this computer: his sketches from Kit/firmware, compiled unchanged against tests/kit_shim and joined by their cable.
Time is the test's own, so ten seconds of pump take a moment. Kit/ is his folder; without it, or without a C++ compiler, these tests are skipped."""

from __future__ import annotations

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT, SHIM = ROOT / "Kit" / "firmware", ROOT / "tests" / "kit_shim"
CXX = shutil.which("clang++") or shutil.which("g++")
WHY_NOT = None if KIT.exists() and CXX else "needs Harsh's kit in Kit/ and a C++ compiler"


@lru_cache
def build(sketch: str, folder: str) -> str:
    out = f"{folder}/{sketch}"
    subprocess.run([CXX, "-std=c++17", "-w", "-O1", f"-I{SHIM}", f'-DSKETCH="{KIT / sketch / sketch}.ino"', "-x", "c++", str(SHIM / "run.cpp"), "-o", out], check=True)
    return out


class Board:
    def __init__(self, program: str):
        self.p = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def step(self, ms: int, usb: bytes = b"", cable: bytes = b"", **world) -> tuple[bytes, bytes, int]:
        self.p.stdin.write(f"{ms} {usb.hex() or '-'} {cable.hex() or '-'} {' '.join(f'{k}={v}' for k, v in world.items())}\n")
        self.p.stdin.flush()
        a, b, pwm = self.p.stdout.readline().split()
        return *(b"" if x == "-" else bytes.fromhex(x) for x in (a, b)), int(pwm)


class Table:
    """`lines` gets each line that board A prints on USB, as it comes; `b_usb` is what Harsh sees in the monitor of board B."""

    def __init__(self, folder: str, lines, sketch: str = "PumpTest10s"):
        self.a, self.b = Board(build("ControllerA", folder)), Board(build(sketch, folder))
        self.lines, self.ms, self.pwm, self.b_usb = lines, 0, 0, ""
        self.cable, self.cut = True, False  # A to B; the USB cable of A
        self._ab = self._ba = self._rest = b""
        self._a_world, self._b_world, self._b_keys = {}, {}, b""

    def run(self, seconds: float) -> None:
        for _ in range(int(seconds * 100)):
            usb, ab, _ = self.a.step(10, cable=self._ba, **self._a_world)
            out, ba, self.pwm = self.b.step(10, self._b_keys, self._ab, **self._b_world)
            self._a_world, self._b_world, self._b_keys = {}, {}, b""
            self._ab, self._ba = (ab, ba) if self.cable else (b"", b"")
            self.b_usb += out.decode()
            self.ms += 10
            *whole, self._rest = (self._rest + usb).split(b"\n")
            for x in whole:
                if not self.cut:
                    self.lines(x.decode().strip())

    def key(self, *keys: str) -> None:
        for k in keys:
            self._a_world = {"key": k}
            self.run(0.1)

    def arm(self) -> None:
        """The `a` that only Harsh sends, on the USB of board B."""
        self._b_keys = b"a"
        self.run(0.3)

    def world(self, **what) -> None:
        self._b_world |= what

    def start_pump(self) -> None:
        self.key("1", "#")
        self.run(1)
        self.arm()
        self.key("1", "#")

    def log_of_b(self) -> str:
        return "\n".join(x for x in self.b_usb.splitlines() if not x.startswith("B "))

    def close(self) -> None:
        for x in (self.a, self.b):
            x.p.kill()
            x.p.wait()
            x.p.stdin.close()
            x.p.stdout.close()
