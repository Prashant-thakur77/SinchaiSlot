"""SinchaiSlot Edge: the controller that sits beside the Altivar drive.

It is deterministic and works with no network:
  * holds the current plan (cached on disk) and runs each slot on the drive through DriveAdapter
  * only runs a water slot that is paid or unlocked; unlock codes are verified offline
  * switches the one drive between the pump, the flour mill and the chaff cutter (Changeover), and lets the
    battery charger take only sun the drive is not using
  * meters water from drive telemetry (drive-as-meter) and stops the booking at its m3; meters the other
    machines in kWh
  * enforces the local copy of the groundwater budget and the dry-run cut-off
  * buffers telemetry and events while the uplink is down and flushes them when it returns

Messages follow docs/edge-protocol.md (MQTT topics sinchai/<pump>/...).
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from sinchai_devices.adapter import DriveAdapter, DriveTelemetry
from sinchai_devices.changeover import LOADS, Changeover
from sinchai_devices.charger import Charger
from sinchai_devices.meter import DriveMeter
from sinchai_jal.budget import DryRunGuard

# ---------------------------------------------------------------------------
# Offline unlock codes
# ---------------------------------------------------------------------------

def unlock_code(secret: bytes, pump_id: str, booking_id: str, m3: float, counter: int) -> str:
    """9-digit code, read out by IVR or sent by SMS, typed on the starter keypad or spoken to the Saur Mitra.

    HMAC-SHA256 over pump, booking, volume (0.1 m3 units) and a monotonic counter; the edge keeps
    the last counter it accepted, so a code can be used once and old codes cannot be replayed.
    """
    msg = f"{pump_id}|{booking_id}|{int(round(m3 * 10))}|{counter}".encode()
    d = hmac.new(secret, msg, hashlib.sha256).digest()
    return f"{int.from_bytes(d[:8], 'big') % 10**9:09d}"


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

@dataclass
class EdgeSlot:
    start: str  # ISO local time
    end: str
    kind: str  # water | mill | chaff | battery | idle
    booking_id: str | None = None
    m3: float = 0.0
    paid: bool = False
    counter: int | None = None  # unlock counter if paid offline


@dataclass
class EdgePlan:
    pump_id: str
    version: int
    slots: list[EdgeSlot]
    budget_remaining_m3: float
    load_kwh: dict[str, float] = field(default_factory=dict)  # most each machine may use today: mill, chaff, battery

    @classmethod
    def from_json(cls, d: dict) -> EdgePlan:
        return cls(d["pump_id"], d["version"], [EdgeSlot(**s) for s in d["slots"]], d["budget_remaining_m3"],
                   d.get("load_kwh", {}))

    def to_json(self) -> dict:
        return {"pump_id": self.pump_id, "version": self.version, "slots": [asdict(s) for s in self.slots],
                "budget_remaining_m3": self.budget_remaining_m3, "load_kwh": self.load_kwh}


class Uplink(Protocol):
    connected: bool

    def publish(self, topic: str, payload: dict) -> bool: ...


@dataclass
class MemoryUplink:
    """In-process uplink for tests and the offline demo."""

    connected: bool = True
    sent: list[tuple[str, dict]] = field(default_factory=list)

    def publish(self, topic: str, payload: dict) -> bool:
        if not self.connected:
            return False
        self.sent.append((topic, payload))
        return True


class MqttUplink:
    """paho-mqtt uplink. Broker URL like mqtt://localhost:1883."""

    def __init__(self, host: str = "localhost", port: int = 1883, client_id: str = "sinchai-edge"):
        import paho.mqtt.client as mqtt

        self.connected = False
        self.topics: list[str] = []
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        self.c.on_connect = self._on_connect
        self.c.on_disconnect = lambda *a, **k: setattr(self, "connected", False)
        self.c.connect_async(host, port, keepalive=30)
        self.c.loop_start()

    def _on_connect(self, *a: Any, **k: Any) -> None:
        """A broker that restarted has forgotten this client, so ask for every topic again on each connection."""
        for topic in self.topics:
            self.c.subscribe(topic, qos=1)
        self.connected = True

    def publish(self, topic: str, payload: dict) -> bool:
        if not self.connected:
            return False
        r = self.c.publish(topic, json.dumps(payload), qos=1)
        return r.rc == 0

    def subscribe(self, topic: str, handler) -> None:
        def on_message(_c: Any, _u: Any, m: Any) -> None:
            try:
                handler(json.loads(m.payload))
            except Exception as e:  # noqa: BLE001 - one bad message must not end the network loop
                print(f"ignored a message on {m.topic}: {e}", flush=True)

        self.c.message_callback_add(topic, on_message)
        self.topics.append(topic)
        if self.connected:
            self.c.subscribe(topic, qos=1)


