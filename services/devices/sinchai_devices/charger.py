"""Battery-pack charger on the DC side of the PV array, upstream of the drive.

The charger has its own maximum-power tracking, and so does the drive. Two trackers on one string fight each
other, so the Edge enables the charger only when the drive is not tracking: at full speed, when the pump cannot
use more, or stopped.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


class Charger(Protocol):
    def enable(self, on: bool) -> None: ...
    def power_kw(self) -> float: ...
    def energy_kwh(self) -> float: ...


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
