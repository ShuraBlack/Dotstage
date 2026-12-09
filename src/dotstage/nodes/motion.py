"""Simple animations every element can carry ("motion": [...]), combined by adding their offsets.

Each one turns the time since the scene appeared into a pixel offset and an opacity; the element is
only redrawn when those change, so a slow bob costs a few redraws per second, not 60.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MotionType = Literal["wiggle", "bob", "sway", "bounce", "pulse", "blink", "slide_in", "fade_in", "ring"]
# amount when none is given: pixels for moves, percent of fading for pulse
DEFAULTS = {"wiggle": 1, "bob": 2, "sway": 2, "bounce": 3, "pulse": 70, "blink": 0, "slide_in": 0, "fade_in": 0,
            "ring": 1}
RING_SHAKE, RING_SWINGS = 0.4, 5  # ring: shakes for this share of each cycle, this many times
OPACITY_STEP = 5  # percent; finer steps would redraw every frame without a visible difference


class Motion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: MotionType
    amount: float | None = Field(None, ge=0, le=128,
                                 description="pixels to move (pulse: % to fade); empty = default of the type")
    speed: float = Field(1, gt=0, le=10, description="cycles per second; slide/fade in: 1 / seconds it takes")
    edge: Literal["left", "right", "top", "bottom"] = Field("left", description="slide in: where it comes from")


def _ease_out(p: float) -> float:
    return 1 - (1 - min(1.0, p)) ** 3


def offset(motions: list[Motion], t: float, size: tuple[int, int]) -> tuple[int, int, int]:
    """(dx, dy, opacity %) at t seconds after the start; size = the parent's (for slide in)."""
    dx = dy = 0.0
    opacity = 100.0
    for m in motions:
        a = DEFAULTS[m.type] if m.amount is None else m.amount
        phase = t * m.speed
        if m.type == "wiggle":  # two unrelated frequencies: restless, but not random noise
            dx += a * math.sin(2 * math.pi * phase * 3.1)
            dy += a * math.sin(2 * math.pi * phase * 2.3 + 1.7)
        elif m.type == "bob":
            dy += a * math.sin(2 * math.pi * phase)
        elif m.type == "sway":
            dx += a * math.sin(2 * math.pi * phase)
        elif m.type == "bounce":
            dy -= a * abs(math.sin(math.pi * phase))
        elif m.type == "pulse":
            opacity *= 1 - min(a, 100) / 100 * (0.5 - 0.5 * math.cos(2 * math.pi * phase))
        elif m.type == "blink":
            opacity *= phase % 1 < 0.5
        elif m.type == "slide_in":
            left = 1 - _ease_out(phase)
            dist = a or (size[0] if m.edge in ("left", "right") else size[1])  # default: from off screen
            sign = -1 if m.edge in ("left", "top") else 1
            if m.edge in ("left", "right"):
                dx += sign * dist * left
            else:
                dy += sign * dist * left
        elif m.type == "ring":  # like a bell: a short fast shake that dies down, then a pause
            q = phase % 1 / RING_SHAKE
            if q < 1:
                dx += a * (1 - 0.5 * q) * math.sin(2 * math.pi * RING_SWINGS * q)
        elif m.type == "fade_in":
            opacity *= _ease_out(phase)
    return round(dx), round(dy), round(opacity / OPACITY_STEP) * OPACITY_STEP

