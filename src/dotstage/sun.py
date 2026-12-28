"""Sunrise and sunset for time windows, computed offline (NOAA's formula, accurate to a few minutes)."""

from __future__ import annotations

import math
from functools import lru_cache


@lru_cache(maxsize=16)  # asked for every frame by playlist triggers
def sun_times(yday: int, lat: float, lon: float, utc_offset: int) -> dict[str, int]:
    """{"sunrise", "sunset"} in minutes after local midnight; yday from 1, utc_offset in seconds."""
    g = 2 * math.pi / 365 * (yday - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                       - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(max(-89.9, min(89.9, lat)))
    x = math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(decl)) - math.tan(phi) * math.tan(decl)
    half_day = math.degrees(math.acos(max(-1.0, min(1.0, x))))
    # polar day and night: never quite 24 or 0 hours, so sunrise and sunset stay in the right order
    half_day = max(0.5, min(179.5, half_day))
    noon = 720 - 4 * lon - eqtime + utc_offset / 60
    # white nights: a sunset after midnight counts as the end of the day, so the windows keep their order
    return {"sunrise": max(0, round(noon - 4 * half_day)), "sunset": min(1439, round(noon + 4 * half_day))}
