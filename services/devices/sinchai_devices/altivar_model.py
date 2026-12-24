"""Behavioural model of an Altivar Solar ATV320 driving a 5 HP pump, exposed through the verified
register map. Used by the Modbus simulator and by in-process tests.

What is modelled
  * CiA402 state machine driven by CMD (8501); ETA (3201) and HMIS (3240) reflect it
  * frequency reference LFR (8502, 0.1 Hz); output frequency RFR (3202) ramps at ACC/DEC (9001/9002)
  * solar-limited MPPT: the drive runs at the speed the available PV power can sustain, never above
    the reference; below the pump cut-off it idles at 0 Hz (low-light behaviour, PKR47019 p.122)
  * motor power OPR (3211, % of nominal), current LCR (3204), motor voltage UOP (3208), thermal THD,
    energy APH (3230) with unit bits in UNT (3234), run time RTH (3231)
  * dry run: an injected dry-well event drops the hydraulic load; after ULT seconds below LUL the
    drive trips ULF (process underload, PKR47019 p.119-120)
  * fault injection of any documented fault; LFT (7121) and DP1..DP8 history
  * the STO input (Safe Torque Off): while it is open the motor has no torque and no command starts it. The drive goes
    to "switch on disabled", as it does for the freewheel stop (NVE41308 p.47), and HMIS reads 30
  * multimotor mode (CHM, NVE41295 p.290-294): configuration 0 = pump, 1 = flour mill, 2 = chaff cutter,
    selected by Modbus control-word bits 12/13 (CNF1 = C112, CNF2 = C113). The switch happens only at
    standstill; a request made while running waits for the next stop. CNFS (8020) reads 0 while it changes.

Values that the manuals do not expose over Modbus (PV voltage, PV power, MPPT state, estimated flow)
are NOT given register addresses; the model keeps them as Python attributes for the UI only.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import altivar_map as M
from .physics import PumpModel, default_pump

V_NOM = 380.0
PF = 0.82
NSP_RPM = 2880  # nominal motor speed of a 2-pole 50 Hz motor


def _u16(v: float) -> int:
    return int(round(v)) & 0xFFFF


STEP_S = 5.0  # longest physics step
MAX_GAP_S = 600.0  # a simulator left alone for longer than this was paused, not running


@dataclass
class AltivarModel:
    pump: PumpModel = field(default_factory=default_pump)
    pv_kw: Callable[[float], float] = lambda t: 4.0
    clock: Callable[[], float] = time.monotonic
    comm_clock: Callable[[], float] = time.monotonic  # the drive's Modbus timer: real seconds, however fast the demo day runs
    regs: dict[int, int] = field(default_factory=dict)
    state: str = "switch_on_disabled"
    freq_hz: float = 0.0
    ref_hz: float = 50.0
    energy_wh: float = 0.0
    run_s: float = 0.0
    power_kw: float = 0.0
    flow_m3h: float = 0.0
    water_m3: float = 0.0  # all the water that ever came, for the simulated water meter
    thermal_pct: float = 30.0
    dry_run: bool = False
    _underload_s: float = 0.0
    _last: float | None = None
    fault: str | None = None
    other_lft: int = 0  # what LFT shows for a fault whose number is not in our list
    sto: bool = False  # the emergency stop is pressed
    history: list[str] = field(default_factory=list)
    low_light: bool = False
    config: int = 0
    config_req: int = 0
    _sll: dict[int, int] = field(default_factory=dict)
    config_kw: tuple[float, ...] = (0.0, 3.7, 1.5)  # rated kW of motor 1 (mill) and motor 2 (chaff); motor 0 is the pump
    _cnf_changing: bool = False
    _comm_last: float | None = None  # when the last Modbus request came; None = no serial link to watch

    def __post_init__(self) -> None:
        A = M.addr
        defaults = {
            A("ADD"): 1, A("TBR"): 0, A("TTO"): 100, A("SLL"): M.SLL_FREEWHEEL_FAULT,
            A("ACC"): 100, A("DEC"): 100,  # 10.0 s, Altivar Solar factory setting (PKR47019 p.96)
            A("HSP"): 500, A("LSP"): 0, A("TFR"): 600,
            A("UNS"): int(V_NOM), A("FRS"): 500, A("NSP"): NSP_RPM,
            A("NCR"): _u16(self._current(self.pump.rated_kw) * 10),
            A("ULT"): 20, A("LUL"): 60, A("LUN"): 50, A("UDL"): 1, A("FTU"): 10,
            A("LFR"): 500, A("CMD"): 0,
            # Commissioning settings for one drive and three motors (not factory values):
            A("CHM"): 1, A("CNF1"): 188, A("CNF2"): 189,  # multimotor mode; C112 / C113 select the configuration
            A("DBS"): 15, A("DAS"): 10,  # factory delays for the output contactor checks (0.15 s, 0.10 s)
        }
        self.regs.update(defaults)
        self._publish()

    # ---------------- helpers ----------------
    def _current(self, p_kw: float) -> float:
        return p_kw * 1000 / (math.sqrt(3) * V_NOM * PF) if p_kw > 0 else 0.0

    def _accel_hz_per_s(self) -> float:
        return 50.0 / max(self.regs.get(M.addr("ACC"), 100) / 10.0, 0.1)

    def _decel_hz_per_s(self) -> float:
        return 50.0 / max(self.regs.get(M.addr("DEC"), 100) / 10.0, 0.1)

    # ---------------- external events ----------------
    def inject_fault(self, mnemonic: str) -> None:
        if mnemonic not in M.faults():
            raise KeyError(f"unknown fault {mnemonic}")
        self.fault = mnemonic
        self.state = "fault"
        self.history.insert(0, mnemonic)
        self.history = self.history[:8]
        self.freq_hz = 0.0
        self._publish()

    def inject_unlisted(self, lft: int) -> None:
        """A fault with a number that the manuals we have do not list."""
        self.other_lft = lft
        self.inject_fault("TSF")

    def set_dry_run(self, on: bool) -> None:
        self.dry_run = on

    def set_sto(self, pressed: bool) -> None:
        self.sto = pressed
        if pressed and self.state != "fault":
            self.state = "switch_on_disabled"
            self.freq_hz = self.power_kw = self.flow_m3h = 0.0
        self._publish()

    # ---------------- communication watchdog (NVE41308 p.33, p.66) ----------------
    def comm_seen(self) -> None:
        """A Modbus request arrived. Called by the Modbus server, not by the in-process adapter."""
        self._comm_last = self.comm_clock()

    def _check_comm(self) -> None:
        if self._comm_last is None or self.comm_clock() - self._comm_last < self.regs.get(M.addr("TTO"), 100) / 10:
            return
        self._comm_last = None
        if self.state != "operation_enabled":
            return
        if self.regs.get(M.addr("SLL")) == M.SLL_PER_STT:  # stop on the ramp, no fault: ready to restart
            self.state = "switched_on"
        else:
            self.inject_fault("SLF1")

    # ---------------- Modbus writes ----------------
    def write(self, address: int, value: int) -> None:
        self.regs[address] = value & 0xFFFF
        if address == M.addr("CMD"):
            v = value & 0xFFFF
            if self.regs.get(M.addr("CHM"), 0):
                self.config_req = 2 if v & (1 << 13) else (1 if v & (1 << 12) else 0)
            self._on_cmd(v)
        elif address == M.addr("LFR"):
            v = value - 0x10000 if value & 0x8000 else value
            self.ref_hz = max(0.0, min(v / 10.0, self.regs.get(M.addr("HSP"), 500) / 10.0))
        elif address == M.addr("LFRD"):
            v = value - 0x10000 if value & 0x8000 else value
            self.ref_hz = max(0.0, min(v / NSP_RPM * 50.0, 50.0))
        self._publish()

    def _on_cmd(self, cmd: int) -> None:
        if self.state == "fault":
            if cmd & M.CMD_FAULT_RESET:
                # Faults clear only once the cause is gone; dry run must have recovered.
                if self.fault == "ULF" and self.dry_run:
                    return
                self.fault, self.other_lft = None, 0
                self.state = "switch_on_disabled"
            return
        if self.sto:
            return
        # CiA402 command decoding on bits 0-3 (NVE41308 p.46, p.51-52).
        b0, b1, b2, b3 = (cmd >> 0) & 1, (cmd >> 1) & 1, (cmd >> 2) & 1, (cmd >> 3) & 1
        if not b1:  # Disable voltage
            self.state = "switch_on_disabled"
        elif not b2:  # Quick stop
            self.state = "quick_stop_active" if self.state == "operation_enabled" else "switch_on_disabled"
        elif not b0:  # Shutdown (x110)
            self.state = "ready_to_switch_on"
        elif not b3:  # Switch on / disable operation (0111)
            if self.state in ("ready_to_switch_on", "switched_on", "operation_enabled"):
                self.state = "switched_on"
        else:  # Enable operation (1111); allowed from state 3 directly (NVE41308 p.52)
            if self.state in ("ready_to_switch_on", "switched_on", "operation_enabled"):
                self.state = "operation_enabled"

    # ---------------- physics ----------------
    def tick(self, now: float | None = None) -> None:
        """Advance the drive to `now`. Long gaps are walked in short steps, so ramps, trip timers and the energy
        counter come out the same however often the drive is read."""
        now = self.clock() if now is None else now
        self._check_comm()
        gap = 0.0 if self._last is None else min(max(now - self._last, 0.0), MAX_GAP_S)
        n = max(math.ceil(gap / STEP_S), 1)
        for i in range(n):
            self._advance(now - gap + gap * (i + 1) / n, gap / n)
        self._last = now

    def _advance(self, now: float, dt: float) -> None:
        pv = max(float(self.pv_kw(now)), 0.0)
        target = 0.0
        self.low_light = False
        # Configuration switching: only at standstill, one tick "in progress" (CNFS = 0), then active.
        if self.config_req != self.config and self.state != "operation_enabled" and self.freq_hz == 0.0:
            if self._cnf_changing:
                # Each configuration has its own fault settings, SLL among them, and starts from the factory's (NVE41295 p.290).
                self._sll[self.config] = self.regs[M.addr("SLL")]
                self.config, self._cnf_changing = self.config_req, False
                self.regs[M.addr("SLL")] = self._sll.get(self.config, M.SLL_FREEWHEEL_FAULT)
            else:
                self._cnf_changing = True
        if self.state == "operation_enabled" and self.config == 0:
            n_avail = float(self.pump.speed_for_power(min(pv, self.pump.rated_kw)))
            f_avail = n_avail * self.pump.f_nom_hz
            if n_avail <= self.pump.n_cutoff + 0.01:
                self.low_light = True
                f_avail = 0.0
            target = min(self.ref_hz, f_avail)
        elif self.state == "operation_enabled":
            target = min(self.ref_hz, 50.0 * min(pv / self.config_kw[self.config], 1.0))
        if self.freq_hz < target:
            self.freq_hz = min(target, self.freq_hz + self._accel_hz_per_s() * dt)
        else:
            self.freq_hz = max(target, self.freq_hz - self._decel_hz_per_s() * dt)
        n = self.freq_hz / self.pump.f_nom_hz
        if self.config == 0:
            p = float(self.pump.power_at_speed(n)) if n > 0 else 0.0
            q = float(self.pump.flow_at_speed(n)) if n > 0 else 0.0
        else:  # mill or chaff cutter: constant-torque load, power grows with speed; no water
            p, q = self.config_kw[self.config] * n, 0.0
        if self.dry_run and n > 0:
            p *= 0.35  # no water: the impeller churns air, load collapses
            q = 0.0
        self.power_kw = min(p, pv) if self.state == "operation_enabled" else 0.0
        self.flow_m3h = q if self.state == "operation_enabled" else 0.0
        self.water_m3 += self.flow_m3h * dt / 3600
        self.energy_wh += self.power_kw * 1000 * dt / 3600
        if self.freq_hz > 0:
            self.run_s += dt
        load = self.power_kw / self.pump.rated_kw
        self.thermal_pct += (30 + 70 * load - self.thermal_pct) * min(dt / 600, 1)
        # Process underload (dry run): ULF after ULT seconds below LUL % of expected load.
        if self.state == "operation_enabled" and self.config == 0 and n > self.pump.n_cutoff + 0.02:
            expected = float(self.pump.power_at_speed(n))
            lul = self.regs.get(M.addr("LUL"), 60) / 100
            if self.regs.get(M.addr("UDL"), 1) and self.power_kw < lul * expected:
                self._underload_s += dt
            else:
                self._underload_s = 0.0
            if self._underload_s >= self.regs.get(M.addr("ULT"), 20):
                self._underload_s = 0.0
                self.inject_fault("ULF")
                return
        self._publish()

    # ---------------- register image ----------------
    def _eta(self) -> int:
        base = {
            "switch_on_disabled": 0x0050,
            "ready_to_switch_on": 0x0031,
            "switched_on": 0x0033,
            "operation_enabled": 0x0037,
            "quick_stop_active": 0x0017,
            "fault": 0x0018,
        }[self.state]
        eta = base | M.ETA_REMOTE_BIT
        if self.state == "operation_enabled" and abs(self.freq_hz - min(self.ref_hz, 50)) < 0.05:
            eta |= M.ETA_TARGET_REACHED_BIT
        return eta

    def _hmis(self) -> int:
        if self.state == "fault":
            return M.HMIS["FLT"]
        if self.sto:
            return M.HMIS["STO"]
        if self.state != "operation_enabled":
            return M.HMIS["RDY"] if self.state in ("ready_to_switch_on", "switched_on") else M.HMIS["NST"]
        target = min(self.ref_hz, 50)
        if self.freq_hz < target - 0.05 and not self.low_light:
            return M.HMIS["ACC"]
        return M.HMIS["RUN"]

    def _publish(self) -> None:
        A = M.addr
        f = self.fault
        lft = (M.faults()[f].lft_value or self.other_lft) if f else 0
        img = {
            A("ETA"): self._eta(),
            A("HMIS"): self._hmis(),
            A("RFR"): _u16(self.freq_hz * 10),
            A("RFRD"): _u16(self.freq_hz / 50 * NSP_RPM),
            A("LCR"): _u16(self._current(self.power_kw) * 10),
            A("OPR"): _u16(self.power_kw / (self.config_kw[self.config] or self.pump.rated_kw) * 100),
            A("UOP"): _u16(V_NOM * min(self.freq_hz / 50, 1.0)),
            A("ULN"): _u16(4200),  # mains-equivalent of the DC bus; simulated constant
            A("THD"): _u16(self.thermal_pct),
            A("THR"): _u16(self.thermal_pct),
            A("APH"): _u16(self.energy_wh / 1000),  # kWh with UNT bits 0-1 = 1
            A("UNT"): 0b01 | (0b10 << 4) | (0b10 << 2),  # APH kWh, PTH h, RTH h
            A("RTH"): _u16(self.run_s / 3600),
            A("LFT"): lft,
            A("CNFS"): 0 if self._cnf_changing else self.config + 1,
        }
        for i, mn in enumerate(self.history[:8]):
            v = M.faults()[mn].lft_value
            img[A(f"DP{i + 1}")] = v if v is not None else 0
        self.regs.update(img)

    def read(self, address: int, count: int = 1) -> list[int]:
        return [self.regs.get(address + i, 0) for i in range(count)]

    # ---------------- UI-only quantities (no Modbus register exists) ----------------
    def ui_extras(self, now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        return {"pv_kw_available": round(float(self.pv_kw(now)), 3), "flow_m3h_true": round(self.flow_m3h, 2),
                "low_light": self.low_light, "dry_run_injected": self.dry_run,
                "note": "PV power, PV voltage and MPPT state have no documented Modbus register (UNVERIFIED)."}