RETRY_START_S = 30.0  # a drive that did not start, or stopped by itself, is started again
MILL_MIN_KW = 2.0  # below this a stone mill grinds badly, so it is stopped
MILL_LOW_S = 180.0
SAVE_EVERY_S = 30.0  # the meter is saved to disk this often, and at every event


def _write(path: Path, text: str) -> None:
    """Replace a file in one step: a power cut leaves the old one or the new one, never half of it."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


@dataclass
class EdgeController:
    pump_id: str
    drive: DriveAdapter
    secret: bytes
    uplink: Uplink
    state_dir: Path | None = None
    meter: DriveMeter = field(default_factory=DriveMeter)
    dry_guard: DryRunGuard = field(default_factory=DryRunGuard)
    output: Changeover | None = None  # contactors behind the drive; None = the pump is wired straight to it
    charger: Charger | None = None  # battery charger on the DC side
    plan: EdgePlan | None = None
    last_counter: int = -1
    outbox: deque = field(default_factory=lambda: deque(maxlen=50_000))
    active: EdgeSlot | None = None
    delivered_m3: dict[str, float] = field(default_factory=dict)
    # Totals by job. A job is a booking id, or a machine and day such as "mill:2024-03-02".
    kwh_by_booking: dict[str, float] = field(default_factory=dict)
    run_start: dict[str, str] = field(default_factory=dict)  # job -> when it started, until its receipt
    _underload_s: float = 0.0
    _last_ts: datetime | None = None
    _started_at: datetime | None = None
    _saved_at: datetime | None = None
    _low_s: float = 0.0
    _mill_off_until: str = ""
    _charger_kwh: float | None = None
    tripped: str | None = None
    held: bool = False  # somebody pressed stop: nothing runs until acknowledge()
    budget_used_m3: float = 0.0
    events: list[dict] = field(default_factory=list)
    switches: list[dict] = field(default_factory=list)  # today's changeovers, with their step logs

    # ---------------- plan and codes ----------------
    def load_cached_plan(self) -> None:
        if self.state_dir and (self.state_dir / "plan.json").exists():
            self.plan = EdgePlan.from_json(json.loads((self.state_dir / "plan.json").read_text()))
            st = json.loads((self.state_dir / "state.json").read_text()) if (self.state_dir / "state.json").exists() else {}
            self.last_counter = st.get("last_counter", -1)
            self.budget_used_m3 = st.get("budget_used_m3", 0.0)
            self.delivered_m3 = st.get("delivered_m3", {})
            self.kwh_by_booking = st.get("kwh_by_booking", {})
            self.run_start = st.get("run_start", {})
            self.held = st.get("held", False)

    def _persist(self, plan_changed: bool = False) -> None:
        if not self.state_dir:
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        if self.plan and (plan_changed or not (self.state_dir / "plan.json").exists()):
            _write(self.state_dir / "plan.json", json.dumps(self.plan.to_json()))
        _write(self.state_dir / "state.json", json.dumps(
            {"last_counter": self.last_counter, "budget_used_m3": self.budget_used_m3, "delivered_m3": self.delivered_m3,
             "kwh_by_booking": self.kwh_by_booking, "run_start": self.run_start, "held": self.held}))

    def receive_plan(self, d: dict) -> None:
        p = EdgePlan.from_json(d)
        if self.plan and p.version <= self.plan.version:
            return
        # Keep payment flags already granted on this device.
        if self.plan:
            paid = {s.booking_id: (s.paid, s.counter) for s in self.plan.slots if s.booking_id}
            for s in p.slots:
                if s.booking_id in paid and paid[s.booking_id][0]:
                    s.paid, s.counter = paid[s.booking_id]
        self.plan = p
        self.budget_used_m3 = 0.0
        self._persist(plan_changed=True)
        self._emit("event", {"type": "plan_accepted", "version": p.version})

    def enter_code(self, booking_id: str, code: str) -> bool:
        if not self.plan:
            return False
        for s in self.plan.slots:
            if s.booking_id != booking_id:
                continue
            for counter in range(self.last_counter + 1, self.last_counter + 50):
                if hmac.compare_digest(unlock_code(self.secret, self.pump_id, booking_id, s.m3, counter), code):
                    for t in self.plan.slots:
                        if t.booking_id == booking_id:
                            t.paid, t.counter = True, counter
                    self.last_counter = counter
                    self._persist(plan_changed=True)
                    self._emit("event", {"type": "unlocked", "booking_id": booking_id, "counter": counter})
                    return True
        self._emit("event", {"type": "unlock_rejected", "booking_id": booking_id})
        return False

    # ---------------- uplink ----------------
    def _emit(self, kind: str, payload: dict) -> None:
        msg = {"pump_id": self.pump_id, **payload}
        self.events.append({"kind": kind, **msg})
        self.outbox.append((f"sinchai/{self.pump_id}/{kind}", msg))
        self.flush()

    def flush(self) -> int:
        n = 0
        while self.outbox and self.uplink.connected:
            topic, msg = self.outbox[0]
            if not self.uplink.publish(topic, msg):
                break
            self.outbox.popleft()
            n += 1
        return n

    # ---------------- what should run now ----------------
    def _slot_at(self, now: datetime) -> EdgeSlot | None:
        if not self.plan:
            return None
        iso = now.isoformat(timespec="minutes")
        for s in self.plan.slots:
            if s.start <= iso < s.end:
                return s
        return None

    def _budget_left(self) -> float:
        return (self.plan.budget_remaining_m3 - self.budget_used_m3) if self.plan else 0.0

    @staticmethod
    def _job(s: EdgeSlot) -> str:
        return (s.booking_id or "-") if s.kind == "water" else f"{s.kind}:{s.start[:10]}"

    def load_kwh(self, load: str, day: str) -> float:
        """Energy a machine has used today: mill, chaff or battery."""
        return self.kwh_by_booking.get(f"{load}:{day}", 0.0)

    def _load_left(self, load: str, day: str) -> float:
        cap = self.plan.load_kwh.get(load, 0.0) if self.plan else 0.0
        return cap - self.load_kwh(load, day)

    def _wanted(self, slot: EdgeSlot | None, now: datetime) -> EdgeSlot | None:
        """The job for this moment: the slot's own, or the mill when its farmer has not paid."""
        if slot is None:
            return None
        if slot.kind == "water" and slot.paid:
            if self._budget_left() <= 0:
                if self.active is not None and self.active.booking_id == slot.booking_id:
                    self._emit("event", {"type": "budget_cutoff", "booking_id": slot.booking_id, "ts": now.isoformat()})
                return None
            return slot if self.delivered_m3.get(slot.booking_id or "-", 0.0) < slot.m3 - 1e-6 else None
        if self.output is None or slot.kind not in ("water", "mill", "chaff"):
            return None
        load = "mill" if slot.kind == "water" else slot.kind  # unpaid water: do not waste the sun
        if self._load_left(load, slot.start[:10]) <= 0.01 or (load == "mill" and now.isoformat() < self._mill_off_until):
            return None
        return slot if load == slot.kind else EdgeSlot(slot.start, slot.end, load)

    def stop(self, now: datetime | None = None) -> None:
        """A person says stop. Nothing starts again by itself, not even for the next farmer or after a power cut: whoever
        stopped it may have a hand in the machine. acknowledge() lets the plan go on. The red button on the cabinet does
        not come through here; it cuts the drive's torque by wire."""
        first, self.held = not self.held, True
        self._persist()
        self._stop_drive()
        if first:
            self._emit("event", {"type": "stopped", **({"ts": now.isoformat()} if now else {})})

    def acknowledge(self, now: datetime | None = None) -> None:
        """Someone has looked at the machine and fixed the cause: clear the fault or the stop and let the plan go on."""
        if now and self.active and not self.tripped and self.drive.read_telemetry().fault:
            self.step(now)  # the drive tripped after the last look at it: note the fault and end the slot first
        if self.tripped or self.held or self.active is None:  # never a reset under a running motor
            self.drive.reset_fault()
        was, self.tripped, self._underload_s = self.tripped or ("stopped" if self.held else None), None, 0.0
        self.held = False
        self._persist()
        if was:
            self._emit("event", {"type": "acknowledged", "fault": was, **({"ts": now.isoformat()} if now else {})})

    def _stop_drive(self) -> None:
        """A drive that does not hear this is told again at the next step, which finds it still running."""
        with contextlib.suppress(OSError, TimeoutError):
            self.drive.stop()

    # ---------------- control loop ----------------
    @property
    def switching(self) -> bool:
        """A changeover is under way: step the controller about once a second until it is done."""
        return self.output is not None and self.output.target is not None

    def step(self, now: datetime) -> DriveTelemetry:
        t = self.drive.read_telemetry()
        dt_h = 0.0 if self._last_ts is None else max((now - self._last_ts).total_seconds(), 0) / 3600
        self._last_ts = now
        n_events = len(self.events)
        self._measure(t, now, dt_h)

        if t.fault and self.tripped != t.fault:
            self.tripped = t.fault
            self._emit("event", {"type": "drive_fault", "fault": t.fault, "lft": t.fault_lft, "ts": now.isoformat()})

        want = None if self.tripped or t.fault or self.held else self._wanted(self._slot_at(now), now)
        if self.active and want and self._job(self.active) == self._job(want):
            self.active = want  # the same farmer's next slot, or a new plan: the machine keeps running
        elif self.active:
            self._close_slot(now)
        if self.switching:
            self._continue_changeover(want, now)
        elif want is not None and self.active is None:
            self._begin(want, now)
        elif want is not None:
            self._keep_running(t, now)
        elif t.state == "operation_enabled":
            self._stop_drive()
        self._charge(t, want, now)

        if (len(self.events) > n_events or self._saved_at is None
                or (now - self._saved_at).total_seconds() >= SAVE_EVERY_S):
            self._saved_at = now
            self._persist()
        self._emit("telemetry", {"ts": now.isoformat(), **t.model_dump(exclude={"ts"}),
                                 "active_booking": self.active.booking_id if self.active else None,
                                 "load": self.active.kind if self.active else None,
                                 "budget_left_m3": round(self._budget_left(), 2)})
        return t

    def _measure(self, t: DriveTelemetry, now: datetime, dt_h: float) -> None:
        """Add what just happened to the running job's totals, and watch for a dry well or a starved mill."""
        if self.active is None or t.state != "operation_enabled":
            return
        job = self._job(self.active)
        self.kwh_by_booking[job] = self.kwh_by_booking.get(job, 0.0) + t.power_kw * dt_h
        if self.active.kind == "mill":
            self._low_s = self._low_s + dt_h * 3600 if t.power_kw < MILL_MIN_KW and not self.switching else 0.0
            if self._low_s >= MILL_LOW_S:
                self._low_s, self._mill_off_until = 0.0, self.active.end
                self._emit("event", {"type": "mill_low_sun", "power_kw": t.power_kw, "ts": now.isoformat()})
            return
        if self.active.kind != "water":
            return
        m3 = self.meter.estimate(t).flow_m3h * dt_h
        self.delivered_m3[job] = self.delivered_m3.get(job, 0.0) + m3
        self.budget_used_m3 += m3
        expected = float(self.meter.pump.power_at_speed(t.freq_hz / 50)) if t.freq_hz > 0 else 0.0
        self._underload_s = self._underload_s + dt_h * 3600 if self.dry_guard.underloaded(expected, t.power_kw) else 0.0
        if self._underload_s >= self.dry_guard.persist_s:
            self.tripped = "dry_run"
            self._stop_drive()
            self._emit("event", {"type": "dry_run_cutoff", "booking_id": job, "ts": now.isoformat()})

    def _begin(self, want: EdgeSlot, now: datetime) -> None:
        motor = "pump" if want.kind == "water" else want.kind
        if self.output is not None and not self.output.ready(motor):
            self.output.request(motor, now.timestamp())
            return
        self._started_at = now
        try:
            self.drive.start(50.0)
        except (OSError, TimeoutError) as e:  # the drive did not answer: the next steps try again
            self._emit("event", {"type": "start_failed", "booking_id": want.booking_id, "why": str(e)[:80], "ts": now.isoformat()})
            self._started_at = None
            return
        self._open(want, now)

    def _open(self, want: EdgeSlot, now: datetime) -> None:
        self.active = want
        self._started_at = now
        self.run_start.setdefault(self._job(want), now.isoformat())
        self._emit("event", {"type": "slot_started", "booking_id": want.booking_id, "load": want.kind, "ts": now.isoformat()})

    def _keep_running(self, t: DriveTelemetry, now: datetime) -> None:
        """The drive should be running this job; if it is not, start it again."""
        if t.state == "operation_enabled" or (self._started_at and (now - self._started_at).total_seconds() < RETRY_START_S):
            return
        self._started_at = now
        self._emit("event", {"type": "restart", "booking_id": self.active.booking_id if self.active else None,
                             "state": t.state, "ts": now.isoformat()})
        with contextlib.suppress(OSError, TimeoutError):  # tried again after RETRY_START_S
            self.drive.start(50.0)

    def _continue_changeover(self, want: EdgeSlot | None, now: datetime) -> None:
        out = self.output
        assert out is not None
        before = out.current
        motor = None if want is None else "pump" if want.kind == "water" else want.kind
        out.step(now.timestamp(), wanted=motor == out.target)
        if out.failed:
            self.tripped = "changeover"
            self._emit("event", {"type": "changeover_failed", "why": out.failed, "ts": now.isoformat()})
            return
        if self.active is None and want is not None and motor == (out.target or out.current) and (
                out.state == "start" or out.log[-1]["step"] == "running"):
            self._open(want, now)  # the contactor is closed and the run command is given: this job's energy counts
        if out.target is None:
            rec = {"at": now.isoformat(timespec="minutes"), "from": before, "to": out.current, "seconds": out.log[-1]["t"],
                   "steps": list(out.log)}
            self.switches.append(rec)
            self._emit("event", {"type": "changeover", "ts": now.isoformat(), **{k: rec[k] for k in ("from", "to", "seconds")}})

    def _charge(self, t: DriveTelemetry, want: EdgeSlot | None, now: datetime) -> None:
        """The charger gets sun only when the drive cannot use it: at full speed, or stopped with nothing to run."""
        if self.charger is None:
            return
        job, day = f"battery:{now:%Y-%m-%d}", f"{now:%Y-%m-%d}"
        total = self.charger.energy_kwh()
        if self._charger_kwh is not None and total > self._charger_kwh:
            self.kwh_by_booking[job] = self.kwh_by_booking.get(job, 0.0) + total - self._charger_kwh
        self._charger_kwh = total
        spare = t.freq_hz >= 49.5 or (want is None and not self.switching and t.freq_hz == 0.0)
        on = spare and self.plan is not None and self._load_left("battery", day) > 0.005
        if on and job not in self.run_start:
            self.run_start[job] = now.isoformat()
        self.charger.enable(on)
        if job in self.run_start and self._load_left("battery", day) <= 0.005:
            self._emit_load(job, now)

    def finish_day(self, now: datetime) -> None:
        """Sundown: close whatever is running and report the battery charge of the day."""
        if self.active:
            self._close_slot(now)
        for job in [j for j in self.run_start if j.startswith("battery:")]:
            self._emit_load(job, now)

    def _emit_load(self, job: str, now: datetime) -> None:
        self._emit("event", {"type": "load_completed", "load": job.split(":")[0], "day": job.split(":")[1],
                             "ts": now.isoformat(), "start": self.run_start.pop(job, now.isoformat()),
                             "kwh": round(self.kwh_by_booking.get(job, 0.0), 4)})

    def _close_slot(self, now: datetime) -> None:
        s = self.active
        self.active = None
        self._stop_drive()
        if s is None:
            return
        job = self._job(s)
        if s.kind != "water":
            self._emit_load(job, now)
            return
        # m3 and kwh are the booking's totals so far, so a lost or repeated message never loses or doubles water.
        self._emit("event", {
            "type": "slot_completed", "booking_id": job, "ts": now.isoformat(),
            "start": self.run_start.pop(job, now.isoformat()),
            "m3": round(self.delivered_m3.get(job, 0.0), 3), "kwh": round(self.kwh_by_booking.get(job, 0.0), 4),
            "method": "drive-estimate", "meter_k": round(self.meter.k, 4),
        })

    def status(self) -> dict[str, Any]:
        a = self.active
        run = None
        if a:
            job = self._job(a)
            run = {"booking_id": a.booking_id, "load": a.kind, "start": self.run_start.get(job),
                   "m3": round(self.delivered_m3.get(job, 0.0), 2), "kwh": round(self.kwh_by_booking.get(job, 0.0), 3)}
        day = f"{self._last_ts:%Y-%m-%d}" if self._last_ts else ""
        out = self.output
        return {"run": run,
                "pump_id": self.pump_id, "plan_version": self.plan.version if self.plan else None,
                "active": a.booking_id if a else None, "tripped": self.tripped, "held": self.held,
                "budget_left_m3": round(self._budget_left(), 2), "outbox": len(self.outbox),
                "uplink": self.uplink.connected,
                "output": None if out is None else {
                    "motor": out.current, "switching_to": out.target, "step": out.state if out.target else None,
                    "contactors": {v["contactor"]: out.contactors.feedback(v["contactor"]) for v in LOADS.values()}},
                "loads_kwh": {k: round(self.load_kwh(k, day), 3) for k in ("mill", "chaff", "battery")},
                "charging_kw": round(self.charger.power_kw(), 2) if self.charger else None,
                "changeovers": len(self.switches), "last_changeover": self.switches[-1] if self.switches else None}
