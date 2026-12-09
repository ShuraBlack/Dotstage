"""Values for "now playing" scenes, shared by the spotify and media services: the position as
running values (a smooth progress bar and time between fetches) and colors from the cover."""

from __future__ import annotations

import colorsys
from typing import Any

from PIL import Image, ImageStat

from .nodes.base import running


def accent_of(img: Image.Image) -> str | None:
    """A bright, saturated color of the cover (its mean is muddy); None for grey covers."""
    pal = img.convert("RGB").resize((24, 24)).quantize(8)
    rgb = pal.getpalette()
    best, score = None, 0.0
    for count, i in pal.getcolors():
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb[i * 3:i * 3 + 3]))
        if s > 0.2 and v > 0.2 and count * s * s * v > score:
            best, score = (h, s, v), count * s * s * v
    if best is None:
        return None
    r, g, b = colorsys.hsv_to_rgb(best[0], max(best[1], 0.6), max(best[2], 0.9))  # readable on LEDs
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def cover_colors(img: Image.Image | None, accent: str) -> dict[str, str]:
    """tint: the cover's mean, darkened for a background; accent: a bright cover color, else `accent`."""
    if img is None:
        return {"tint": "#000000", "accent": accent}
    r, g, b = (int(v * 0.35) for v in ImageStat.Stat(img.convert("RGB")).mean[:3])
    return {"tint": f"#{r:02x}{g:02x}{b:02x}", "accent": accent_of(img) or accent}


def position(values: dict[str, Any]) -> dict[str, Any]:
    """position (seconds) and progress (0..1) that keep moving while it plays, and length (seconds),
    from the keys is_playing, progress_ms and duration_ms."""
    total = max(1, values.get("duration_ms") or 1) / 1000
    pos = min(total, (values.get("progress_ms") or 0) / 1000)
    rate = 1 if values.get("is_playing") else 0
    return {"position": running(pos, rate, total), "progress": running(pos / total, rate / total, 1.0),
            "length": total}
