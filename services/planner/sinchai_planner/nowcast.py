"""When the sky leaves the forecast, and what to expect of the hours after it.

One rule, used by the yearly comparison and by the live day. The last stretch of measured sun is compared with what was
expected of it. When it is off by more than a third, the coming hours are scaled the same way, and the scaling fades,
because an hour of cloud says a lot about the next hour and little about the evening. Nothing here has seen the future.
"""

from __future__ import annotations

import numpy as np

OFF_BY = 0.35  # how far the measured sun must be from the expected sun before the day is planned again
FADE_PER_HOUR = 0.6
MOST_A_DAY = 3
DARK_KW = 0.5  # below this both are too small to say anything


def ratio(measured_kw: float, expected_kw: float) -> float:
    return (measured_kw + 0.1) / (expected_kw + 0.1)


def left_forecast(measured_kw: float, expected_kw: float) -> bool:
    if measured_kw < DARK_KW and expected_kw < DARK_KW:
        return False
    return abs(ratio(measured_kw, expected_kw) - 1) > OFF_BY


def scaled(pv_kw: np.ndarray, seen: int, r: float, step_h: float, most_kw: float) -> np.ndarray:
    """The expected sun after slot `seen`, where the sun was `r` times what was expected."""
    hours = (np.arange(len(pv_kw)) - seen) * step_h
    weight = np.where(hours > 0, FADE_PER_HOUR ** np.maximum(hours, 0), 0.0)
    return np.minimum(pv_kw * (1 + (np.clip(r, 0.1, 3.0) - 1) * weight), most_kw)
