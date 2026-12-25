"""The water meter in the pump's outlet pipe. It closes a contact once for every so many litres.

An 80 mm meter gives a pulse for every 100 litres unless it was ordered otherwise: mechanical ones of this size come with 100 L,
1 m3 or 10 m3 for a pulse, and an electromagnetic one can be set to any volume. At 30 m3/h that is one pulse in 12 seconds.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

LITRES_PER_PULSE = 100.0


class FlowMeter(Protocol):
    litres_per_pulse: float

    def pulses(self) -> int:
        """All pulses so far. OSError when it cannot be read."""
        ...


@dataclass
class SimFlowMeter:
    """Counts the water of the simulated pump, up to `error` too fast or too slow, as a real meter may."""

    true_m3: Callable[[], float]
    error: float = 0.03
    litres_per_pulse: float = LITRES_PER_PULSE
    _stuck_at: int | None = field(default=None)

    def pulses(self) -> int:
        if self._stuck_at is not None:
            return self._stuck_at
        v, w = self.true_m3(), 2 * math.pi / 50  # the error swings once in every 50 m3
        return int((v + self.error * math.sin(w * v) / w) * 1000 / self.litres_per_pulse)

    def break_wire(self) -> None:
        self._stuck_at = self.pulses()

    def mend(self) -> None:
        self._stuck_at = None


@dataclass
class RegisterFlowMeter:
    """A pulse counter in a 16-bit Modbus register that starts again at 0 when it is full, as in the drive simulator."""

    read: Callable[[], int]
    litres_per_pulse: float = LITRES_PER_PULSE
    _last: int | None = None
    _total: int = 0

    def pulses(self) -> int:
        n = self.read()
        self._total += 0 if self._last is None else (n - self._last) & 0xFFFF
        self._last = n
        return self._total


def drive_beside(metered_m3: float) -> float:
    """What the drive makes of water that SimFlowMeter counted, for a pump that is not simulated step by step."""
    w = 2 * math.pi / 50
    return metered_m3 - SimFlowMeter.error * math.sin(w * metered_m3) / w
