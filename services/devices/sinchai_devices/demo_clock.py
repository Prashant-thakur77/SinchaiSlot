"""A demo day that runs fast. The edge and the drive simulator each work out the time of day from the computer's clock,
so the sun on the simulated panels fits the plan the edge is following without the two having to talk to each other."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

DAY_S = 86_400


@dataclass(frozen=True)
class DemoClock:
    speed: float  # demo seconds in one real second
    epoch: Callable[[], float] = time.time

    def seconds(self) -> float:
        """Demo seconds; the time of day is the rest after dividing by one day."""
        return self.epoch() * self.speed

    def read(self, day: date) -> tuple[int, datetime]:
        """(which lap of the demo day this is, the time now on `day`)."""
        lap, rest = divmod(self.seconds(), DAY_S)
        return int(lap), datetime(day.year, day.month, day.day) + timedelta(seconds=rest)
