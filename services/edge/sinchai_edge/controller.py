"""SinchaiSlot Edge: the controller that sits beside the Altivar drive.

It is deterministic and works with no network:
  * holds the current plan (cached on disk) and runs each slot on the drive through DriveAdapter
  * only runs a water slot that is paid or unlocked; unlock codes are verified offline
  * switches the one drive between the pump, the flour mill and the chaff cutter (Changeover), and lets the
    battery charger take only sun the drive is not using
  * meters water with the water meter, or from drive telemetry (drive-as-meter) when there is none or it is silent, and
    stops the booking at its m3; meters the other machines in kWh
  * starts a machine that is fed by hand only after somebody at it pressed the ready button and the horn sounded, and never before
    the drive has once reported an emergency stop: a factory bridge that is still in makes every red button dead
  * reads the drive's settings before a start, and starts nothing on a drive that is not set up
  * enforces the local copy of the groundwater budget and the dry-run cut-off
  * keeps events and one reading a minute while the uplink is down and sends them when it returns

Messages follow docs/edge-protocol.md (MQTT topics sinchai/<pump>/...).
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from sinchai_devices.adapter import DriveAdapter, DriveTelemetry
from sinchai_devices.changeover import LOADS, Changeover
from sinchai_devices.charger import LOW_HZ, Charger, SpareSun
from sinchai_devices.commissioning import first_wrong
from sinchai_devices.flow_meter import FlowMeter
from sinchai_devices.meter import DriveMeter
from sinchai_jal.budget import DryRunGuard

from . import signing
from .readings import Readings, Waiting

# ---------------------------------------------------------------------------
# Offline unlock codes
# ---------------------------------------------------------------------------

def unlock_code(secret: bytes, pump_id: str, booking_id: str, m3: float) -> str:
    """9-digit code, read out by IVR or sent by SMS, typed on the starter keypad or spoken to the Saur Mitra.

    HMAC-SHA256 over pump, booking and volume (0.1 m3 units). It opens one booking for the water that was paid, and that
    booking is then paid, so using it again gives nothing. The platform needs to know nothing about the pump to make it, and
    farmers may type their codes in any order.
    """
    tenths = (signing.milli(m3) + 50) // 100  # whole numbers, so that the firmware rounds 10.25 the same way
    msg = f"{pump_id}|{booking_id}|{tenths}".encode()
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


@dataclass
class EdgePlan:
    pump_id: str
    version: int
    slots: list[EdgeSlot]
    budget_remaining_m3: float
    load_kwh: dict[str, float] = field(default_factory=dict)  # most each machine may use today: mill, chaff, battery

    @classmethod
    def from_json(cls, d: dict) -> EdgePlan:
        known = {f.name for f in fields(EdgeSlot)}  # a plan kept on disk may be from an older or a newer version
        return cls(d["pump_id"], d["version"], [EdgeSlot(**{k: v for k, v in s.items() if k in known}) for s in d["slots"]], d["budget_remaining_m3"],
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
    """paho-mqtt uplink. With `ca`, a file with the broker's CA certificate, it speaks TLS and checks who the broker is."""

    def __init__(self, host: str = "localhost", port: int = 1883, client_id: str = "sinchai-edge",
                 user: str | None = None, password: str | None = None, ca: str | None = None):
        import paho.mqtt.client as mqtt

        self.connected = False
        self.topics: list[str] = []
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        if user:
            self.c.username_pw_set(user, password)
        if ca:
            self.c.tls_set(ca_certs=ca)
        self.c.on_connect = self._on_connect
        self.c.on_disconnect = lambda *a, **k: setattr(self, "connected", False)
        self.c.connect_async(host, port, keepalive=30)
        self.c.loop_start()

    def _on_connect(self, *a: Any, **k: Any) -> None:
        """A broker that restarted has forgotten this client, so ask for every topic again on each connection."""
        if len(a) > 3 and a[3].is_failure:
            print(f"the broker refused the connection: {a[3]}", flush=True)
            return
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


