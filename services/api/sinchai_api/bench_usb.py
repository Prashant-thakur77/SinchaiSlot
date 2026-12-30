"""The table as Harsh built it (docs/bench.md, Kit/): his sketches stay on both boards, a person starts the pump at the keypad, and the
app only listens. Board A repeats every status line of board B on its USB port, five a second:

    B PUMP_RUN 0 34 5100 99 40 9
      state    float knob% mV mA PWM% pulses since B started

NOTHING MAY EVER BE WRITTEN TO THAT PORT. Board A takes every byte that comes in there for a pressed key, and 1 and # start the pump.

An operator links one booking to the next run. From then on the lines are the evidence: when the pump was told to run, why it stopped, how
many pulses the flow sensor gave. Board B prints the exact figures once after a run (FLOW, DIAG); they are pasted in when the run is closed.
Pulses are not litres, a timer that ended is not water in a field, and silence is neither. A run with a gap in its evidence is "to be
checked", and the farmer who calls hears just that.
"""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
import uuid
from collections import deque
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import db, villages
from .bench import BENCH, IST, Refused
from .settings import ROOT, settings

log = logging.getLogger("sinchai.bench_usb")
FOLDER = ROOT / "data_cache" / "bench"
STALE_S = 1.2  # six lines are missing by then
GAP_S = 1.2
RUNS, OTHER_RUNS = "PUMP_RUN", "MILL_RUN"
SHOWN_S = 60.0
FLOW = re.compile(r"FLOW pulses=(\d{1,10}) duration_ms=(\d{1,8})")
DIAG = re.compile(r"DIAG ([A-Z_]{2,24}) valid=([01]) mV=(-?\d{1,6}) mA=(-?\d{1,6}) min_mV=(-?\d{1,6}) max_mV=(-?\d{1,6}) peak_abs_mA=(\d{1,6}) PWM_before=(\d{1,3})%")
WHY = {
    "DONE": "the ten seconds were over", "STOPPED": "somebody pressed stop", "DRY": "the water is too low", "NO_FLOW": "no water came through the flow sensor",
    "CURRENT": "the pump took too much current", "UNDERVOLTAGE": "the voltage fell too low", "OVERVOLTAGE": "the voltage rose too high",
    "INA_ERROR": "the current sensor did not answer", "PWM_ERROR": "the output to the pump failed", "LINK_LOST": "board B did not hear board A",
    "RESELECT": "another machine was chosen", "MILL_DISABLED": "the mill was chosen, and this sketch runs the pump only", "CHECK_POWER": "the voltage was not right at the start",
}


def _tick() -> float:
    return time.monotonic()


def _utc() -> datetime:
    return datetime.now(UTC)


def parse(line: str) -> dict | None:
    """One line of board A, with the rules and the names of Kit/bridge.py. None for anything else."""
    f = line.split()
    if len(f) != 8 or f[0] != "B" or not re.fullmatch(r"[A-Z_]{2,19}", f[1]) or not all(re.fullmatch(r"-?\d{1,10}", x) for x in f[2:]):
        return None
    dry, knob, mv, ma, pwm, pulses = map(int, f[2:])
    if dry not in (0, 1) or not 0 <= knob <= 100 or not 0 <= pwm <= 100 or pulses < 0 or abs(mv) > 60_000 or abs(ma) > 60_000:
        return None
    return {"state": f[1], "float_raw": dry, "knob_pct": knob, "bus_mV": mv, "current_mA": ma, "pwm_pct": pwm, "pulses_total": pulses, "litres": None}


def read_log(text: str) -> dict | None:
    """The exact figures of the last run in what was copied from board B's own monitor."""
    flow, diag = list(FLOW.finditer(text)), list(DIAG.finditer(text))
    if not flow or not diag:
        return None
    d = diag[-1]
    return {"pulses": int(flow[-1][1]), "duration_ms": int(flow[-1][2]), "reason": d[1], "min_mV": int(d[5]), "max_mV": int(d[6]), "peak_abs_mA": int(d[7])}


