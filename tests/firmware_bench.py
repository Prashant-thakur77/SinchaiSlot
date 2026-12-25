"""Bench for the ESP32 firmware: the compiled binary runs in the ESP32 emulator, wired to the Altivar simulator.

    host                                             emulated ESP32 (the .bin that would be flashed)
    AltivarModel <- Modbus RTU frames, TCP socket -> UART2 (the RS-485 port on a real board)
    this bench   <- one text line per message     -> UART0 (stands in for MQTT: the emulator has no radio)

The three contactors are simulated inside the `emulated` build, which prints every coil command and every contact
that moves, in order, between the messages. `power_cut()` kills the board and `power_on()` starts it again with
the same flash.

Time runs 60x faster on both sides. The emulator keeps real time however busy the host is, but it does less work
per second, so waits are stretched by how slowly the board boots and reports.

Nothing outlives a run: the flash image is a file without a name, and the kernel kills the emulator when the
process that started it dies, however it dies.
"""

from __future__ import annotations

import asyncio
import calendar
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from pymodbus import FramerType
from pymodbus.server import ModbusTcpServer
from sinchai_devices import altivar_map as M
from sinchai_devices.altivar_model import AltivarModel
from sinchai_devices.edge_kit import SimThirdPartyController
from sinchai_devices.flow_meter import SimFlowMeter
from sinchai_devices.physics import PumpModel, default_pump
from sinchai_devices.sim_server import build_device, dc_meter_device
from sinchai_edge.signing import sign_command

FW = Path(__file__).resolve().parents[1] / "services" / "edge" / "firmware"
BUILD = FW / ".pio" / "build" / "emulated"
SCALE = 60
SECRET = "test-secret"
BOOT_S = 2.5  # a boot on an idle host
REPORT_S = 0.25  # time between telemetry messages on an idle host
SLOWEST = 20.0
BANNER = "SinchaiSlot Edge starts"  # the first line of the firmware's setup()


def find_qemu() -> str | None:
    cands = [os.getenv("ESP32_QEMU"), str(Path.home() / "tools/esp-qemu/qemu/bin/qemu-system-xtensa"),
             shutil.which("qemu-system-xtensa")]
    for c in cands:
        if c and Path(c).exists():
            out = subprocess.run([c, "-M", "help"], capture_output=True, text=True).stdout
            if "\nesp32 " in out:
                return c
    return None


def sources() -> list[Path]:
    """What the firmware is built from."""
    return sorted([*(FW / "src").glob("*"), *(FW / "include").glob("*"), FW / "platformio.ini", FW / "partitions.csv"])


def source_sha256() -> str:
    """One number for all of them: the evidence keeps it, so a test can tell when it was made from other code."""
    return hashlib.sha256(b"".join(f.name.encode() + b"\0" + f.read_bytes() for f in sources())).hexdigest()


def available() -> str | None:
    """Reason the bench cannot run, or None. An image older than the code would test yesterday's firmware."""
    image = BUILD / "firmware.bin"
    if not image.exists() or image.stat().st_mtime < max(f.stat().st_mtime for f in sources()):
        return "firmware not built from the code as it is now: cd services/edge/firmware && pio run -e emulated"
    return None if find_qemu() else "no emulator with an esp32 machine (set ESP32_QEMU)"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def flash_image() -> bytes:
    """The same four parts at the same offsets that `pio run -t upload` writes."""
    boot_app0 = next((Path.home() / ".platformio/packages/framework-arduinoespressif32/tools/partitions").glob("boot_app0.bin"))
    img = bytearray(b"\xff" * (4 * 1024 * 1024))
    for off, f in ((0x1000, BUILD / "bootloader.bin"), (0x8000, BUILD / "partitions.bin"), (0xE000, boot_app0),
                   (0x10000, BUILD / "firmware.bin")):
        data = f.read_bytes()
        img[off:off + len(data)] = data
    return bytes(img)


class Chip:
    """The clock chip beside the board, with its battery: it goes on while the board has no power. Not fitted at first."""

    fitted = False

    def __init__(self):
        self._set = (0, 0.0)

    def read(self) -> int:
        t, at = self._set
        return int(t + (time.monotonic() - at) * SCALE) if self.fitted and t else 0

    def write(self, t: int) -> None:
        self._set = (t, time.monotonic())