WRONG_CODES = 5  # so many wrong codes in a row,
CODE_WAIT_S = 300.0  # and no code is looked at for this long: somebody is guessing
HAND_FED = ("mill", "chaff")  # machines with a person's hands near them: they never start by themselves
READY_S = 120.0  # a press of the ready button counts for this long, and for one run: whoever pressed is still there
HORN_S = 5.0  # everybody near the machine hears this before anything moves
NO_SUN = "USF"  # undervoltage: every evening the panels give too little for the drive. It clears by itself (PKR47019 p.122, p.160)
RETRY_START_S = 30.0  # a pump that did not start, or stopped by itself, is started again
LOW_KW = {"mill": 2.0, "chaff": 0.6}  # in weaker sun a stone mill grinds badly and a cutter jams, so they are stopped
LOW_S = 180.0
PUMP_LOW_HZ = 30.0  # below this the pump motor's bearing has no film of water and the motor little cooling (Grundfos MS6000 p.11, p.12)
PUMP_REST_S = 600.0  # after LOW_S below it, or a start that the sun did not carry for as long: then it is tried again
# The drive's cable. The drive stops the motor by itself after 5 s without a request (TTO, SLL), but every request resets
# that timer, also one whose answer never arrives. So a controller that hears nothing has to be silent itself.
DEAF_S = 10.0  # without a valid answer for this long: one last stop, then silence
RAMP_DOWN_S = 20.0  # the drive's 5 s, its ramp (DEC, checked before the start: at most 10 s) and 5 s more; then the contactors open
LISTEN_EVERY_S = 30.0  # one question now and then, to see whether the drive is back
METER_SILENT_S = 180.0  # the pump runs and the water meter gives no pulse for this long: the drive's estimate takes over
OLD_DRY_S = 300.0  # it takes power and no water comes for this long, in a sun too weak to say why: the pump rests,
OLD_DRY_RESTS = 3  # and at the third rest in a row without a drop between them it is taken for a dry well
OLD_IDLE_S = 600.0  # another maker's controller, told to run and taking nothing for this long: somebody should look at its display
OLD_RUNS_ON_S = 60.0  # told to stop, and still taking power after this long: a relay that sticks, or an input that works the wrong way round
METER_DIFFERS = 0.2  # more than this between meter and drive over one run is reported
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
    flow_meter: FlowMeter | None = None  # the water meter; None = water is estimated from the drive
    horn: Callable[[bool], None] | None = None  # sounds before a mill or cutter starts
    bus_clock: Callable[[], float] | None = None  # seconds for the cable to the drive; None = the time given to step()
    plan: EdgePlan | None = None
    _wrong_codes: int = 0  # in a row
    _codes_from: datetime | None = None  # after WRONG_CODES of them no code is looked at before this
    outbox: Waiting = field(init=False)  # events that nobody has taken yet
    active: EdgeSlot | None = None
    delivered_m3: dict[str, float] = field(default_factory=dict)
    # Totals by job. A job is a booking id, or a machine and day such as "mill:2024-02-24".
    kwh_by_booking: dict[str, float] = field(default_factory=dict)
    run_start: dict[str, str] = field(default_factory=dict)  # job -> when it started, until its receipt
    run_last: dict[str, str] = field(default_factory=dict)  # job -> when it was last seen running
    drive_m3: dict[str, float] = field(default_factory=dict)  # what the drive says, beside a water meter
    estimated: dict[str, bool] = field(default_factory=dict)  # booking -> True when a part of its m3 is the drive's estimate
    readings: Readings = field(init=False)
    _underload_s: float = 0.0
    _last_ts: datetime | None = None
    _started_at: datetime | None = None
    _heard_at: float | None = None  # when the drive last answered, or when we first asked
    _heard: bool = False  # it has answered since we started. At sunrise this computer is awake before the drive
    _silent_since: float | None = None  # we keep off the drive's cable since then
    _ask_at: float = 0.0
    _saved_at: datetime | None = None
    _low_s: float = 0.0
    _idle_s: float = 0.0  # another maker's controller has been told to run and takes no power
    _runs_on_s: float = 0.0  # or it has been told to stop and still takes power
    _good_s: float = 0.0  # how long the pump has turned at PUMP_LOW_HZ or more in this run
    _weak_sun_until: dict[str, str] = field(default_factory=dict)  # machine -> the end of the slot it was stopped in; pump -> of its rest
    _turned: bool = False  # the machine that is on now has been seen turning
    waiting_ready: str | None = None  # the mill or cutter that has its time now and waits for the ready button
    _ready_at: datetime | None = None  # when the button was pressed, until a run has used it
    _horn_since: datetime | None = None
    _cleared: str | None = None  # the machine that may start now: button pressed, horn sounded
    _charger_kwh: float | None = None
    _spare: SpareSun = field(default_factory=SpareSun)
    _pulses: int | None = None  # what the water meter showed at the last look
    _meter_silent: bool = False
    _no_pulse_s: float = 0.0  # the pump has run this long since the last pulse,
    _no_pulse_m3: float = 0.0  # and this is what the drive says came in that time
    _no_water_s: float = 0.0  # another maker's controller has taken power this long since the last pulse
    _dry_rests: tuple[str, int] = ("", 0)  # the day, and how often that ended in a rest since the last pulse
    _run_m3: tuple[float, float] = (0.0, 0.0)  # drive and meter over this run, while the meter counted
    _tail: bool = False  # the pump was told to stop, but the pipe may still be running
    tripped: str | None = None
    stop_n: int = 0  # counts the stops and faults: a signed reset names the one it ends, so an old one ends nothing
    stop_seen: bool = False  # the drive has reported an emergency stop since this controller was set up, so its STO input is not bridged
    _asked_stop: str | None = None  # the machine that was refused because of that, so that it is said once
    held: bool = False  # stopped by a person, by the wire or by the machine itself: nothing runs until acknowledge()
    budget_used_m3: float = 0.0  # since the plan came; it starts with the water that has no receipt yet
    told_m3: dict[str, float] = field(default_factory=dict)  # booking -> what its last receipt said
    events: list[dict] = field(default_factory=list)
    switches: list[dict] = field(default_factory=list)  # today's changeovers, with their step logs

    def __post_init__(self) -> None:
        self.readings = Readings(self.state_dir / "readings.jsonl" if self.state_dir else None)
        self.outbox = Waiting(self.state_dir / "events.jsonl" if self.state_dir else None)

    # ---------------- plan and codes ----------------
    def load_cached_plan(self) -> None:
        if self.state_dir and (self.state_dir / "plan.json").exists():
            self.plan = EdgePlan.from_json(json.loads((self.state_dir / "plan.json").read_text()))
        if self.state_dir and (self.state_dir / "state.json").exists():  # a stop counts without a plan too
            st = json.loads((self.state_dir / "state.json").read_text())
            self.budget_used_m3 = st.get("budget_used_m3", 0.0)
            self.delivered_m3, self.told_m3 = st.get("delivered_m3", {}), st.get("told_m3", {})
            self.kwh_by_booking = st.get("kwh_by_booking", {})
            self.run_start, self.run_last = st.get("run_start", {}), st.get("run_last", {})
            self.drive_m3, self.estimated = st.get("drive_m3", {}), st.get("estimated", {})
            self.held, self.tripped, self.stop_n = st.get("held", False), st.get("tripped"), st.get("stop_n", 0)
            self.stop_seen = self.stop_seen or st.get("stop_seen", False)

    def _persist(self, plan_changed: bool = False) -> None:
        if not self.state_dir:
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        if self.plan and (plan_changed or not (self.state_dir / "plan.json").exists()):
            _write(self.state_dir / "plan.json", json.dumps(self.plan.to_json()))
        _write(self.state_dir / "state.json", json.dumps(
            {"budget_used_m3": self.budget_used_m3, "delivered_m3": self.delivered_m3, "told_m3": self.told_m3,
             "kwh_by_booking": self.kwh_by_booking, "run_start": self.run_start, "run_last": self.run_last,
             "drive_m3": self.drive_m3, "estimated": self.estimated, "held": self.held, "tripped": self.tripped, "stop_n": self.stop_n,
             "stop_seen": self.stop_seen}))

    def receive_plan(self, d: dict) -> None:
        """Take over a plan if the platform signed it, for this pump, and it is newer than the one we have."""
        p = EdgePlan.from_json(d)
        newer_by = p.version - self.plan.version if self.plan else 1
        why = ("signature" if not signing.good(self.secret, signing.plan_text(d), d.get("mac")) else
               "pump_id" if p.pump_id != self.pump_id else "version" if newer_by < 0 else None)
        if why is None and newer_by == 0:
            return  # the broker keeps the last plan and sends it again on every connection
        if why:
            self._emit("event", {"type": "plan_refused", "why": why, "version": p.version})
            return
        # Keep payment flags already granted on this device.
        if self.plan:
            paid = {s.booking_id for s in self.plan.slots if s.booking_id and s.paid}
            for s in p.slots:
                s.paid = s.paid or s.booking_id in paid
        self.plan = p
        # The platform takes the receipts off the limit. What this pump gave since the last one it cannot know yet.
        self.budget_used_m3 = sum(self.delivered_m3.get(j, 0.0) - self.told_m3.get(j, 0.0) for j in self.run_start)
        self._persist(plan_changed=True)
        self._emit("event", {"type": "plan_accepted", "version": p.version})

    def enter_code(self, booking_id: str, code: str) -> bool:
        return self.enter_code_any(code, booking_id) is not None

    def enter_code_any(self, code: str, of: str | None = None) -> str | None:
        """A code typed on the keypad, without saying whose it is: the booking it was made for. Somebody who guesses gets
        WRONG_CODES tries, and then the keypad waits."""
        slots = [s for s in (self.plan.slots if self.plan else []) if s.booking_id and of in (None, s.booking_id)]
        if self._codes_from and self._last_ts and self._last_ts < self._codes_from:
            return self._refuse_code(of, "wait")
        for s in slots:
            if self.secret and hmac.compare_digest(unlock_code(self.secret, self.pump_id, s.booking_id, s.m3).encode(), code.encode()):
                self._wrong_codes = 0
                if s.paid:
                    return self._refuse_code(s.booking_id, "used")
                for t in slots:
                    t.paid = t.paid or t.booking_id == s.booking_id
                self._persist(plan_changed=True)
                self._emit("event", {"type": "unlocked", "booking_id": s.booking_id})
                return s.booking_id
        self._wrong_codes += 1
        if self._wrong_codes >= WRONG_CODES and self._last_ts:
            self._wrong_codes, self._codes_from = 0, self._last_ts + timedelta(seconds=CODE_WAIT_S)
        return self._refuse_code(of, "wrong")

    def _refuse_code(self, booking_id: str | None, why: str) -> None:
        self._emit("event", {"type": "unlock_rejected", "booking_id": booking_id, "why": why})

    def command(self, msg: dict, now: datetime) -> None:
        """A command from outside. Stopping is always allowed. What lets a machine run again has to be signed: a code signs
        itself, and a reset names the stop that it ends."""
        kind = msg.get("type")
        if kind == "unlock":
            if msg.get("booking_id"):
                self.enter_code(msg["booking_id"], msg["code"])
            else:
                self.enter_code_any(msg["code"])
        elif kind == "stop":
            self.stop(now)
        elif kind == "reset_fault":
            n = msg.get("stop_n")
            why = ("signature" if type(n) is not int or not signing.good(
                       self.secret, signing.command_text(kind, self.pump_id, n), msg.get("mac")) else
                   "old" if n != self.stop_n or not (self.held or self.tripped) else None)
            if why:
                self._emit("event", {"type": "command_refused", "command": kind, "why": why, "ts": now.isoformat()})
            else:
                self.acknowledge(now)

    # ---------------- uplink ----------------
    def _emit(self, kind: str, payload: dict) -> None:
        """Events wait in the outbox until they are sent. A reading that nobody hears is kept once a minute."""
        msg = {"pump_id": self.pump_id, **payload}
        self.events.append({"kind": kind, **msg})
        if kind == "event":
            self.outbox.add(msg)
        self.flush()
        if kind == "telemetry" and not (self.uplink.connected and self.uplink.publish(f"sinchai/{self.pump_id}/telemetry", msg)):
            self.readings.add(msg)

    def flush(self, most: int = 200) -> int:
        """Send what waited: events first, then stored readings. Not all of them at once after days without a network."""
        n = 0
        while self.outbox.kept and self.uplink.connected and self.uplink.publish(
                f"sinchai/{self.pump_id}/event", self.outbox.kept[0]):
            self.outbox.sent()
            n += 1
        while not self.outbox.kept and self.readings.kept and n < most and self.uplink.connected and self.uplink.publish(
                f"sinchai/{self.pump_id}/telemetry", self.readings.kept[0]):
            self.readings.sent()
            n += 1
        return n

    # ---------------- the ready button and the horn ----------------
    def press_ready(self, now: datetime, by: str = "button") -> None:
        """Somebody stands at the mill or the cutter, sees that all hands are clear, and lets it start once. A press while one
        of them runs does nothing: that run may end by itself, and the next one needs somebody who looks again."""
        if self.held or self.tripped or (self.active is not None and self.active.kind in HAND_FED):
            return
        self._ready_at = now
        self._emit("event", {"type": "ready_pressed", "load": self.waiting_ready, "by": by, "ts": now.isoformat()})

    def _sound(self, now: datetime | None) -> None:
        """Horn on since `now`, or off."""
        if self.horn is not None and (now is None) != (self._horn_since is None):
            self.horn(now is not None)
        self._horn_since = now

    def _forget_ready(self) -> None:
        self._sound(None)
        self._ready_at = self._cleared = self.waiting_ready = None

    def _once_ready(self, want: EdgeSlot | None, now: datetime) -> EdgeSlot | None:
        """A mill or cutter passes here only after the ready button and then the horn; the pump always."""
        self.waiting_ready = None
        kind = want.kind if want is not None else None
        if kind != self._cleared:
            self._cleared = None
        if kind not in HAND_FED:
            self._sound(None)
            return want
        if not self.stop_seen:
            if self._asked_stop != kind:
                self._emit("event", {"type": "stop_not_seen", "load": kind, "ts": now.isoformat()})
            self._asked_stop = kind
            self._sound(None)
            return None
        if self._cleared == kind:
            return want
        if self._ready_at is None or not 0 <= (now - self._ready_at).total_seconds() <= READY_S:
            self._sound(None)
            self.waiting_ready = kind
            return None
        if self._horn_since is None:
            self._sound(now)
            self._emit("event", {"type": "horn", "load": kind, "seconds": HORN_S, "ts": now.isoformat()})
        self._horn_since = min(self._horn_since, now)  # the clock was set back: sound it in full again
        if (now - self._horn_since).total_seconds() < HORN_S:
            return None
        self._sound(None)
        self._cleared, self._ready_at = kind, None  # good for one run
        return want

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
    def _motor(s: EdgeSlot) -> str:
        return "pump" if s.kind == "water" else s.kind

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
            if now.isoformat() < self._weak_sun_until.get("pump", ""):
                return None
            return slot if self.delivered_m3.get(slot.booking_id or "-", 0.0) < slot.m3 - 1e-6 else None
        if self.output is None or slot.kind not in ("water", "mill", "chaff"):
            return None
        load = "mill" if slot.kind == "water" else slot.kind  # unpaid water: do not waste the sun
        if self._load_left(load, slot.start[:10]) <= 0.01 or now.isoformat() < self._weak_sun_until.get(load, ""):
            return None
        return slot if load == slot.kind else EdgeSlot(slot.start, slot.end, load)

    def stop(self, now: datetime | None = None) -> None:
        """A person says stop. This one is always sent, also to a drive that we no longer hear."""
        with contextlib.suppress(OSError):
            self.drive.stop()
        self._hold("person", now)

    def _hold(self, by: str, now: datetime | None) -> None:
        """Nothing starts again by itself, not even for the next farmer or after a power cut: somebody may have a hand in
        the machine. acknowledge() lets the plan go on. `by`: "person"; "wire", the red button, which cuts the drive's
        torque without us; "machine", a mill or cutter that stopped turning and nobody knows why."""
        if self.held:
            return
        self.held = True
        self.stop_n += 1
        self._persist()
        self._emit("event", {"type": "stopped", "by": by, **({"ts": now.isoformat()} if now else {})})

    def _trip(self, why: str) -> None:
        """Something is wrong and a person has to look at it. Kept through a power cut like a stop: the drive forgets most of
        its faults without power, and a contactor that sticks now and then looks healthy in the morning."""
        self.tripped = why
        self.stop_n += 1
        self._persist()

    def acknowledge(self, now: datetime | None = None) -> None:
        """Someone has looked at the machine and fixed the cause: clear the fault or the stop and let the plan go on."""
        t = None
        with contextlib.suppress(OSError):
            t = self.drive.read_telemetry() if self._silent_since is None else None
        if t.sto if t is not None else self._button_pressed():
            self._emit("event", {"type": "reset_refused", "why": "the emergency stop is still pressed",
                                 **({"ts": now.isoformat()} if now else {})})
            return
        if now and self.active and not self.tripped and t is not None and t.fault and t.fault != NO_SUN:
            self.step(now)  # the drive tripped after the last look at it: note the fault and end the slot first
        # Never a reset under a running motor. A silent drive gets none: its fault shows when it is back.
        if (self.tripped or self.held or self.active is None) and self._silent_since is None:
            with contextlib.suppress(OSError):
                self.drive.reset_fault()
        was, self.tripped, self._underload_s = self.tripped or ("stopped" if self.held else None), None, 0.0
        self._no_water_s, self._dry_rests = 0.0, ("", 0)
        self.held = False
        self._persist()
        if was:
            self._emit("event", {"type": "acknowledged", "fault": was, **({"ts": now.isoformat()} if now else {})})

    def _button_pressed(self) -> bool:
        """The red button on an input of our own, beside another maker's controller. An Altivar reports it itself."""
        pressed = getattr(self.drive, "stop_pressed", None)
        return pressed is not None and pressed()

    def _see_stop(self, now: datetime) -> None:
        if not self.stop_seen:
            self.stop_seen = True
            self._emit("event", {"type": "stop_seen", "ts": now.isoformat()})
        self._hold("wire", now)

    def _stop_drive(self) -> None:
        """A drive that does not hear this is told again at the next step, which finds it still running."""
        if self._silent_since is None:
            with contextlib.suppress(OSError):
                self.drive.stop()

    # ---------------- the cable to the drive ----------------
    def _listen(self, now: datetime) -> DriveTelemetry | None:
        """One reading, or None when the drive does not answer or we keep silent."""
        s = self.bus_clock() if self.bus_clock else now.timestamp()
        if self._silent_since is not None:
            if self.output is not None and s - self._silent_since >= RAMP_DOWN_S:
                self.output.let_go()
            if s < self._ask_at:
                return None
            self._ask_at = s + LISTEN_EVERY_S
        try:
            t = self.drive.read_telemetry()
            if self._silent_since is not None:  # it is back; we go on only from a stopped drive
                if t.state == "operation_enabled" or t.freq_hz > 0:
                    self.drive.stop()
                    return None
                self.drive.commission()  # it may have lost its power, and with it these settings
        except OSError:
            if self._heard_at is None:
                self._heard_at = s
            elif self._silent_since is None and s - self._heard_at >= DEAF_S:
                self._go_silent(s, now)
            return None
        if self._silent_since is not None:
            if self._heard:
                self._emit("event", {"type": "drive_answers", "after_s": round(s - self._silent_since), "ts": now.isoformat()})
            self._silent_since = None
        self._heard_at, self._heard = s, True
        return t

    def _go_silent(self, s: float, now: datetime) -> None:
        self._stop_drive()  # it may still hear us
        self._silent_since, self._ask_at = s, s + LISTEN_EVERY_S
        if self._heard:
            self._emit("event", {"type": "drive_silent", "load": self.active.kind if self.active else None, "ts": now.isoformat()})
        if self.active:
            self._close_slot(now)
        if self.output is not None:
            self.output.give_up()
        self._forget_ready()
        if self.charger is not None:  # nobody knows whether the drive is searching for the best working point
            self.charger.enable(self._spare.step(0.0, spare=False, low=False, allowed=False))
        self._persist()

    # ---------------- control loop ----------------
    @property
    def switching(self) -> bool:
        """The horn sounds or a changeover is under way: step the controller about once a second until it is done."""
        return self._changing or self._horn_since is not None

    @property
    def _changing(self) -> bool:
        return self.output is not None and self.output.target is not None

    def step(self, now: datetime) -> DriveTelemetry | None:
        """One look at the drive and what follows from it. None when the drive did not answer."""
        self._close_cut_runs(now)
        t = self._listen(now)
        if t is None:
            if self._button_pressed():
                self._see_stop(now)
                self._stop_drive()
            self._emit("telemetry", {"ts": now.isoformat(), "drive_ok": False, "state": None, **self._now_running()})
            return None
        dt_h = 0.0 if self._last_ts is None else max((now - self._last_ts).total_seconds(), 0) / 3600
        self._last_ts = now
        n_events = len(self.events)
        self._measure(t, now, dt_h)
        if not getattr(self.drive, "knows_speed", True):
            before = self._runs_on_s
            self._runs_on_s = before + dt_h * 3600 if t.state != "operation_enabled" and t.power_kw > self.drive.min_kw else 0.0
            if before < OLD_RUNS_ON_S <= self._runs_on_s:
                self._emit("event", {"type": "controller_runs_on", "power_kw": t.power_kw, "ts": now.isoformat()})

        if t.fault and t.fault not in (NO_SUN, self.tripped):
            self._trip(t.fault)
            self._emit("event", {"type": "drive_fault", "fault": t.fault, "lft": t.fault_lft, "ts": now.isoformat()})
        lost = (self.output is not None and self.active is not None and not self._changing
                and not self.output.ready(self._motor(self.active)))
        if lost and not t.sto:  # K2 and K3 also drop through the stop relay: was it a red button, pressed just after that reading?
            with contextlib.suppress(OSError):
                t = self.drive.read_telemetry()
        if t.sto:  # seen at any moment, also while nothing runs: letting the button go must not start anything
            self._see_stop(now)
            if self.output is not None:  # the motor has no current any more. The next start looks at all three contactors again
                self.output.let_go()
        elif self._stands_still(t):
            self._hold("machine", now)
        elif t.fault == NO_SUN and self.active and self.active.kind == "water" and self._good_s < LOW_S:
            self._rest_pump(t, now)  # at sunrise the drive wakes up, starts the pump, and its supply falls away under the load
        if lost and not t.sto:
            self.output.lost(now.timestamp())
            self._changeover_failed(now)

        if self.tripped or t.fault or self.held:
            want = None
            self._forget_ready()
        else:
            want = self._once_ready(self._wanted(self._slot_at(now), now), now)
        if self.active and want and self._job(self.active) == self._job(want):
            self.active = want  # the same farmer's next slot, or a new plan: the machine keeps running
        elif self.active:
            self._close_slot(now)
        if self._changing:
            self._continue_changeover(want, now)
        elif want is not None and self.active is None:
            self._begin(want, now)
        elif want is not None:
            self._keep_running(t, now)
        elif t.state == "operation_enabled":
            self._stop_drive()
        self._charge(t, want, now, dt_h * 3600)

        if (len(self.events) > n_events or self._saved_at is None
                or (now - self._saved_at).total_seconds() >= SAVE_EVERY_S):
            self._saved_at = now
            self._persist()
        self._emit("telemetry", {"ts": now.isoformat(), "drive_ok": True, **t.model_dump(exclude={"ts"}), **self._now_running()})
        return t

    def _now_running(self) -> dict:
        return {"active_booking": self.active.booking_id if self.active else None, "load": self.active.kind if self.active else None,
                "held": self.held, "tripped": self.tripped, "stop_n": self.stop_n, "stop_seen": self.stop_seen,
                "waiting_ready": self.waiting_ready, "budget_left_m3": round(self._budget_left(), 2)}

    def _stands_still(self, t: DriveTelemetry) -> bool:
        """A mill or cutter that should turn and does not. A drive in too little sun waits at 0 Hz and goes on by itself
        when the cloud has passed, so that counts too."""
        if self.active is None or self.active.kind not in HAND_FED or (t.fault and t.fault != NO_SUN):
            return False
        self._turned = self._turned or t.freq_hz > 0
        return t.state != "operation_enabled" or (self._turned and t.freq_hz == 0)

    def _measure(self, t: DriveTelemetry, now: datetime, dt_h: float) -> None:
        """Add what just happened to the running job's totals, and watch for a dry well or a starved mill."""
        counted, runs = self._read_meter(), t.state == "operation_enabled"
        if counted > 0:
            self._no_water_s, self._dry_rests = 0.0, ("", 0)
        if self.active is not None and self.active.kind == "water":
            m3 = self._water_m3(self._job(self.active), self.meter.estimate(t).flow_m3h * dt_h if runs else 0.0, counted,
                                dt_h if runs else 0.0, now)
            self.delivered_m3[self._job(self.active)] = self.delivered_m3.get(self._job(self.active), 0.0) + m3
            self.budget_used_m3 += m3
        elif self._tail:  # the last water of the farmer before: nobody pays for it, but it came out of the ground
            self.budget_used_m3 += counted
            self._tail = runs or t.freq_hz > 0
        if self.active is None or not runs:
            return
        job = self._job(self.active)
        self.kwh_by_booking[job] = self.kwh_by_booking.get(job, 0.0) + t.power_kw * dt_h
        self.run_last[job] = now.isoformat()
        if self.active.kind in HAND_FED:
            kind = self.active.kind
            self._low_s = self._low_s + dt_h * 3600 if t.power_kw < LOW_KW[kind] and not self._changing else 0.0
            if self._low_s >= LOW_S:
                self._low_s, self._weak_sun_until[kind] = 0.0, self.active.end
                self._emit("event", {"type": f"{kind}_low_sun", "power_kw": t.power_kw, "ts": now.isoformat()})
            return
        if not getattr(self.drive, "knows_speed", True):  # it reports no faults: all we see is that it does not run
            before, self._idle_s = self._idle_s, self._idle_s + dt_h * 3600 if t.freq_hz == 0 else 0.0
            if before < OLD_IDLE_S <= self._idle_s:
                self._emit("event", {"type": "controller_idle", "booking_id": self.active.booking_id, "ts": now.isoformat()})
            self._no_water_s += dt_h * 3600 if self.flow_meter is not None and t.power_kw > self.drive.min_kw and counted == 0 else 0.0
        self._low_s = self._low_s + dt_h * 3600 if 0 < t.freq_hz < PUMP_LOW_HZ else 0.0
        self._good_s += dt_h * 3600 if t.freq_hz >= PUMP_LOW_HZ else 0.0
        if self.tripped is None and (self._low_s >= LOW_S or self._no_water_s >= OLD_DRY_S):
            self._rest_pump(t, now)
        expected = float(self.meter.pump.power_at_speed(t.freq_hz / 50)) if t.freq_hz > 0 else 0.0
        self._underload_s = self._underload_s + dt_h * 3600 if self.dry_guard.underloaded(expected, t.power_kw) else 0.0
        if self._underload_s >= self.dry_guard.persist_s:
            self._dry_well(now)

    def _dry_well(self, now: datetime) -> None:
        self._trip("dry_run")
        self._stop_drive()
        self._emit("event", {"type": "dry_run_cutoff", "booking_id": self._job(self.active), "ts": now.isoformat()})

    def _rest_pump(self, t: DriveTelemetry, now: datetime) -> None:
        """Too little sun for the pump's motor. It stands for a while and is then tried again, in this slot or in the next one of
        whoever has paid: only a start shows whether there is enough sun. Beside another maker's controller nobody knows the speed, so
        a dry well looks the same; there only water shows that it was the sun."""
        self._low_s = self._no_water_s = 0.0
        if self.flow_meter is not None and not getattr(self.drive, "knows_speed", True):
            day = f"{now:%Y-%m-%d}"
            self._dry_rests = (day, self._dry_rests[1] + 1 if self._dry_rests[0] == day else 1)
            if self._dry_rests[1] >= OLD_DRY_RESTS:
                self._dry_well(now)
                return
        self._weak_sun_until["pump"] = until = (now + timedelta(seconds=PUMP_REST_S)).isoformat(timespec="minutes")
        self._emit("event", {"type": "pump_low_sun", "booking_id": self.active.booking_id if self.active else None, "freq_hz": t.freq_hz,
                             "until": until, "ts": now.isoformat()})

    def _read_meter(self) -> float:
        """m3 through the water meter since the last look."""
        if self.flow_meter is None:
            return 0.0
        before = self._pulses
        with contextlib.suppress(OSError):
            self._pulses = self.flow_meter.pulses()
        if before is None or self._pulses is None or self._pulses < before:  # the first look, or the counter began again
            return 0.0
        return (self._pulses - before) * self.flow_meter.litres_per_pulse / 1000

    def _water_m3(self, job: str, drive: float, counted: float, dt_h: float, now: datetime) -> float:
        """What the farmer pays for. The water meter decides as long as it counts, so water that did not come is not billed.
        When the pump runs and no pulse comes, a wire is probably broken: then the drive's estimate counts, also for the
        minutes in which we waited for a pulse."""
        if self.flow_meter is None:
            return drive
        self.drive_m3[job] = self.drive_m3.get(job, 0.0) + drive
        if self._meter_silent:  # what it may show when it is back has been billed by the estimate already
            self.estimated[job] = self.estimated.get(job, False) or drive > 0
            self._meter_silent = counted == 0
            if counted > 0:  # the wait begins again: those minutes are billed
                self._no_pulse_s = self._no_pulse_m3 = 0.0
            return drive
        if counted > 0:
            self._no_pulse_s = self._no_pulse_m3 = 0.0
        else:
            self._no_pulse_s += dt_h * 3600
            self._no_pulse_m3 += drive
        self._run_m3 = (self._run_m3[0] + drive, self._run_m3[1] + counted)
        if self._no_pulse_s < METER_SILENT_S or self._no_pulse_m3 < 3 * self.flow_meter.litres_per_pulse / 1000:
            return counted
        if not getattr(self.drive, "knows_speed", True):  # power and no water: a dry well or a broken wire, and nobody can tell which
            self._no_pulse_s = self._no_pulse_m3 = 0.0
            self._dry_well(now)
            return counted
        self._meter_silent, self.estimated[job] = True, True
        self._run_m3 = (self._run_m3[0] - self._no_pulse_m3, self._run_m3[1])
        self._emit("event", {"type": "meter_silent", "booking_id": job, "since_s": round(self._no_pulse_s), "ts": now.isoformat()})
        return self._no_pulse_m3

    def _begin(self, want: EdgeSlot, now: datetime) -> None:
        motor = self._motor(want)
        if self.output is not None and not self.output.ready(motor):
            self.output.request(motor, now.timestamp())
            return
        self._started_at = now
        try:
            if wrong := first_wrong(self.drive, motor, contactors=self.output is not None):
                self._not_set_up(wrong, motor, now)
                return
            self.drive.start(50.0)
        except OSError as e:  # the drive did not answer: the next steps try again
            self._emit("event", {"type": "start_failed", "booking_id": want.booking_id, "why": str(e)[:80], "ts": now.isoformat()})
            self._started_at = self._cleared = None  # a mill or cutter needs the button again
            return
        self._open(want, now)

    def _open(self, want: EdgeSlot, now: datetime) -> None:
        self.active = want
        self._started_at = now
        self._turned, self._low_s, self._good_s, self._idle_s = False, 0.0, 0.0, 0.0
        self._no_pulse_s, self._no_pulse_m3, self._run_m3 = 0.0, 0.0, (0.0, 0.0)
        self.run_start.setdefault(self._job(want), now.isoformat())
        self._emit("event", {"type": "slot_started", "booking_id": want.booking_id, "load": want.kind, "ts": now.isoformat()})

    def _keep_running(self, t: DriveTelemetry, now: datetime) -> None:
        """The drive should be running the pump; if it is not, start it again. A submersible pump has no hand near it. A mill
        or cutter in this state has been held already."""
        if t.state == "operation_enabled" or (self._started_at and (now - self._started_at).total_seconds() < RETRY_START_S):
            return
        self._started_at = now
        self._emit("event", {"type": "restart", "booking_id": self.active.booking_id if self.active else None,
                             "state": t.state, "ts": now.isoformat()})
        with contextlib.suppress(OSError):  # tried again after RETRY_START_S
            self.drive.start(50.0)

    def _continue_changeover(self, want: EdgeSlot | None, now: datetime) -> None:
        out = self.output
        assert out is not None
        before, asked = out.current, out.target or ""
        motor = None if want is None else self._motor(want)
        with contextlib.suppress(OSError):  # the same step again at the next look
            out.step(now.timestamp(), wanted=motor == out.target)
        if out.failed:
            self._forget_ready()
            if out.wrong:
                self._not_set_up(out.wrong, asked, now)
            else:
                self._changeover_failed(now)
            return
        if self.active is None and want is not None and motor == (out.target or out.current) and (
                out.state == "start" or out.log[-1]["step"] == "running"):
            self._open(want, now)  # the contactor is closed and the run command is given: this job's energy counts
        if out.target is None:
            if self.active is None:  # the contactor is in, the motor is off: a mill or cutter needs the button again
                self._cleared = None
            rec = {"at": now.isoformat(timespec="minutes"), "from": before, "to": out.current, "seconds": out.log[-1]["t"],
                   "steps": list(out.log)}
            self.switches.append(rec)
            self._emit("event", {"type": "changeover", "ts": now.isoformat(), **{k: rec[k] for k in ("from", "to", "seconds")}})

    def _not_set_up(self, wrong: dict, motor: str, now: datetime) -> None:
        """The drive would not do what it is told, or not protect this motor. Looked at again after the reset."""
        self._forget_ready()
        self._trip("drive_setup")
        self._emit("event", {"type": "drive_not_set_up", "load": "water" if motor == "pump" else motor, **wrong, "ts": now.isoformat()})

    def _changeover_failed(self, now: datetime) -> None:
        self._trip("changeover")
        self._emit("event", {"type": "changeover_failed", "why": self.output.failed, "ts": now.isoformat()})

    def _charge(self, t: DriveTelemetry, want: EdgeSlot | None, now: datetime, dt_s: float) -> None:
        """The charger gets sun only when the drive cannot use it: at full speed, or stopped with nothing to run. SpareSun keeps
        it from being switched with every cloud."""
        if self.charger is None:
            return
        job, day = f"battery:{now:%Y-%m-%d}", f"{now:%Y-%m-%d}"
        total = self.charger.energy_kwh()
        if self._charger_kwh is not None and total > self._charger_kwh:
            self.kwh_by_booking[job] = self.kwh_by_booking.get(job, 0.0) + total - self._charger_kwh
            self.run_last[job] = now.isoformat()
        self._charger_kwh = total
        spare = t.freq_hz >= 49.5 or (want is None and not self._changing and t.freq_hz == 0.0)
        on = self._spare.step(dt_s, spare, low=t.state == "operation_enabled" and t.freq_hz < LOW_HZ,
                              allowed=self.plan is not None and self._load_left("battery", day) > 0.005)
        if on and job not in self.run_start:
            self.run_start[job] = now.isoformat()
        self.charger.enable(on)
        if job in self.run_start and self._load_left("battery", day) <= 0.005:
            self._receipt(job, now.isoformat())

    def finish_day(self, now: datetime | None) -> None:
        """Sundown: close whatever is running and report the battery charge of the day."""
        if self.active and now:
            self._close_slot(now)
        for job in list(self.run_start):
            self._receipt(job, now.isoformat() if now and job.startswith("battery:") else None)

    def _close_cut_runs(self, now: datetime) -> None:
        """A run that ended with the power has no receipt yet. It goes on under its first start time if it is still its turn. If not,
        it ends where it was last seen running, so the water stands beside the hours in which it came."""
        going = {f"battery:{now:%Y-%m-%d}", self._job(self.active) if self.active else None}
        if cut := [job for job in self.run_start if job not in going]:
            want = self._wanted(self._slot_at(now), now)
            for job in cut:
                if want is None or job != self._job(want):
                    self._receipt(job)

    def _receipt(self, job: str, end: str | None = None) -> None:
        """m3 and kwh are the job's totals so far, so a lost or repeated message never loses or doubles water. `end` is None when a
        power cut ended the run."""
        last = self.run_last.pop(job, None)
        start = self.run_start.pop(job, end or last)
        end = end or last or start
        kwh = round(self.kwh_by_booking.get(job, 0.0), 4)
        if job.split(":")[0] in (*HAND_FED, "battery"):
            self._emit("event", {"type": "load_completed", "load": job.split(":")[0], "day": job.split(":")[1], "ts": end,
                                 "start": start, "kwh": kwh})
            return
        by_meter = self.flow_meter is not None and not self.estimated.get(job, False)
        self.told_m3[job] = self.delivered_m3.get(job, 0.0)
        self._emit("event", {
            "type": "slot_completed", "booking_id": job, "ts": end, "start": start,
            "m3": round(self.delivered_m3.get(job, 0.0), 3), "kwh": kwh,
            "method": "meter" if by_meter else "drive-estimate", "meter_k": round(self.meter.k, 4),
            **({"drive_m3": round(self.drive_m3.get(job, 0.0), 3)} if self.flow_meter is not None else {}),
        })

    def _close_slot(self, now: datetime) -> None:
        s = self.active
        self.active = self._cleared = None
        self._stop_drive()
        if s is None:
            return
        job = self._job(s)
        if s.kind != "water":
            self._receipt(job, now.isoformat())
            return
        self._tail = True
        drive, metered = self._run_m3
        if drive >= 1.0 and abs(metered - drive) > METER_DIFFERS * drive:
            self._emit("event", {"type": "meter_mismatch", "booking_id": job, "meter_m3": round(metered, 2), "drive_m3": round(drive, 2),
                                 "ts": now.isoformat()})
        self._receipt(job, now.isoformat())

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
                "active": a.booking_id if a else None, "tripped": self.tripped, "held": self.held, "stop_n": self.stop_n,
                "stop_seen": self.stop_seen,
                "drive_silent": self._silent_since is not None, "waiting_ready": self.waiting_ready,
                "budget_left_m3": round(self._budget_left(), 2), "outbox": len(self.outbox) + len(self.readings),
                "uplink": self.uplink.connected,
                "output": None if out is None else {
                    "motor": out.current, "switching_to": out.target, "step": out.state if out.target else None,
                    "contactors": {v["contactor"]: out.contactors.feedback(v["contactor"]) for v in LOADS.values()}},
                "loads_kwh": {k: round(self.load_kwh(k, day), 3) for k in ("mill", "chaff", "battery")},
                "charging_kw": round(self.charger.power_kw(), 2) if self.charger else None,
                "changeovers": len(self.switches), "last_changeover": self.switches[-1] if self.switches else None}
