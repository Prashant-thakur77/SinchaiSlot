"""Behavioural model of an Altivar Solar ATV320 driving a 5 HP pump, exposed through the verified
register map. Used by the Modbus simulator and by in-process tests.

What is modelled
  * CiA402 state machine driven by CMD (8501); ETA (3201) and HMIS (3240) reflect it
  * frequency reference LFR (8502, 0.1 Hz); output frequency RFR (3202) ramps at ACC/DEC (9001/9002) in the unit of INR (9020)
  * low speed LSP (3105): a smaller reference is raised to it (NVE41295 p.153). When the sun gives less than it, the manual does not
    say whether the drive goes below; here it does, which is the worse case for the motor
  * solar-limited MPPT: the drive runs at the speed the available PV power can sustain, never above
    the reference; below the pump cut-off it idles at 0 Hz (low-light behaviour, PKR47019 p.122)
  * motor power OPR (3211, % of nominal), current LCR (3204, with the efficiency and power factor of the pump motor's plate, so
    that nominal power takes the current on that plate), motor voltage UOP (3208), thermal THD,
    energy APH (3230) with unit bits in UNT (3234), run time RTH (3231)
  * dry run: an injected dry-well event drops the hydraulic load; after ULT seconds under the torque curve of LUL and LUN the
    drive trips ULF (process underload, PKR47019 p.118-120). The manual counts only a steady speed near the reference; whether
    the drive takes a speed that MPPT holds below it for steady is not said, and is assumed here
  * settings: a drive that is set up as docs/schneider/commissioning.yaml says, or with factory=True one as it leaves the
    factory. That one does not carry out commands over Modbus until its command channel is changed (PKR47019 p.96)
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
from . import commissioning
from .physics import PumpModel, default_pump

V_NOM = 400.0  # the plate of the pump motor in design.py, 3.7 kW and 8.9 A; a test compares
PF = 0.78
MOTOR_EFF = 0.77
NSP_RPM = 2880  # nominal motor speed of a 2-pole 50 Hz motor


def _u16(v: float) -> int:
    return int(round(v)) & 0xFFFF


INJECT_LEVEL, INJECT_S = 0.7, 0.5  # automatic DC injection at the end of the ramp: SDC1 and TDC1 from the factory (NVE41295 p.221)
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
    factory: bool = False  # True = nobody has set it up yet
    di4: bool = False  # the logic input that chooses the command channel on a drive from the factory
    _inject_s: float = 0.0  # so long the direct current after the stop still flows
    _own: list[dict[int, int]] = field(default_factory=list)  # settings that the drive keeps for each motor (NVE41295 p.290)
    config_kw: tuple[float, ...] = (0.0, 3.7, 1.5)  # rated kW of motor 1 (mill) and motor 2 (chaff); motor 0 is the pump
    _cnf_changing: bool = False
    _comm_last: float | None = None  # when the last Modbus request came; None = no serial link to watch

    def __post_init__(self) -> None:
        A = M.addr
        defaults = {
            A("ADD"): 1, A("TBR"): 0, A("TTO"): 100, A("SLL"): M.SLL_FREEWHEEL_FAULT,
            A("HSP"): 500, A("LSP"): 0, A("TFR"): 600,  # the ramps come with the settings of each motor
            A("UNS"): int(V_NOM), A("FRS"): 500, A("NSP"): NSP_RPM,
            A("NCR"): _u16(self._current(self.pump.rated_kw, 1.0) * 10),
            A("LUL"): 0, A("LUN"): 50, A("RMUD"): 0 if self.factory else 380, A("UDL"): 1, A("FTU"): 0,
            A("FR2"): 164, A("CD1"): 1, A("CD2"): 10, A("CCS"): 132,
            A("LFR"): 0 if self.factory else 500, A("CMD"): 0,
        }
        self.regs.update(defaults)
        self._own = [{A("SLL"): M.SLL_FREEWHEEL_FAULT, **{A(k): v for k, v in commissioning.raw_values(m, self.factory).items()}}
                     for m in commissioning.MOTORS]
        self.regs.update(self._own[0])
        if self.factory:
            self.ref_hz = 0.0
        self._publish()

    # ---------------- helpers ----------------
    def _current(self, p_kw: float, n: float) -> float:
        """`p_kw` is counted like OPR, as a share of the nominal power, which is the power at the shaft. The drive lowers the voltage
        with the speed, so a machine that needs the same torque at every speed takes the same current."""
        return p_kw * 1000 / (math.sqrt(3) * V_NOM * min(n, 1.0) * PF * MOTOR_EFF) if p_kw > 0 and n > 0 else 0.0

    def _ramp_hz_per_s(self, mnemonic: str) -> float:
        unit = {0: 0.01, 1: 0.1, 2: 1.0}[self.regs.get(M.addr("INR"), 1)]
        return 50.0 / max(self.regs[M.addr(mnemonic)] * unit, 0.1)

    # ---------------- settings ----------------
    def set_by_hand(self, mnemonic: str, value: int, config: int | None = None) -> None:
        """Somebody at the drive's own keypad changes a setting, of one motor or of all."""
        a = M.addr(mnemonic)
        for n in range(3) if config is None else (config,):
            self._own[n][a] = value
            if n == self.config:
                self.regs[a] = value

    def _modbus_commands(self) -> tuple[bool, bool]:
        """Whether run commands and the speed are taken from Modbus (NVE41295 p.183-190)."""
        r = lambda m: self.regs.get(M.addr(m), 0)  # noqa: E731
        second = {97: True, 99: True, 132: self.di4}  # FR2, CD2, or input DI4 decides
        speed = r("FR2" if second.get(r("RFC"), False) else "FR1") == 164
        return speed if r("CHCF") == 1 else r("CD2" if second.get(r("CCS"), False) else "CD1") == 10, speed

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

    def set_no_sun(self, on: bool) -> None:
        """Too little sun for the drive's own supply: USF, which clears by itself when the voltage is back (PKR47019 p.122, p.160)."""
        if on:
            self.inject_fault("USF")
        elif self.fault == "USF":
            self.fault, self.state = None, "switch_on_disabled"
            self._publish()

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
        commands, speed = self._modbus_commands()
        if address == M.addr("CMD"):
            v = value & 0xFFFF
            if self.regs.get(M.addr("CHM"), 0):  # these two bits count whoever commands the drive (NVE41295 p.186)
                self.config_req = 2 if v & (1 << 13) else (1 if v & (1 << 12) else 0)
            if commands:
                self._on_cmd(v)
        elif address in (M.addr("LFR"), M.addr("LFRD")) and not speed:
            pass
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
                # Each motor has its own settings, also the ones written over Modbus (NVE41295 p.290).
                self._own[self.config].update({a: self.regs[a] for a in self._own[self.config]})
                self.config, self._cnf_changing = self.config_req, False
                self.regs.update(self._own[self.config])
            else:
                self._cnf_changing = True
        if self.state == "operation_enabled" and self.config == 0:
            n_avail = float(self.pump.speed_for_power(min(pv, self.pump.rated_kw)))
            f_avail = n_avail * self.pump.f_nom_hz
            if n_avail <= self.pump.n_cutoff + 0.01:
                self.low_light = True
                f_avail = 0.0
            target = min(max(self.ref_hz, self.regs.get(M.addr("LSP"), 0) / 10), f_avail)
        elif self.state == "operation_enabled":
            target = min(self.ref_hz, 50.0 * min(pv / self.config_kw[self.config], 1.0))
        was = self.freq_hz
        if self.freq_hz < target:
            self.freq_hz = min(target, self.freq_hz + self._ramp_hz_per_s("ACC") * dt)
        else:
            self.freq_hz = max(target, self.freq_hz - self._ramp_hz_per_s("DEC") * dt)
        # At the end of the ramp the drive holds the motor with a direct current, unless ADC is No (NVE41295 p.220).
        if was > 0 == self.freq_hz and self.regs.get(M.addr("ADC"), 0) == 1 and self.state != "fault" and not self.sto:
            self._inject_s = INJECT_S
        else:
            self._inject_s = max(self._inject_s - dt, 0.0) if self.freq_hz == 0 and not self.sto else 0.0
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
        # Process underload (dry run): ULF after ULT seconds below the torque curve, from RMUD on (PKR47019 p.118). ULT 0 = off.
        ult, lul, lun, rmud = (self.regs.get(M.addr(m), 0) for m in ("ULT", "LUL", "LUN", "RMUD"))
        if ult and self.state == "operation_enabled" and self.config == 0 and self.freq_hz >= max(rmud / 10, 1.0):
            torque_pct = 100 * self.power_kw / self.pump.rated_kw / n
            if self.regs.get(M.addr("UDL"), 1) and torque_pct < lul + (lun - lul) * n * n:
                self._underload_s += dt
            else:
                self._underload_s = 0.0
            if self._underload_s >= ult:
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
        eta = base | (M.ETA_REMOTE_BIT if any(self._modbus_commands()) else 0)
        if self.state == "operation_enabled" and abs(self.freq_hz - min(self.ref_hz, 50)) < 0.05:
            eta |= M.ETA_TARGET_REACHED_BIT
        return eta

    def _hmis(self) -> int:
        if self.state == "fault":
            return M.HMIS["FLT"]
        if self.sto:
            return M.HMIS["STO"]
        if self._inject_s > 0:
            return M.HMIS["DCB"]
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
            A("LCR"): _u16((INJECT_LEVEL * self._current(self.pump.rated_kw, 1.0) if self._inject_s > 0 else
                            self._current(self.power_kw, self.freq_hz / 50)) * 10),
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
