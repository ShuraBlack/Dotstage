"""Weather visuals drawn in code (no icon files, no licensing): animated icon and sky background.

Both read the weather service's data keys: <service>.code, .is_day, .sunrise_h, .sunset_h.
"""

from __future__ import annotations

import math
import random
import time
from itertools import pairwise
from typing import Any

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from .base import Context, Node, register


def condition(code: Any) -> str:
    """WMO weather code -> clear, partly, cloudy, fog, rain, snow, storm."""
    if not isinstance(code, int | float):
        return "clear"
    code = int(code)
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "rain"


def _cloud(d: ImageDraw.ImageDraw, cx: float, cy: float, s: float, color: str) -> None:
    """Cloud of three bumps and a flat bottom, centered at (cx, cy), width ~ s."""
    r = s * 0.22
    for dx, dy, rr in ((-0.22, 0.05, r), (0.0, -0.1, r * 1.3), (0.24, 0.05, r * 0.95)):
        x, y = cx + dx * s, cy + dy * s
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=color)
    d.rectangle((cx - s * 0.42, cy + 0.02 * s, cx + s * 0.44, cy + r + 0.05 * s), fill=color)


def draw_icon(kind: str, day: bool, s: int, phase: int) -> Image.Image:
    """Icon of size s x s for animation phase 0..7."""
    img = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(img)
    c = s / 2

    def sun(cx, cy, r):
        ray = r * (1.45 + 0.15 * math.sin(phase * math.pi / 4))
        for i in range(8):
            a = i * math.pi / 4 + phase * 0.05
            d.line((cx + math.cos(a) * r * 1.15, cy + math.sin(a) * r * 1.15,
                    cx + math.cos(a) * ray, cy + math.sin(a) * ray), fill="#ffcc00", width=max(1, s // 16))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#ffd21f")

    def moon(cx, cy, r):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#e8e8f0")
        o = r * 0.55
        d.ellipse((cx - r + o, cy - r - o * 0.3, cx + r + o, cy + r - o * 0.3), fill=(0, 0, 0, 0))

    body = sun if day else moon
    if kind == "clear":
        body(c, c, s * 0.24)
        return img
    if kind == "partly":
        body(s * 0.36, s * 0.36, s * 0.18)
        _cloud(d, s * 0.56, s * 0.62, s * 0.62, "#f0f0f0")
        return img
    if kind == "fog":
        for i in range(4):
            shift = (phase + i * 2) % 8 / 8 * s * 0.2
            y = s * (0.3 + i * 0.14)
            d.line((s * 0.12 + shift, y, s * 0.78 + shift, y), fill="#b8bec8", width=max(1, s // 12))
        return img
    dark = kind == "storm"
    _cloud(d, c, s * 0.4, s * 0.8, "#6b7280" if dark else "#d9dde3")
    low = s * 0.62
    if kind == "rain":
        for i in range(4):
            x = s * (0.25 + i * 0.17)
            y = low + ((phase * 2 + i * 3) % 8) / 8 * s * 0.3
            d.line((x, y, x - s * 0.04, y + s * 0.1), fill="#4da6ff", width=max(1, s // 16))
    elif kind == "snow":
        for i in range(4):
            x = s * (0.24 + i * 0.17) + (1 if (phase + i) % 4 < 2 else -1)
            y = low + ((phase + i * 2) % 8) / 8 * s * 0.3
            r = max(0.6, s / 28)
            d.ellipse((x - r, y - r, x + r, y + r), fill="#ffffff")
    elif kind == "storm" and phase in (0, 1, 5):
        pts = [(c + s * 0.05, low - s * 0.04), (c - s * 0.1, low + s * 0.16), (c + s * 0.02, low + s * 0.16),
               (c - s * 0.08, low + s * 0.34)]
        d.line(pts, fill="#ffe14d", width=max(1, s // 12))
    return img


@register("weather_icon")
class WeatherIcon(Node):
    """Animated icon for the current weather. size 0 = height of the parent."""

    service: str = "weather"
    size: int = Field(0, ge=0)
    update_hz: float = Field(8, ge=0)

    _key: tuple = PrivateAttr(())

    def _state(self, ctx: Context, now: float) -> tuple[str, bool, int]:
        d = ctx.data
        return (condition(d.get(f"{self.service}.code")), bool(d.get(f"{self.service}.is_day", True)),
                int(now * 4) % 8)

    def update(self, now: float, ctx: Context) -> None:
        key = self._state(ctx, now)
        if key[0] in ("clear", "partly", "cloudy") and key[1]:
            key = (*key[:2], key[2] // 2 * 2)  # slow sun pulse
        elif key[0] == "cloudy":
            key = (*key[:2], 0)  # static
        if key != self._key:
            self._key = key
            self.mark_dirty()

    def bounds(self, ctx, parent):
        s = self.size or parent[1]
        return (self.x, self.y, s, s)

    def draw(self, img, draw, ctx):
        if not self._key:
            return
        s = self.size or img.height
        img.alpha_composite(draw_icon(self._key[0], self._key[1], s, self._key[2]), (self.x, self.y))


# sky colors (top, bottom) over the day
_SKY = {
    "night": ((2, 3, 12), (12, 18, 52)),
    "dawn": ((40, 40, 110), (255, 126, 95)),
    "day": ((40, 110, 220), (150, 205, 255)),
    "dusk": ((60, 30, 95), (253, 94, 83)),
}


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b, strict=True))


def local_hour() -> float:
    lt = time.localtime()
    return lt.tm_hour + lt.tm_min / 60


def sky_colors(hour: float, sunrise: float, sunset: float) -> tuple[tuple, tuple]:
    """Blend the palette by the hour relative to sunrise/sunset (all in local hours)."""
    keys = [
        (sunrise - 1.0, "night"), (sunrise, "dawn"), (sunrise + 1.0, "day"),
        (sunset - 1.0, "day"), (sunset, "dusk"), (sunset + 1.0, "night"),
    ]
    if hour <= keys[0][0] or hour >= keys[-1][0]:
        return _SKY["night"]
    for (h1, n1), (h2, n2) in pairwise(keys):
        if h1 <= hour <= h2:
            t = (hour - h1) / (h2 - h1) if h2 > h1 else 0
            (a1, b1), (a2, b2) = _SKY[n1], _SKY[n2]
            return _mix(a1, a2, t), _mix(b1, b2, t)
    return _SKY["day"]


@register("sky")
class Sky(Node):
    """Animated background: sky color by time of day, stars at night, drifting clouds,
    rain or snow depending on the weather service."""

    service: str = "weather"
    update_hz: float = Field(10, ge=0)
    particles: int = Field(24, ge=0, le=200, description="raindrops / snowflakes / stars")

    _frame: int = PrivateAttr(-1)
    _gradient: dict = PrivateAttr(default_factory=dict)

    def update(self, now: float, ctx: Context) -> None:
        frame = int(now * self.update_hz) if self.update_hz else 0
        if frame != self._frame:
            self._frame = frame
            self.mark_dirty()

    def _bg(self, size, top, bottom) -> Image.Image:
        key = (size, top, bottom)
        if key not in self._gradient:
            self._gradient.clear()
            col = Image.new("RGBA", (1, size[1]))
            for y in range(size[1]):
                col.putpixel((0, y), (*_mix(top, bottom, y / max(1, size[1] - 1)), 255))
            self._gradient[key] = col.resize(size)
        return self._gradient[key]

    def bounds(self, ctx, parent):
        return (0, 0, *parent)

    def draw(self, img, draw, ctx):
        d = ctx.data
        hour = local_hour()
        sunrise = d.get(f"{self.service}.sunrise_h") or 7.0
        sunset = d.get(f"{self.service}.sunset_h") or 19.0
        top, bottom = sky_colors(hour, sunrise, sunset)
        kind = condition(d.get(f"{self.service}.code"))
        if kind in ("cloudy", "rain", "snow", "storm", "fog"):  # overcast: greyer sky
            grey = (70, 75, 85) if kind in ("rain", "storm") else (120, 125, 135)
            top, bottom = _mix(top, grey, 0.55), _mix(bottom, grey, 0.55)
        w, h = img.size
        img.alpha_composite(self._bg((w, h), top, bottom))
        t = self._frame / max(1.0, self.update_hz)
        rnd = random.Random(42)  # same star/drop layout every frame, only time moves it
        night = hour < sunrise or hour > sunset
        if night and kind in ("clear", "partly"):
            for _ in range(self.particles):
                x, y, p = rnd.randrange(w), rnd.randrange(max(1, h * 2 // 3)), rnd.random()
                level = int(120 + 120 * (0.5 + 0.5 * math.sin(t * 2 + p * 6.28)))
                draw.point((x, y), fill=(level, level, level))
        if kind in ("partly", "cloudy", "rain", "snow", "storm"):
            shade = "#5b6170" if kind in ("rain", "storm") else ("#9aa3b0" if night else "#e6edf5")
            for i in range(3 if kind != "partly" else 2):
                cx = (rnd.random() * w + t * (2 + i)) % (w + 24) - 12
                _cloud(draw, cx, h * (0.15 + 0.1 * i), w * 0.35, shade)
        if kind in ("rain", "storm"):
            for _ in range(self.particles):
                x0, speed = rnd.randrange(w), 20 + rnd.random() * 15
                y = (rnd.random() * h + t * speed) % h
                draw.line((x0, y, x0, y + 1), fill=(90, 160, 255))
        elif kind == "snow":
            for _ in range(self.particles):
                x0, speed = rnd.randrange(w), 4 + rnd.random() * 4
                y = (rnd.random() * h + t * speed) % h
                draw.point((x0 + int(math.sin(t + x0) * 1.5), y), fill=(255, 255, 255))
        elif kind == "fog":
            for i in range(4):
                y = int(h * (0.3 + 0.15 * i))
                draw.line((0, y, w, y), fill=_mix(bottom, (200, 205, 215), 0.5))