class Bench:
    """Use it as a context manager, so the emulator is stopped whatever happens inside."""

    false_starts = 0  # of all benches: starts that ended in the framework's start-up, before the firmware ran

    def __init__(self, pv_kw: float = 4.0, image: bytes | None = None, factory: bool = False, old: bool = False, pump: PumpModel | None = None):
        self.pv_kw = pv_kw
        t0 = time.monotonic()
        # `old`: another maker's controller in place of the drive. The relay runs it, and the energy meter is alone on the cable.
        self.old = SimThirdPartyController(pv_kw=lambda t: self.pv_kw, clock=lambda: (time.monotonic() - t0) * SCALE) if old else None
        self.model = AltivarModel(pv_kw=lambda t: self.pv_kw, clock=lambda: t0 + (time.monotonic() - t0) * SCALE,
                                  factory=factory, pump=pump or default_pump())
        self.model.regs[M.addr("ADD")] = 1
        self.flow_meter = SimFlowMeter(lambda: self.old.read_m3() if self.old else self.model.water_m3)
        self.chip = Chip()
        self.commands: list[tuple[int, float]] = []  # every control word the drive received, with its speed then
        self.mute = False  # True = the drive hears the board, but its answers do not arrive: a broken receive wire
        self.asked: list[float] = []  # when the drive received a request, in seconds of the real clock
        self.deaf = False  # True = the drive answers but does not carry out a run command
        self.kwh = [0.0, 0.0, 0.0]  # the drive's own energy counter, split by the motor configuration it was in
        self.log: list[str] = []
        self.messages: list[tuple[str, dict]] = []
        self.proc: subprocess.Popen | None = None
        self.boots = 0
        self.boot_s = BOOT_S
        self._reports: list[float] = []  # arrival times of telemetry
        self._flash = tempfile.TemporaryFile()  # noqa: SIM115 - open until close(); it has no name to clean up
        self._flash.write(flash_image() if image is None else image)
        self._flash.flush()
        self._sock: socket.socket | None = None
        self._srv = socket.create_server(("127.0.0.1", 0))
        self.modbus_port = free_port()
        self._watch_drive()
        self._loop = asyncio.new_event_loop()
        self._up = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        if not self._up.wait(30):
            self.close()
            raise AssertionError("the simulated drive did not start")

    def __enter__(self) -> Bench:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------ drive side
    def _watch_drive(self) -> None:
        write, advance, cmd = self.model.write, self.model._advance, M.addr("CMD")

        def seen(address: int, value: int) -> None:
            if address == cmd:
                self.commands.append((value, self.model.freq_hz))
                if self.deaf and value & 0x0F == M.CMD_ENABLE_OPERATION:
                    return
            write(address, value)

        def metered(now: float, dt: float) -> None:
            before, config = self.model.energy_wh, self.model.config
            advance(now, dt)
            self.kwh[config] += (self.model.energy_wh - before) / 1000
        self.model.write, self.model._advance = seen, metered
        heard = self.model.comm_seen
        self.model.comm_seen = lambda: (self.asked.append(time.monotonic()), heard())

    def _serve(self) -> None:
        asyncio.set_event_loop(self._loop)

        async def main() -> None:
            device = dc_meter_device(self.old, self.flow_meter, lambda: self.asked.append(time.monotonic())) if self.old else \
                build_device(self.model, flow_meter=self.flow_meter, clock_chip=self.chip)
            server = ModbusTcpServer(device,
                                     address=("127.0.0.1", self.modbus_port), framer=FramerType.RTU,
                                     trace_packet=lambda sending, data: b"" if sending and self.mute else data)
            await server.serve_forever(background=True)
            self._stop = asyncio.Event()
            self._up.set()
            while not self._stop.is_set():
                self.model.tick()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._stop.wait(), 0.05)
            await server.shutdown()
        try:
            self._loop.run_until_complete(main())
        finally:
            self._loop.close()

    # ------------------------------------------------ board
    def red_button(self, pressed: bool) -> None:
        """Beside another maker's controller: one contact in the wire of the relay, the other on an input of the board."""
        self.old.pressed = pressed
        self.cmd(type="red_button", pressed=pressed)

    def power_on(self, limit_s: float = 240.0) -> None:
        """Start the board and wait for its first message. The limit only matters if the emulator hangs."""
        t0 = time.monotonic()
        flash = f"/proc/self/fd/{self._flash.fileno()}"
        cmd = [find_qemu(), "-nographic", "-machine", "esp32", "-nic", "none", "-monitor", "none",
               "-drive", f"file={flash},if=mtd,format=raw",
               "-global", "driver=timer.esp32.timg,property=wdt_disable,value=true",
               "-serial", f"tcp:127.0.0.1:{self._srv.getsockname()[1]}", "-serial", "null",
               "-serial", f"tcp:127.0.0.1:{self.modbus_port}"]
        if tie := shutil.which("setpriv"):
            cmd = [tie, "--pdeathsig", "KILL", *cmd]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                         start_new_session=True, pass_fds=(self._flash.fileno(),))
            self._srv.settimeout(1)
            while True:
                try:
                    self._sock, _ = self._srv.accept()
                    break
                except TimeoutError:
                    self._must_run(t0, limit_s, "the emulator to connect")
            threading.Thread(target=self._read, args=(self._sock,), daemon=True).start()
            self.boots += 1
            while self.count("boot") < self.boots:
                self._must_run(t0, limit_s, "boot")
                time.sleep(0.02)
        except BaseException:
            self.power_cut()
            raise
        self.boot_s = time.monotonic() - t0

    def _must_run(self, t0: float, limit_s: float, what: str) -> None:
        if self.proc.poll() is not None:
            raise AssertionError(f"the emulator ended with code {self.proc.returncode} while waiting for {what}")
        if time.monotonic() - t0 > limit_s:
            raise AssertionError(f"timed out waiting for {what}; last lines:\n" + "\n".join(self.log[-15:]))

    def power_cut(self) -> None:
        if self.proc:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGKILL)  # start_new_session: the group is the emulator and nothing else
            self.proc.wait()
            self.proc = None
            if self.old:
                self.old.set(False)  # the relay drops with the board
            for k in sorted(self.closed()):  # without power every contactor drops, and there is no board left to say so
                self.log += [f"coil {k} off", f"contact {k} open"]
        if self._sock:
            self._sock.close()
            self._sock = None

    def close(self) -> None:
        self.power_cut()
        Bench.false_starts += sum(BANNER not in s and any("Guru Meditation" in x for x in s) for s in self._starts())
        self._srv.close()
        if self._thread.is_alive() and self._up.is_set():
            self._loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(10)
        self._flash.close()

    def _read(self, sock: socket.socket) -> None:
        with contextlib.suppress(OSError, ValueError), sock.makefile("r", errors="replace") as f:
            for line in f:
                line = line.rstrip()
                if self.old and line in ("coil K1 on", "coil K1 off"):
                    self.old.set(line.endswith("on"))
                if line.startswith("@sinchai/"):
                    topic, _, body = line[1:].partition(" ")
                    with contextlib.suppress(json.JSONDecodeError):
                        self.messages.append((topic.rsplit("/", 1)[1], json.loads(body)))
                        if self.messages[-1][0] == "telemetry":
                            self._reports.append(time.monotonic())
                self.log.append(line)

    def _starts(self) -> list[list[str]]:
        """The log cut into starts of the chip: every one begins with a reset line."""
        starts: list[list[str]] = []
        for x in list(self.log):
            if x.startswith("rst:"):
                starts.append([])
            if starts:
                starts[-1].append(x)
        return starts

    def crashes(self) -> list[str]:
        """What the board printed when the firmware panicked or started again by itself.

        On a very busy host the emulated chip now and then panics while the framework starts its second core
        (call_start_cpu1, before setup() runs) and then starts normally. That is counted, but it is not the firmware.
        """
        ours = [s for s in self._starts() if BANNER in s]
        for s in ours:
            for i, x in enumerate(s):
                if "Guru Meditation" in x or "abort() was called" in x or "Stack canary" in x:
                    return s[max(0, i - 8):i + 25]  # with what came before and the registers
        return [f"{len(ours)} starts for {self.boots} times power on"] if len(ours) > self.boots else []

    def fill_readings(self, first: int, n: int) -> None:
        """With the power off: what the flash holds after the link was down for `n` minutes from `first` (local seconds). Same layout
        as include/readings.h; as many writes as that would take the emulator minutes."""
        at = 0x2A0000
        for k in range(n):
            if k % 128 == 0:  # the firmware erases a sector before it writes the first place in it
                os.pwrite(self._flash.fileno(), b"\xff" * 4096, at + k % 8192 * 32)
            r = struct.pack("<IIHHHHiIBbbB", k, first + 60 * k, 0, 0, 592, 0, 10_000, 0, 1, -1, -1, 0)
            crc = 0xFFFF
            for b in r:
                crc ^= b
                for _ in range(8):
                    crc = crc >> 1 ^ 0xA001 if crc & 1 else crc >> 1
            os.pwrite(self._flash.fileno(), r + struct.pack("<HH", crc, 0xFFFF), at + k % 8192 * 32)

    # ------------------------------------------------ messages
    def _answers(self, size: int) -> int:
        """How many messages of exactly this many bytes the board has dealt with."""
        return sum(x.startswith(f"message of {size} bytes") for x in list(self.log))

    def send_raw(self, topic: str, body: bytes) -> None:
        """Send one message and wait until the board has read all of it. A byte can be lost on the serial stand-in, so a
        message that did not arrive whole is sent again, as MQTT would do."""
        line = topic.encode() + b" " + body
        data = b"\n" + line + b"\n"  # the first line end closes a line that lost its own
        for attempt in range(3):
            n = self._answers(len(line))
            for i in range(0, len(data), 32):  # a UART, not a socket: give the FIFO time to drain
                self._sock.sendall(data[i:i + 32])
                time.sleep(0.005)
            try:
                self.wait(lambda seen=n: self._answers(len(line)) > seen, 5, f"the board to read {body[:300]!r}")
            except AssertionError:
                if attempt == 2:
                    raise
                continue
            if attempt:  # the first copy may have lacked only its line end: then there are two answers, and the second is not the next message's
                time.sleep(4 * REPORT_S * self.slow())
            return

    def send(self, kind: str, doc: object) -> None:
        self.send_raw(f"sinchai/P1/{kind}", json.dumps(doc, separators=(",", ":")).encode())

    def cmd(self, **doc) -> None:
        self.send("cmd", doc)

    def ask(self, event: str, **doc) -> None:
        """Send a command and wait for the event that confirms it."""
        n = self.count(event)
        self.cmd(**doc)
        self.wait(lambda: self.count(event) > n, 10, event)

    def offline(self) -> None:
        """Cut the uplink. What the board had already sent is read before this returns."""
        self.cmd(type="link", up=False)

    def online(self) -> None:
        self.cmd(type="link", up=True)

    def set_clock(self, t: datetime) -> None:
        self.ask("clock_set", **sign_command(SECRET.encode(), "P1", "time", calendar.timegm(t.timetuple())))

    def set_clock_quietly(self, t: datetime) -> None:
        """With the link down: no answer comes."""
        self.cmd(**sign_command(SECRET.encode(), "P1", "time", calendar.timegm(t.timetuple())))

    def reset(self) -> None:
        """Somebody looked at the machine and lets it go on. The number of the stop comes from the telemetry, which may lag behind."""
        taken = lambda: self.count("acknowledged") + self.count("reset_refused")  # noqa: E731
        before = taken()
        for _ in range(5):
            n = taken() + self.count("command_refused")
            self.cmd(**sign_command(SECRET.encode(), "P1", "reset_fault", self.telemetry()[-1]["stop_n"]))
            self.wait(lambda n=n: taken() + self.count("command_refused") > n, 10, "an answer to the reset")
            if taken() > before:  # a copy that was sent twice is refused, and that is fine
                return
        raise AssertionError("the reset was refused")

    def events(self, type_: str | None = None) -> list[dict]:
        return [m for k, m in list(self.messages) if k == "event" and (type_ is None or m.get("type") == type_)]

    def telemetry(self) -> list[dict]:
        return [m for k, m in list(self.messages) if k == "telemetry"]

    def count(self, type_: str) -> int:
        return len(self.events(type_))

    # ------------------------------------------------ contactors, as the board printed them
    def contactor_moves(self) -> list[tuple[str, str, bool]]:
        """In order: ("coil", "K2", True) when the board energises a coil, ("contact", "K2", True) when it closes."""
        found = (re.match(r"(coil|contact) (K[123]) (on|off|closed|open)$", x) for x in list(self.log))
        return [(m[1], m[2], m[3] in ("on", "closed")) for m in found if m]

    def closed(self) -> set[str]:
        state = {name: on for what, name, on in self.contactor_moves() if what == "contact"}
        return {k for k, on in state.items() if on}

    def steps(self) -> list[list[tuple[str, str]]]:
        """Every changeover as its list of (step, detail)."""
        runs: list[list[tuple[str, str]]] = []
        for x in list(self.log):
            if m := re.match(r"changeover [\d.]+ s (\w+): (.*)$", x):
                if m[1] == "stop":
                    runs.append([])
                runs[-1].append((m[1], m[2]))
        return runs

    # ------------------------------------------------ waiting
    def slow(self) -> float:
        """How many times slower than on an idle host the board works, from its boot and its last telemetry."""
        last = self._reports[-8:]
        gap = (last[-1] - last[0]) / (len(last) - 1) if len(last) > 1 else 0.0
        return min(max(1.0, self.boot_s / BOOT_S, gap / REPORT_S), SLOWEST)

    def wait(self, cond, timeout_s: float, what: str) -> None:
        """`timeout_s` is what an idle host needs with some margin; a slow board gets twice its share."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s * 2 * self.slow():
            if cond():
                return
            if self.proc and self.proc.poll() is not None:
                raise AssertionError(f"the emulator ended with code {self.proc.returncode} while waiting for {what}")
            time.sleep(0.05)
        if cond():
            return
        tail = "\n".join(self.log[-15:])
        raise AssertionError(f"timed out waiting for {what}; last lines:\n{tail}")

    def step_h(self) -> float:
        """Longest simulated time between two looks at a running machine, in hours: it can overshoot by one of these."""
        tel = [t for t in self.telemetry() if t.get("ts")]
        gaps = [(datetime.fromisoformat(b["ts"]) - datetime.fromisoformat(a["ts"])).total_seconds()
                for a, b in zip(tel, tel[1:], strict=False) if a["load"] and a["load"] == b["load"]]
        return max([g for g in gaps if g < 1800], default=0.0) / 3600 or 12 / 3600