class Run:
    """One booking and the one pump run that was linked to it. Only what the lines say goes in here."""

    def __init__(self, job: dict, source: str, evidence: str | None):
        self.id = f"run-{uuid.uuid4().hex[:8]}"
        self.job, self.source, self.evidence = job, source, evidence
        self.linked = _utc()
        self.last: dict | None = None
        self.last_at: datetime | None = None
        self.other_state = False  # board B showed something else than an old DRY since the link
        self.base = 0
        self.started: datetime | None = None
        self.ended: datetime | None = None
        self.reason: str | None = None
        self.pulses: int | None = None
        self.min_mv, self.max_mv, self.peak_ma = 0, 0, 0
        self.odd: list[str] = []  # why a person has to look
        self.closed: dict | None = None

    @property
    def over(self) -> bool:
        return self.reason is not None

    def _odd(self, why: str) -> None:
        if why not in self.odd:
            self.odd.append(why)

    def see(self, s: dict, at: datetime) -> None:
        before, before_at = self.last, self.last_at
        self.last, self.last_at = s, at
        if self.over or self.closed:
            return
        state = s["state"]
        if self.started is None:
            if state == RUNS:
                self.started, self.base = at, before["pulses_total"] if before else s["pulses_total"]
                self.pulses, self.min_mv, self.max_mv = 0, s["bus_mV"], s["bus_mV"]
                if before is None or (at - before_at).total_seconds() > GAP_S or before["session"] != s["session"]:
                    self._odd("the start was not seen")
            elif state == "DRY" and self.other_state:
                self.reason, self.ended = "DRY", at
                return
            else:
                self.other_state = self.other_state or state != "DRY"
                return
        elif before is not None and before_at is not None:
            if before["session"] != s["session"]:
                self._odd("the USB cable to board A was interrupted during the run")
            elif (at - before_at).total_seconds() > GAP_S:
                self._odd("lines are missing in the middle of the run")
            if s["pulses_total"] < before["pulses_total"]:
                self._odd("the pulse counter went back: board B started again")
                self.pulses = None
        if self.pulses is not None:
            self.pulses = s["pulses_total"] - self.base
        self.min_mv, self.max_mv = min(self.min_mv, s["bus_mV"]), max(self.max_mv, s["bus_mV"])
        self.peak_ma = max(self.peak_ma, abs(s["current_mA"]))
        if state != RUNS:
            self.reason, self.ended = state, at
            if state not in WHY:
                self._odd("the end of the run was not seen")

    def duration_ms(self, now: datetime) -> int:
        return round(((self.ended or now) - self.started).total_seconds() * 1000) if self.started else 0

    def close(self, water_seen: bool, b_log: str, note: str) -> dict:
        exact, odd, missing = read_log(b_log), list(self.odd), []
        ran, ms = self.started is not None, self.duration_ms(self.last_at or _utc())
        if ran and self.reason is None:
            odd.append("the end of the run was not seen")
        if ran and exact is None:
            missing.append("the FLOW and DIAG lines of board B")
        if not ran and exact is not None:
            odd.append("board B's lines tell of a run, and none was seen")
        if ran and exact:
            if self.reason and exact["reason"] != self.reason:
                odd.append(f"board B's lines say {exact['reason']}, the run ended with {self.reason}: lines of another run?")
            elif abs(exact["duration_ms"] - ms) > 1000 or self.pulses is not None and abs(exact["pulses"] - self.pulses) > max(10, self.pulses // 4):
                odd.append("board B's lines do not fit this run: lines of another run?")
        pulses = exact["pulses"] if exact and ran else self.pulses
        if ran and self.reason == "DONE":
            if not water_seen:
                missing.append("a person who saw the water arrive")
            if not pulses:
                missing.append("pulses of the flow sensor")
        if not ran:
            outcome = "review" if odd else "dry" if self.reason == "DRY" else "not_started"
        elif odd or missing:
            outcome = "review"
        else:
            outcome = "ran" if self.reason == "DONE" else "dry" if self.reason == "DRY" else "stopped"
        x = exact if ran and exact else {}
        self.closed = {
            "booking_ref": self.job["booking_id"], "pump_id": settings().pump_id, "run_id": self.id, "operator_confirmed": True, "source": self.source,
            "started_at_utc": self.started.isoformat(timespec="milliseconds") if self.started else None,
            "ended_at_utc": self.ended.isoformat(timespec="milliseconds") if self.ended else None,
            "duration_ms": x.get("duration_ms", ms), "stop_reason": self.reason, "pulse_delta": pulses if ran else 0, "litres": None,
            "min_mV": x.get("min_mV", self.min_mv) if ran else None, "max_mV": x.get("max_mV", self.max_mv) if ran else None,
            "peak_abs_mA": x.get("peak_abs_mA", self.peak_ma) if ran else None,
            "figures_from": "board B" if x else "lines of board A, five a second", "water_observed": water_seen, "solar_source": "knob (simulated sunlight)",
            "sync_status": "recorded on this laptop", "evidence_file": self.evidence, "b_log": b_log.strip() or None, "note": note.strip() or None,
            "outcome": outcome, "to_check": odd, "missing": missing, "closed_at_utc": _utc().isoformat(timespec="seconds")}
        return self.closed

    def outcome(self) -> str:
        """For the farmer who calls: running, ran, dry, stopped, review, or not_started."""
        if self.closed:
            return self.closed["outcome"]
        if not self.over:
            return "running" if self.started else "not_started"
        if self.odd or self.reason == "DONE":
            return "review"
        return "dry" if self.reason == "DRY" else "stopped"

    def record(self) -> dict:
        return {"village": self.job["village"], "booking_id": self.job["booking_id"], "booked_at": self.job["booked_at"], "farmer": self.job["farmer"],
                "outcome": self.outcome(), "seconds": round((self.closed or {}).get("duration_ms", self.duration_ms(self.last_at or _utc())) / 1000),
                "receipt": self.closed}


class UsbBench:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._halt = threading.Event()
        self.clear()

    def clear(self) -> None:
        self.source, self.port, self.error = "USB_A", None, None
        self.session, self.seq = "", 0
        self.sample: dict | None = None
        self.sample_at = -math.inf
        self.shown: deque = deque()  # (tick, mA, running) for the chart
        self.run: Run | None = None
        self.records: dict[tuple, dict] | None = None  # (village, booking, when it was booked) -> its last run
        self.log: list[dict] = []
        self.stand_in: StandIn | None = None

    # ---------------------------------------------------------------- lines
    def start(self) -> None:
        if settings().bench_usb:
            self._halt.clear()
            threading.Thread(target=self._listen, args=(settings().bench_usb,), daemon=True, name="bench-usb").start()

    def stop(self) -> None:
        self._halt.set()

    def _new_session(self, source: str, port: str | None) -> None:
        with self.lock:
            self.source, self.port, self.error = source, port, None
            self.session, self.seq = uuid.uuid4().hex, 0
            if self.run and not self.run.closed and source != "REPLAY":
                self.run.evidence = f"{self.run.evidence}, {self.session}.jsonl"

    def _listen(self, where: str) -> None:
        if where == "replay":
            self._new_session("REPLAY", None)
            self.stand_in = StandIn()
            while not self._halt.wait(0.2):
                self.hear(self.stand_in.line(_tick()))
            return
        while not self._halt.is_set():
            try:
                for line in self._lines(where):
                    self.hear(line)
            except Exception as e:  # noqa: BLE001 - an unplugged cable must not end the listening
                with self.lock:
                    self.error = str(e)[:300]
            self._halt.wait(2)

    def _lines(self, where: str) -> Iterator[str]:
        from serial import Serial

        from .bench_setup import ports

        if where == "auto":
            found = ports()
            if not found:
                raise Refused("No board on USB. Plug ESP32 A, the one with the keypad, into this laptop.")
            if len(found) > 1:
                raise Refused(f"Two boards are on USB. Unplug B, or say which one is A: make bench-usb PORT=…, on Windows --port … ({' or '.join(found)})")
            where = found[0]
        dev = Serial(None, 115200, timeout=0.5)
        dev.dtr = dev.rts = False  # so that opening the port does not restart the board, where the driver allows it
        dev.port = where
        dev.open()
        with dev:
            self._new_session("USB_A", where)
            rest = b""
            while not self._halt.is_set():
                rest += dev.read(max(dev.in_waiting, 1))
                *whole, rest = rest.split(b"\n")
                rest = rest[-200:]
                for line in whole:
                    yield line.decode("ascii", "replace").strip()

    def hear(self, line: str) -> None:
        row = parse(line)
        if row is None:
            return
        with self.lock:
            now, tick, before = _utc(), _tick(), self.sample
            self.seq += 1
            row |= {"session": self.session, "seq": self.seq, "source": self.source, "received_at": now.isoformat(),
                    "booking_ref": self.run.job["booking_id"] if self.run and not self.run.closed else None}
            self.sample, self.sample_at = row, tick
            self.shown.append((tick, row["current_mA"], row["state"] in (RUNS, OTHER_RUNS)))
            while self.shown and tick - self.shown[0][0] > SHOWN_S:
                self.shown.popleft()
            if self.source != "REPLAY":
                self._keep(f"{self.session}.jsonl", json.dumps(row) + "\n")
            if before is None or before["state"] != row["state"]:
                self._say(row["state"])
            if self.run and not self.run.closed:
                over = self.run.over
                self.run.see(row, now)
                if self.run.over and not over:
                    self._save(self.run)

    def _keep(self, name: str, text: str, how: str = "a") -> None:
        try:
            FOLDER.mkdir(parents=True, exist_ok=True)
            with (FOLDER / name).open(how, encoding="utf8") as f:
                f.write(text)
        except OSError as e:
            self.error = f"The run cannot be written to {FOLDER}: {e.strerror}"

    def _say(self, text: str) -> None:
        self.log.append({"at": f"{datetime.now(IST):%H:%M:%S}", "text": text})
        del self.log[:-40]

    # ---------------------------------------------------------------- the operator
    def _on(self) -> None:
        if not settings().bench_usb:
            raise Refused("Nothing listens on USB. Start the app with: make bench-usb, on Windows: uv run python infra/demo/table.py")

    def _job(self, booking_id: str) -> dict:
        job = BENCH._booking(booking_id, False)
        with db.session() as s:
            return {**job, "village": villages.current(), "booked_at": s.get(db.Booking, booking_id).created_at.isoformat()}

    def link(self, booking_id: str) -> dict:
        """The next run of the pump belongs to this booking. It does not start anything."""
        self._on()
        job = self._job(booking_id)  # before our own lock: this one waits for the village's
        with self.lock:
            if _tick() - self.sample_at > STALE_S or self.sample is None:
                raise Refused("No lines come from ESP32 A. Check its USB cable, and the power of B.")
            if self.sample["state"] in (RUNS, OTHER_RUNS):
                raise Refused("A motor is running. Wait until it stands, then link the booking.")
            if self.run and not self.run.closed and self.run.started:
                raise Refused("The last run is not closed yet. Close it first, so that its evidence is kept.")
            self.run = Run(job, self.source, None if self.source == "REPLAY" else f"{self.session}.jsonl")
            self.run.see(self.sample, _utc())
            if self.stand_in:
                self.stand_in.begin(_tick())
            self._say(f"{booking_id} is linked to the next run")
            return self.status()

    def close(self, water_seen: bool, b_log: str, note: str) -> dict:
        """Ends the record of a run. Once complete it stays as it is; one that has to be checked can be completed later."""
        with self.lock:
            r = self.run
            if r is None:
                raise Refused("There is no run to close.")
            if r.closed and r.closed["outcome"] != "review":
                return self.status()
            if r.started and not r.over and _tick() - self.sample_at <= STALE_S:
                raise Refused("The pump is running. Stop it at the keypad with *, or wait.")
            r.close(water_seen, b_log, note)
            self._save(r)
            self._say(f"Closed: {r.closed['outcome']}")
            return self.status()

    def bring(self, booking_id: str, text: str) -> dict:
        """A run that Kit/bridge.py recorded on another laptop."""
        self._on()
        rows = []
        for line in text.splitlines():
            try:
                row = json.loads(line)
                again = parse(f"B {row['state']} {row['float_raw']} {row['knob_pct']} {row['bus_mV']} {row['current_mA']} {row['pwm_pct']} {row['pulses_total']}")
                at = datetime.fromisoformat(row["received_at"])
            except (ValueError, KeyError, TypeError):
                continue
            if again and at.tzinfo:
                rows.append((again | {"session": str(row.get("session"))[:64]}, at.astimezone(UTC), row))
        if not rows:
            raise Refused("There are no lines of bridge.py in this file.")
        if any(row.get("source") != "USB_A" for _, _, row in rows):
            raise Refused("This file is a replay, not a recording of the real boards.")
        named = {str(row.get("booking_ref")) for _, _, row in rows}
        if named != {booking_id}:
            raise Refused(f"This file was recorded for {', '.join(sorted(named))[:80]}, not for {booking_id}.")
        job = self._job(booking_id)
        with self.lock:
            if self.run and not self.run.closed and self.run.started:
                raise Refused("The last run is not closed yet. Close it first, so that its evidence is kept.")
            r = Run(job, "USB_A", f"{rows[0][0]['session'][:32]}.jsonl")
            if not re.fullmatch(r"[0-9a-f]{8,32}\.jsonl", r.evidence or ""):
                raise Refused("This file was not written by bridge.py.")
            for s, at, _ in rows:
                r.see(s, at)
            if not r.started and not r.over:
                raise Refused("The pump did not run in this recording.")
            self.run = r
            self._keep(f"brought-{r.evidence}", text if text.endswith("\n") else text + "\n", "w")
            self._save(r)
            self._say(f"A recording for {booking_id} was read")
            return self.status()

    def dry(self, on: bool) -> dict:
        if self.stand_in is None:
            raise Refused("Only the rehearsal has a float that can be moved from here.")
        self.stand_in.dry = on
        return self.status()

    # ---------------------------------------------------------------- what is kept
    def _known(self) -> dict[tuple, dict]:
        if self.records is None:
            self.records = {}
            for f in sorted(Path(FOLDER / "runs").glob("*.json"), key=lambda f: f.stat().st_mtime):
                try:
                    rec = json.loads(f.read_text(encoding="utf8"))
                    self.records[(rec["village"], rec["booking_id"], rec["booked_at"])] = rec
                except (OSError, ValueError, KeyError, TypeError):
                    log.warning("%s is not the record of a run", f.name)
        return self.records

    def _save(self, r: Run) -> None:
        rec = r.record()
        self._known()[(rec["village"], rec["booking_id"], rec["booked_at"])] = rec
        if r.source != "REPLAY":  # a rehearsal is forgotten with the server
            (FOLDER / "runs").mkdir(parents=True, exist_ok=True)
            self._keep(f"runs/{r.id}.json", json.dumps(rec, indent=1), "w")

    def of(self, booking_id: str, booked_at: str) -> dict | None:
        """What became of this booking at the pump on the table, or None when no run was linked to it."""
        with self.lock:
            key = (villages.current(), booking_id, booked_at)
            r = self.run
            if r and (r.job["village"], r.job["booking_id"], r.job["booked_at"]) == key and r.outcome() != "not_started":
                return r.record()
            rec = self._known().get(key)
            return rec if rec and rec["outcome"] != "not_started" else None

    # ---------------------------------------------------------------- for the page
    def status(self) -> dict:
        with self.lock:
            tick, s, r = _tick(), self.sample, self.run
            fresh = s is not None and tick - self.sample_at <= STALE_S
            out: dict[str, Any] = {
                "on": bool(settings().bench_usb), "source": self.source, "port": self.port, "error": self.error, "fresh": fresh,
                "last_seen_s": round(tick - self.sample_at, 1) if s else None, "sample": s, "why": WHY.get(s["state"]) if s else None,
                "chart": [[round(t - tick, 1), ma, on] for t, ma, on in self.shown if tick - t <= SHOWN_S], "log": self.log[-12:], "dry": bool(self.stand_in and self.stand_in.dry),
                "sample_log": self.stand_in.b_log if self.stand_in else None, "run": None}
            if r:
                known_until = _utc() if fresh else r.last_at or _utc()
                out["run"] = {
                    "run_id": r.id, "booking_id": r.job["booking_id"], "farmer": r.job["farmer"], "slot": r.job["slot"], "source": r.source,
                    "phase": "closed" if r.closed else "ended" if r.over else "linked" if not r.started else "running",
                    "started": f"{r.started.astimezone(IST):%H:%M:%S}" if r.started else None, "ended": f"{r.ended.astimezone(IST):%H:%M:%S}" if r.ended else None,
                    "seconds": round(r.duration_ms(known_until) / 1000, 1), "pulses": r.pulses, "reason": r.reason, "why": WHY.get(r.reason or ""),
                    "min_mV": r.min_mv if r.started else None, "max_mV": r.max_mv if r.started else None, "peak_mA": r.peak_ma if r.started else None,
                    "odd": r.odd, "receipt": r.closed}
            return out


class StandIn:
    """Plays both boards for a rehearsal: after a booking is linked it goes through the steps of PumpTest10s by itself. Always marked REPLAY."""

    STEPS = ((3, "LOCKED"), (6, "PUMP_LOCKED"), (9, "PUMP_ARMED"), (19, "PUMP_RUN"))  # until so many seconds after the link

    def __init__(self) -> None:
        self.dry, self.at, self.shown = False, -math.inf, "LOCKED"
        self.total, self.base = 0.0, 0
        self.b_log: str | None = None
        self._last = 0.0

    def begin(self, now: float) -> None:
        self.at, self.shown, self.b_log = now, "LOCKED", None

    def line(self, now: float) -> str:
        t, state = now - self.at, self.shown
        dt, self._last = min(now - self._last, 1.0), now
        if state in ("LOCKED", "PUMP_LOCKED", "PUMP_ARMED", "PUMP_RUN") and t < 3600:
            name = next((name for end, name in self.STEPS if t < end), "DONE")
            if self.dry and name in ("PUMP_ARMED", "PUMP_RUN"):
                name = "DRY"
            if name == "PUMP_RUN" and state != name:
                self.base = int(self.total)
            if state == "PUMP_RUN" and name != state:
                ms = 10000 if name == "DONE" else round((t - 9) * 1000)
                self.b_log = f"FLOW pulses={int(self.total) - self.base} duration_ms={ms}\nDIAG {name} valid=1 mV=5108 mA=94 min_mV=5088 max_mV=5204 peak_abs_mA=112 PWM_before=40%"
            self.shown = state = name
        on = state == "PUMP_RUN"
        if on:
            self.total += dt * 32
        wave = round(4 * math.sin(now * 3))
        return f"B {state} {int(self.dry)} 34 {5104 + wave if on else 5200} {94 + 2 * wave if on else 0} {40 if on else 0} {int(self.total)}"


USB = UsbBench()
