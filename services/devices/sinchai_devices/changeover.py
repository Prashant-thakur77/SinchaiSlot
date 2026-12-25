"""One Altivar Solar drive, three motors: the output changeover sequence.

Wiring (single-line, see LOADS and SLD below):

    PV array ── DC isolator ──┬── ATV320 Solar (DC input) ── U V W ──┬── K1 ── pump motor   (configuration 0)
                              │                                     ├── K2 ── flour mill   (configuration 1)
                              │                                     └── K3 ── chaff cutter (configuration 2)
                              └── DC MPPT charge controller ── battery-pack charging bay

  * Each coil runs through the normally-closed auxiliary contacts of the other two contactors, so two motors can never be
    on the drive output at once. K1 and K2 are also interlocked mechanically (one LAD9V2); K3 is not.
  * Each contactor also holds itself through the drive's relay R2 ("drive running") until the motor stands, so none opens
    under load when the controller restarts.
  * Battery packs are charged on the DC side, from the PV bus upstream of the drive, by their own charge
    controller. They are never fed from the drive's AC output. The charger takes only sun the drive is not
    using (pump at full speed, or the drive stopped).
  * The drive runs in multimotor mode (CHM, NVE41295 p.290-294; ATV320 Solar function table PKR47019 p.155):
    one stored configuration per motor, each with its own motor data, auto-tune and ramps.

The sequence (one step per state). The Edge runs it and makes every check, through a feedback contact on each contactor. The
drive does not take part in them: the Altivar Solar has no output contactor command (OCC, PKR47019 p.96).
  1. stop      ramp stop (CMD = switch on); the drive decelerates at DEC
  2. zero      wait until output frequency RFR (3202) reads 0.0 Hz and the drive is not running
  3. open      open the present contactor; its feedback must read open (else: stuck closed)
  4. select    set control-word bits 12/13 for the new configuration; wait for CNFS (8020) to report it.
               The drive only switches at standstill (NVE41295 p.290), and its fault settings change with the motor, so what it
               does when the controller goes silent is written again and its other settings are read: a drive that is not set
               up for this motor (docs/schneider/commissioning.yaml) ends the sequence before any contactor closes
  5. interlock every contactor feedback must read open before any coil is energised
  6. close     close the new contactor; feedback must read closed within 0.15 s (else: did not close)
  7. start     run command with the new configuration's ramp. The mill starts with its hopper shut and
               only opens it at speed, so it starts unloaded
  8. running   at speed

The motor is started only if the plan still wants it when its contactor is in (`wanted`). A slot that has ended, a
fault or a stop command ends the sequence with the contactor in and the motor off. After a failure no motor counts
as connected, so the next request checks all three contactors again.

The ramps are the drive's own settings (DEC, ACC). Nothing here has run on hardware yet.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Protocol

from .adapter import MOTOR_KW, DriveAdapter
from .commissioning import first_wrong

SILENT = (OSError, TimeoutError)  # the drive did not answer on Modbus

LOADS: dict[str, dict] = {
    "pump": {"config": 0, "contactor": "K1", "label": "Pump", "kw": MOTOR_KW[0], "start": "Pump curve; no special start"},
    "mill": {"config": 1, "contactor": "K2", "label": "Flour mill", "kw": MOTOR_KW[1],
             "start": "Starts with the hopper shut; grain is fed only once the mill is at speed"},
    "chaff": {"config": 2, "contactor": "K3", "label": "Chaff cutter", "kw": MOTOR_KW[2],
              "start": "Starts with the feed rollers idle"},
}
COILS = ("K1", "K2", "K3")
STILL_A = 0.5  # LCR below this: no current through the motor. At 0 Hz the drive may still send its braking current (ADC)
NOT_WANTED = "not wanted any more; the motor stays off"
DC_SIDE = {"battery": {"label": "Battery packs", "device": "DC MPPT charge controller on the PV bus",
                       "rule": "Takes only sun the drive is not using; never fed from the drive output"}}

STEPS = [
    ("stop", "Ramp stop", "CMD 8501 = switch on (disable operation)", "NVE41308 p.46, p.51"),
    ("zero", "Verify 0 Hz", "RFR 3202 = 0.0 Hz and the drive is not running", "NVE41295 p.290"),
    ("open", "Open the present contactor", "Its feedback contact must read open, or everything stops", "Checked by our controller"),
    ("select", "Load the next motor configuration", "CMD bits 12/13 (CNF1 = C112, CNF2 = C113); CNFS 8020 confirms, and its settings are read",
     "NVE41295 p.290-294; PKR47019 p.155"),
    ("interlock", "Check the interlock", "All three contactor feedbacks read open", "Mechanical + electrical interlock"),
    ("close", "Close the next contactor", "Its feedback contact must read closed within 0.15 s, or everything stops",
     "Checked by our controller; closed before Run, PKR47019 p.177"),
    ("start", "Restart on the new ramp", "CMD 8501 = enable operation; ACC of the new configuration", "NVE41308 p.51-52"),
    ("running", "At speed", "Mill: open the hopper now", ""),
]


class Contactors(Protocol):
    def set(self, name: str, closed: bool) -> None: ...
    def feedback(self, name: str) -> bool: ...  # True = closed (auxiliary contact)


@dataclass
class SimContactors:
    """Three interlocked contactors with auxiliary feedback. `stuck_closed` / `fails_to_close` inject faults."""

    closed: dict[str, bool] = field(default_factory=lambda: {"K1": True, "K2": False, "K3": False})
    stuck_closed: str | None = None
    fails_to_close: str | None = None

    def set(self, name: str, closed: bool) -> None:
        if closed and any(v for k, v in self.closed.items() if k != name):
            return  # electrical interlock: the coil circuit is open while another contactor is closed
        if not closed and name == self.stuck_closed:
            return
        if closed and name == self.fails_to_close:
            return
        self.closed[name] = closed

    def feedback(self, name: str) -> bool:
        return self.closed[name]


@dataclass
class Changeover:
    """Tick-driven state machine. Call request(load), then step(t) every tick until done or failed."""

    drive: DriveAdapter
    contactors: Contactors
    current: str | None = "pump"  # the motor behind the drive; None = not known, as after a failure
    stop_timeout_s: float = 30.0
    select_timeout_s: float = 2.0
    close_timeout_s: float = 0.15  # after this the feedback contact is asked for the last time
    start_ref_hz: float = 50.0
    state: str = "idle"
    target: str | None = None
    failed: str | None = None
    wrong: dict | None = None  # the drive's setting that ended the last one
    log: list[dict] = field(default_factory=list)
    _t0: float = 0.0
    _since: float = 0.0

    def request(self, load: str, t: float) -> None:
        if load not in LOADS:
            raise KeyError(f"{load} is not on the drive output (batteries charge on the DC side)")
        if self.ready(load):
            return
        self.target, self.failed, self.wrong, self.log = load, None, None, []
        self._t0 = t
        self._go("stop", t, f"{LOADS[self.current]['label'] if self.current else 'Nothing'} → {LOADS[load]['label']}")

    def ready(self, load: str) -> bool:
        """This motor is the one wired to the drive now: a run command is all it needs."""
        return self.state == "idle" and load == self.current and self.contactors.feedback(LOADS[load]["contactor"])

    @property
    def done(self) -> bool:
        return self.state == "idle" and self.target is None

    def _go(self, state: str, t: float, detail: str) -> None:
        self.state, self._since = state, t
        self.log.append({"t": round(t - self._t0, 2), "step": state, "detail": detail})

    def _fail(self, t: float, why: str) -> None:
        self.failed = why
        with contextlib.suppress(*SILENT):  # the coils go off whether or not the drive answers
            self.drive.stop()
        self._open_all()
        self._go("failed", t, why)
        self.state, self.target, self.current = "idle", None, None

    def lost(self, t: float) -> None:
        """The contactor of the running motor has opened by itself. The drive says nothing about that (OPL = OAC) and would catch
        the motor again when the contactor is back, so somebody has to look first."""
        self._t0, self.wrong = t, None
        self._fail(t, f"{LOADS[self.current]['contactor']} opened while its motor ran: all coils off")

    def _set_up(self, t: float, of_the_drive: bool) -> bool:
        self.wrong = first_wrong(self.drive, self.target, True, of_the_drive)
        if self.wrong:
            self._fail(t, "{setting} reads {reads}, needs {needs}".format(**self.wrong))
        return self.wrong is None

    def _open_all(self) -> None:
        for k in COILS:
            self.contactors.set(k, False)

    def give_up(self) -> None:
        """The drive does not answer any more: end the sequence and leave the contactors as they are, because the motor may
        still turn. let_go() opens them once it cannot."""
        self.state, self.target, self.current = "idle", None, None

    def let_go(self) -> None:
        self.give_up()
        self._open_all()

    def _finish(self, t: float, step: str, detail: str) -> None:
        self.current = self.target
        self._go(step, t, detail)
        self.state, self.target = "idle", None

    def step(self, t: float, wanted: bool = True) -> None:
        """One look at the drive. `wanted` is False when the plan no longer wants this motor to run."""
        if self.target is None:
            return
        tel = self.drive.read_telemetry()
        new = LOADS[self.target]
        old = LOADS[self.current]["contactor"] if self.current else "all contactors"
        waited = t - self._since
        if self.state == "stop":
            self.drive.stop()
            self._go("zero", t, f"decelerating from {tel.freq_hz:.1f} Hz")
        elif self.state == "zero":
            if tel.freq_hz == 0.0 and tel.state != "operation_enabled" and tel.current_a < STILL_A:
                self._open_all()
                self._go("open", t, f"RFR = 0.0 Hz, {tel.current_a:.1f} A, drive {tel.state.replace('_', ' ')}; opening {old}")
            elif waited > self.stop_timeout_s:
                self._fail(t, f"drive did not reach 0 Hz in {self.stop_timeout_s:.0f} s (RFR {tel.freq_hz:.1f} Hz)" if tel.freq_hz else
                           f"current still flows {self.stop_timeout_s:.0f} s after the stop (LCR {tel.current_a:.1f} A)")
        elif self.state == "open":
            stuck = [k for k in COILS if self.contactors.feedback(k)]
            if stuck:
                self._fail(t, f"{stuck[0]} stuck closed: changeover stopped, all coils off")
                return
            if not self._set_up(t, of_the_drive=True):
                return
            self.drive.select_configuration(new["config"])
            self._go("select", t, f"{old} open; requesting configuration {new['config']}")
        elif self.state == "select":
            got = self.drive.active_configuration()
            if got == new["config"]:
                self.drive.commission()  # each configuration has its own answer to a silent controller (SLL)
                if not self._set_up(t, of_the_drive=False):
                    return
                self._go("interlock", t, f"CNFS = {got + 1}: configuration {got} ({new['label'].lower()}) active")
            elif waited > self.select_timeout_s:
                self._fail(t, f"configuration {new['config']} not confirmed (CNFS {'changing' if got is None else got + 1})")
        elif self.state == "interlock":
            if any(self.contactors.feedback(k) for k in COILS):
                self._fail(t, "interlock: a contactor still reads closed")
                return
            self.contactors.set(new["contactor"], True)
            self._go("close", t, f"all open; closing {new['contactor']}")
        elif self.state == "close":
            if self.contactors.feedback(new["contactor"]):
                if not wanted:
                    self._finish(t, "off", NOT_WANTED)
                    return
                try:
                    self.drive.start(self.start_ref_hz)
                except SILENT as e:
                    self._finish(t, "off", f"{new['contactor']} closed; the drive did not start ({e}). The start is tried again")
                    return
                self._go("start", t, f"{new['contactor']} closed; run command. {new['start']}")
            elif waited > self.close_timeout_s:
                self._fail(t, f"{new['contactor']} did not close within 0.15 s: all coils off")
        elif self.state == "start":
            if not wanted:
                self.drive.stop()
                self._finish(t, "off", NOT_WANTED)
            elif tel.freq_hz >= 0.9 * self.start_ref_hz or (tel.state == "operation_enabled" and waited > 30):
                self._finish(t, "running", f"{tel.freq_hz:.1f} Hz, {tel.power_kw:.2f} kW"
                             + (". Hopper opens" if self.target == "mill" else ""))
            elif waited > 30:
                self._finish(t, "off", "the drive did not start; the contactor is in and the start is tried again")

    def run(self, load: str, clock: list[float], dt: float = 0.1, limit_s: float = 120.0) -> list[dict]:
        """Run the whole sequence on a simulated clock (clock[0] is advanced in place). Returns the log."""
        self.request(load, clock[0])
        end = clock[0] + limit_s
        while self.target is not None and clock[0] < end:
            clock[0] += dt
            self.step(clock[0])
        return self.log


def changeovers(actions: list[str]) -> int:
    """How many output changeovers a day's slot plan needs. Battery and idle slots do not touch the drive
    output, so they neither count nor break a run of the same motor."""
    on_drive = [{"water": "pump", "req": "pump"}.get(a, a) for a in actions if a in ("water", "req", "mill", "chaff")]
    return sum(1 for a, b in zip(on_drive, on_drive[1:], strict=False) if a != b)
