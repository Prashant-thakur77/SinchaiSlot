"""Edge kit: SinchaiSlot on a solar pump whose controller is not an Altivar.

Most installed PM-KUSUM pumps run on other vendors' controllers that expose no fieldbus. The Edge kit
treats such a controller as a closed box and gives the Edge controller the same DriveAdapter interface:

  * run / stop    a relay on the controller's remote-stop or tank-float input (a dry contact most
                  controllers already have, set so that an open wire means stop)
  * red button    one contact in the wire of that relay, so the controller stops without us; a second contact on an input of
                  ours, so that the pump stays off after the button is let go. An ordinary stop, not a safety function
  * power         an energy meter (Modbus RTU, DIN rail) or a CT clamp on the controller's input
  * water         a pulse flow meter. Without one, flow is read off the pump curve from power, which a dry pump takes too
  * speed         not settable: the controller keeps its own MPPT

Frequency is not measured. It is inferred from power through the pump's affinity curve so the
drive-as-meter and the Pump Doctor's sun check keep working; anything that needs the true speed
(dry-run from underload, friction or water-table diagnosis) needs the flow meter.
What the kit can and cannot do is listed in CAPABILITIES and shown in the app.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

from . import altivar_map as M
from .adapter import DriveTelemetry
from .physics import PumpModel, default_pump


class PowerMeter(Protocol):
    def read_kw(self) -> float: ...
    def read_kwh(self) -> float: ...


class RunRelay(Protocol):
    def set(self, on: bool) -> None: ...
    @property
    def on(self) -> bool: ...


class FlowMeter(Protocol):
    def read_m3(self) -> float: ...


class StopButton(Protocol):
    @property
    def pressed(self) -> bool: ...  # also True when its wire is broken


@dataclass
class EdgeKitAdapter:
    """DriveAdapter over a third-party controller: relay to run it, meter to see it, optional flow meter."""

    meter: PowerMeter
    relay: RunRelay
    flow: FlowMeter | None = None
    pump: PumpModel = field(default_factory=default_pump)
    min_kw: float = 0.05  # what the controller takes while its pump stands is less than this: a setting of the site
    label: str = "Our controller beside another maker's"
    stop_button: StopButton | None = None
    knows_speed = False  # so its power cannot stand in for a silent water meter: a dry pump takes power too
    _last_m3: float | None = None
    _last_t: datetime | None = None

    def read_telemetry(self) -> DriveTelemetry:
        kw = max(self.meter.read_kw(), 0.0)
        running = self.relay.on and kw > self.min_kw
        n = float(self.pump.speed_for_power(min(kw, self.pump.rated_kw))) if running else 0.0
        f = round(n * self.pump.f_nom_hz, 1)
        return DriveTelemetry(
            ts=datetime.now(UTC).isoformat(timespec="seconds"),
            state="operation_enabled" if self.relay.on else "switched_on", eta=0, hmis=M.HMIS["STO"] if self.stop_pressed() else 0,
            freq_hz=f, speed_rpm=0.0, current_a=0.0, power_pct=round(kw / self.pump.rated_kw * 100, 1),
            power_kw=round(kw, 3), motor_v=0.0, thermal_pct=0.0, energy_kwh=self.meter.read_kwh(), run_hours=0.0,
            fault=None, fault_lft=0, fault_name=None,
            source=f"{self.label} (frequency inferred from power)",
        )

    def stop_pressed(self) -> bool:
        """Read from our own input, so it is known also while the energy meter does not answer."""
        return self.stop_button is not None and self.stop_button.pressed

    def flow_m3h(self, now: datetime) -> float | None:
        """Measured flow from the pulse meter since the last call, or None without one."""
        if self.flow is None:
            return None
        m3 = self.flow.read_m3()
        q = None
        if self._last_m3 is not None and self._last_t is not None:
            h = (now - self._last_t).total_seconds() / 3600
            q = (m3 - self._last_m3) / h if h > 0 else None
        self._last_m3, self._last_t = m3, now
        return q

    def dry_run(self, now: datetime) -> bool | None:
        """No water while the controller draws power. Unknown (None) without a flow meter."""
        q = self.flow_m3h(now)
        if q is None:
            return None
        return self.read_telemetry().power_kw > self.pump.p_cutoff_kw and q < 0.5

    def read_setting(self, mnemonic: str) -> None:
        return None  # those are Altivar settings

    def commission(self) -> None:
        pass  # nothing to set

    def start(self, freq_ref_hz: float = 50.0) -> None:
        self.relay.set(True)  # the controller picks its own speed

    def stop(self) -> None:
        self.relay.set(False)

    def set_reference(self, freq_hz: float) -> None:
        pass  # not available: the third-party controller runs its own MPPT

    def reset_fault(self) -> None:
        pass

    def close(self) -> None:
        pass

    def select_configuration(self, n: int) -> None:
        if n != 0:
            raise NotImplementedError("one motor only: the mill and chaff cutter need a drive with motor configurations")

    def active_configuration(self) -> int | None:
        return 0


# ---------------------------------------------------------------------------
# A simulated third-party controller, for tests and the demo
# ---------------------------------------------------------------------------

@dataclass
class SimThirdPartyController:
    """A closed-box solar pump controller: runs when enabled and the sun is above the pump's cut-off, or already at `starts_at_kw`
    for one that turns the pump before any water can come. `pressed` is the red button in the wire of the relay."""

    pv_kw: Callable[[float], float]
    clock: Callable[[], float]
    pump: PumpModel = field(default_factory=default_pump)
    enabled: bool = False
    dry: bool = False
    pressed: bool = False
    stuck: bool = False  # the contact of the relay is welded
    silent: bool = False  # the energy meter does not answer
    starts_at_kw: float | None = None
    idle_kw: float = 0.0  # what its display and its fan take while the pump stands
    kwh: float = 0.0
    m3: float = 0.0
    powered_s: float = 0.0
    _last: float | None = None

    @property
    def running(self) -> bool:
        return (self.enabled or self.stuck) and not self.pressed

    def _tick(self) -> tuple[float, float]:
        t = self.clock()
        pv = max(self.pv_kw(t), 0.0)
        least = self.pump.p_cutoff_kw if self.starts_at_kw is None else self.starts_at_kw
        kw = min(pv, self.pump.rated_kw) if self.running and pv > least else 0.0
        q = float(self.pump.flow_for_power(kw)) if kw > 0 else 0.0
        if self.dry and kw > 0:
            kw, q = kw * 0.35, 0.0
        if self._last is not None:
            h = max(t - self._last, 0.0) / 3600
            self.kwh += kw * h
            self.m3 += q * h
            self.powered_s += h * 3600 if kw > 0 else 0.0
        self._last = t
        return kw, q

    # PowerMeter
    def read_kw(self) -> float:
        if self.silent:
            raise TimeoutError("the energy meter does not answer")
        return self._tick()[0] or self.idle_kw

    def read_kwh(self) -> float:
        self._tick()
        return round(self.kwh, 4)

    # RunRelay
    def set(self, on: bool) -> None:
        self._tick()
        self.enabled = on

    @property
    def on(self) -> bool:
        return self.enabled

    # FlowMeter
    def read_m3(self) -> float:
        self._tick()
        return self.m3


CAPABILITIES = [
    # (what, Altivar Solar native, Edge kit on another controller)
    ("Start and stop on the plan, unlock codes, groundwater limit", "Yes, over Modbus (CMD)",
     "Yes, relay on the controller's remote-stop or float input"),
    ("Slow the pump when a cloud comes", "Yes: the drive follows the panels by itself (its own MPPT); the platform only starts and stops it",
     "Yes, when the controller follows the panels by itself, as solar pump controllers do; the platform only starts and stops it"),
    ("Water metering for receipts", "Water meter with a pulse output; the drive's estimate stands in when it is silent",
     "The same water meter; when it is silent the pump stops, because power alone does not prove that water comes"),
    ("Dry-run cut-off", "Drive underload trip (ULF) plus our controller",
     "Three minutes of power without water, by the water meter; in weak sun after three tries of at most five minutes each"),
    ("Fault codes explained to the operator", "Yes: LFT and the last 8 faults", "No codes: only 'told to run, taking no power'"),
    ("Fault finder", "Panels, friction and water table", "Panels only (friction and water table need the true speed)"),
    ("Flour mill and chaff cutter on the same drive", "Yes: one stored motor setup each, interlocked contactors",
     "No: needs a drive that stores several motor setups"),
    ("Battery packs from spare sun", "DC-side charger on the PV bus", "DC-side charger on the PV bus"),
    ("Hardware beside the pump", "Our controller (ESP32 + RS-485)", "Our controller, an energy meter, a relay and the water meter"),
]
