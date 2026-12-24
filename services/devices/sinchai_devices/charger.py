"""Battery-pack charger on the DC side of the PV array, upstream of the drive.

The charger has its own maximum-power tracking, and so does the drive. Two trackers on one string fight each
other, so the Edge enables the charger only when the drive is not tracking: at full speed, when the pump cannot
use more, or stopped. The sun changes faster than a charger should be switched, so SpareSun waits before each change.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


class Charger(Protocol):
    def enable(self, on: bool) -> None: ...
    def power_kw(self) -> float: ...
    def energy_kwh(self) -> float: ...


SPARE_S = 300.0  # so long the sun has to be more than the drive can use before the charger goes on
LEAST_S = 600.0  # and then it stays as it is for at least this long, on or off,
LOW_S = 60.0  # unless the drive really gets too little: below LOW_HZ for this long
LOW_HZ = 45.0
GONE_S = 60.0  # after that it goes off when there was no spare sun for this long


@dataclass
class SpareSun:
    """Decides whether the charger is on. The same rule runs in the firmware (include/charger.h)."""

    on: bool = False
    _since_s: float = math.inf  # in this state; the first time it may go on as soon as there is sun to spare
    _spare_s: float = 0.0
    _gone_s: float = 0.0
    _low_s: float = 0.0

    def step(self, dt_s: float, spare: bool, low: bool, allowed: bool) -> bool:
        """`spare`: the drive uses all it can, or stands still with nothing to run. `low`: it runs below LOW_HZ.
        `allowed`: the plan still has energy for the batteries."""
        self._since_s += dt_s
        self._spare_s = self._spare_s + dt_s if spare else 0.0
        self._gone_s = 0.0 if spare else self._gone_s + dt_s
        self._low_s = self._low_s + dt_s if low else 0.0
        if self.on:
            on = allowed and self._low_s < LOW_S and (self._since_s < LEAST_S or self._gone_s < GONE_S)
        else:
            on = allowed and self._spare_s >= SPARE_S and self._since_s >= LEAST_S
        if on != self.on:
            self.on, self._since_s = on, 0.0
        return self.on


@dataclass
class SimCharger:
    """Takes up to `max_kw` of what the array gives and the drive leaves."""

    spare_kw: Callable[[], float]
    clock: Callable[[], float]  # seconds
    max_kw: float = 2.0
    on: bool = False
    _kwh: float = 0.0
    _last: float | None = field(default=None)

    def _tick(self) -> None:
        now = self.clock()
        if self._last is not None and self.on:
            self._kwh += self._now_kw() * max(now - self._last, 0.0) / 3600
        self._last = now

    def _now_kw(self) -> float:
        return min(max(self.spare_kw(), 0.0), self.max_kw) if self.on else 0.0

    def enable(self, on: bool) -> None:
        self._tick()
        self.on = on

    def power_kw(self) -> float:
        return self._now_kw()

    def energy_kwh(self) -> float:
        self._tick()
        return self._kwh
