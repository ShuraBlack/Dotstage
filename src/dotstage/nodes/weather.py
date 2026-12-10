"""Weather visuals drawn in code (no icon files, no licensing): animated icon and sky background.

Both read the weather service's data keys: <service>.code, .is_day, .sunrise_h, .sunset_h.
"""

from __future__ import annotations

import math
import random
import time
from functools import cache
from itertools import pairwise
from typing import Any

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from .base import MAX_PX, Container, Context, Node, register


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


def _cloud(d: ImageDraw.ImageDraw, cx: float, cy: float, s: float, color) -> None:
    """Soft background cloud of three bumps and a flat bottom, centered at (cx, cy), width ~ s."""
    r = s * 0.22
    for dx, dy, rr in ((-0.22, 0.05, r), (0.0, -0.1, r * 1.3), (0.24, 0.05, r * 0.95)):
        x, y = cx + dx * s, cy + dy * s
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=color)
    d.rectangle((cx - s * 0.42, cy + 0.02 * s, cx + s * 0.44, cy + r + 0.05 * s), fill=color)


# ---- 16x16 pixel-art icons: shapes as 1-bit masks, shaded by their edges ----------------------
_SUN = [
    "................",
    ".......##.......",
    "..#....##....#..",
    "...#........#...",
    "......####......",
    ".....######.....",
    "....########....",
    ".##.########.##.",
    ".##.########.##.",
    "....########....",
    ".....######.....",
    "......####......",
    "...#........#...",
    "..#....##....#..",
    ".......##.......",
    "................",
]
_CLOUD = [
    ".......####.....",
    "......######....",
    "..###.#######...",
    ".#############..",
    ".##############.",
    "################",
    "################",
    ".##############.",
]
_BOLT = ["...###", "..###.", ".####.", "#####.", "..##..", ".##...", ".#...."]


def _mask(rows: list[str]) -> set[tuple[int, int]]:
    return {(x, y) for y, r in enumerate(rows) for x, ch in enumerate(r) if ch == "#"}


def _blit(px, shape: set, ox: int, oy: int, body, light=None, dark=None) -> None:
    """Draw shape at (ox, oy): top edge light, bottom edge dark, rest body."""
    for x, y in shape:
        c = body
        if light and (x, y - 1) not in shape:
            c = light
        elif dark and (x, y + 1) not in shape:
            c = dark
        if 0 <= ox + x < 16 and 0 <= oy + y < 16:
            px[ox + x, oy + y] = c


def _disc(cx: float, cy: float, r: float) -> set[tuple[int, int]]:
    return {(x, y) for x in range(16) for y in range(16) if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r}


def _sprite(kind: str, day: bool, phase: int) -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    px = img.load()
    sun_body, sun_light, sun_dark, ray = (255, 196, 30, 255), (255, 240, 150, 255), (255, 140, 20, 255), (255, 170, 20, 255)
    moon_body, moon_light, moon_dark = (225, 228, 240, 255), (255, 255, 255, 255), (150, 160, 190, 255)
    cloud = ((236, 240, 246, 255), (255, 255, 255, 255), (160, 172, 190, 255))
    grey = ((150, 158, 172, 255), (190, 196, 206, 255), (96, 104, 120, 255))
    storm = ((96, 102, 118, 255), (130, 136, 150, 255), (60, 64, 78, 255))

    def sun(ox: int, oy: int, small: bool) -> None:
        shape = _mask(_SUN)
        core = {(x, y) for x, y in shape if 4 <= x <= 11 and 4 <= y <= 11}
        rays = shape - core
        if phase % 2:  # twinkle: drop the outer ray tips
            rays = {(x, y) for x, y in rays if 2 <= x <= 13 and 2 <= y <= 13}
        if small:
            core = {(x // 2 + 2, y // 2 + 2) for x, y in core}
            rays = {(x // 2 + 2, y // 2 + 2) for x, y in rays if (x // 2 + 2, y // 2 + 2) not in core}
        _blit(px, rays, ox, oy, ray)
        _blit(px, core, ox, oy, sun_body, sun_light, sun_dark)

    def moon(ox: int, oy: int, r: float) -> None:
        shape = _disc(8, 8, r) - _disc(8 + r * 0.55, 8 - r * 0.45, r * 0.85)
        _blit(px, shape, ox, oy, moon_body, moon_light, moon_dark)

    def cloud_at(ox: int, oy: int, colors=cloud) -> None:
        _blit(px, _mask(_CLOUD), ox, oy, *colors)

    if kind == "clear":
        if day:
            sun(0, 0, False)
        else:
            moon(0, 0, 6.5)
            for i, (sx, sy) in enumerate(((13, 3), (11, 12), (3, 14))):
                if (phase + i) % 4:
                    px[sx, sy] = (255, 255, 255, 255) if (phase + i) % 4 == 1 else (150, 160, 200, 255)
        return img
    if kind == "partly":
        if day:
            sun(-3, -3, False)
        else:
            moon(-3, -3, 5)
        cloud_at(0, 6)
        return img
    if kind == "fog":
        for i, (y, length) in enumerate(((3, 11), (6, 13), (9, 10), (12, 12))):
            shift = (phase + i * 3) % 8 // 2 - 1
            start = 1 + (i % 2) * 2 + shift
            for x in range(start, min(16, start + length)):
                px[x, y] = (200, 206, 216, 255) if (x + i) % 5 else (150, 156, 170, 255)
        return img
    if kind == "cloudy":
        cloud_at(4, 0, grey)
        cloud_at(0, 6)
        return img
    cloud_at(0, 0, storm if kind == "storm" else grey)
    if kind == "rain" or kind == "storm":
        for i, x in enumerate((3, 7, 11, 5, 9, 13)[: 6 if kind == "rain" else 3]):
            y = 10 + (phase + i * 3) % 6
            for dy in (0, 1):
                if y + dy < 16:
                    px[x - (y + dy - 10) // 3, y + dy] = (80, 160, 255, 255)
    if kind == "snow":
        for i, x in enumerate((3, 8, 13, 5, 11)):
            y = 10 + (phase // 2 + i * 2) % 5
            x += 1 if (phase // 2 + i) % 4 < 2 else 0
            flake = ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)) if i < 3 else ((0, 0),)
            for dx, dy in flake:
                if 0 <= x + dx < 16 and 9 <= y + dy < 16:
                    px[x + dx, y + dy] = (255, 255, 255, 255) if (dx, dy) == (0, 0) else (170, 200, 255, 255)
    if kind == "storm" and phase % 4 != 3:
        _blit(px, _mask(_BOLT), 6, 9, (255, 220, 60, 255), (255, 250, 190, 255))
    return img


def draw_icon(kind: str, day: bool, s: int, phase: int) -> Image.Image:
    """Icon of size s x s for animation phase 0..7. Drawn as 16x16 pixel art and enlarged in whole
    pixels (crisp), centered; sizes below 16 are scaled down."""
    sprite = _sprite(kind, day, phase)
    out = Image.new("RGBA", (s, s))
    if s < 16:
        return sprite.resize((s, s), Image.Resampling.NEAREST)
    k = s // 16
    big = sprite.resize((16 * k, 16 * k), Image.Resampling.NEAREST)
    out.alpha_composite(big, ((s - big.width) // 2, (s - big.height) // 2))
    return out


@register("weather_icon")
class WeatherIcon(Node):
    """Animated icon for the current weather. size 0 = height of the parent."""

    service: str = "weather"
    size: int = Field(0, ge=0, le=MAX_PX)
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


def moon_disc(s: int, phase: float) -> Image.Image:
    """s x s moon for phase 0..1 (0 = new, 0.5 = full; waxing lit on the right as seen from the
    north). Hard pixel edge, one mid-tone pixel along the terminator, faint earthshine on the dark side."""
    img = Image.new("RGBA", (s, s))
    px = img.load()
    r, k = s / 2, math.cos(2 * math.pi * phase)
    for y in range(s):
        for x in range(s):
            nx, ny = (x + 0.5 - r) / r, (y + 0.5 - r) / r
            if nx * nx + ny * ny > 1:
                continue
            edge = math.sqrt(1 - ny * ny) * k  # terminator x at this row
            lit = (nx - edge if phase < 0.5 else -edge - nx) * r  # pixels into the lit side
            px[x, y] = ((236, 234, 218, 255) if lit >= 0.5 else (150, 150, 145, 255) if lit > -0.5
                        else (36, 40, 58, 255))
    return img


@register("moon")
class Moon(Node):
    """Current moon phase from the weather service (moon_phase) as a lit disc. size 0 = height of
    the parent."""

    service: str = "weather"
    size: int = Field(0, ge=0, le=MAX_PX)
    update_hz: float = Field(0.1, ge=0)

    _phase: Any = PrivateAttr(None)

    def update(self, now: float, ctx: Context) -> None:
        phase = ctx.data.get(f"{self.service}.moon_phase")
        if phase != self._phase:
            self._phase = phase
            self.mark_dirty()

    def bounds(self, ctx, parent):
        s = self.size or parent[1]
        return (self.x, self.y, s, s)

    def draw(self, img, draw, ctx):
        if isinstance(self._phase, int | float):
            img.alpha_composite(moon_disc(self.size or img.height, self._phase), (self.x, self.y))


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
    _shown: Any = PrivateAttr(None)
    _gradient: dict = PrivateAttr(default_factory=dict)

    def update(self, now: float, ctx: Context) -> None:
        frame = int(now * self.update_hz) if self.update_hz else 0
        d = ctx.data
        kind = condition(d.get(f"{self.service}.code"))
        hour = local_hour()
        night = hour < (d.get(f"{self.service}.sunrise_h") or 7.0) or hour > (d.get(f"{self.service}.sunset_h") or 19.0)
        moving = kind in ("partly", "cloudy", "rain", "snow", "storm") or (night and kind == "clear" and self.particles)
        # a clear day or fog stands still: redraw only when its colors may have moved on with the hour
        shown = frame if moving else (kind, night, int(now // 30))
        if shown != self._shown:
            self._frame, self._shown = frame, shown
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
            # drifting haze clouds, semi-transparent so text on top stays readable
            haze = Image.new("RGBA", (w, h))
            hd = ImageDraw.Draw(haze)
            shade = (90, 97, 112, 110) if kind in ("rain", "storm") else ((150, 160, 175, 70) if night else (255, 255, 255, 80))
            for i in range(3 if kind != "partly" else 2):
                cx = (rnd.random() * w + t * (1.5 + i)) % (w + 30) - 15
                _cloud(hd, cx, h * (0.12 + 0.12 * i), w * 0.3, shade)
            img.alpha_composite(haze)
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


# ---- 12x12 pixel-art icons for forecasts, hand-drawn (scaling the 16x16 ones loses detail) ----
_SMALL_COLORS = {
    "Y": (255, 196, 30), "y": (255, 236, 140), "d": (240, 130, 20), "o": (255, 160, 20),
    "W": (232, 238, 246), "w": (255, 255, 255), "s": (150, 164, 186), "G": (150, 158, 172),
    "g": (196, 202, 212), "k": (96, 104, 122), "D": (92, 98, 116), "K": (58, 62, 78),
    "B": (70, 150, 255), "b": (150, 205, 255), "*": (255, 255, 255), "+": (150, 190, 255),
    "Z": (255, 214, 40), "z": (255, 248, 180), "F": (205, 211, 222), "f": (130, 138, 156),
}
_SMALL: dict[str, list[str]] = {
    "clear": [
        ".....oo.....", "..o......o..", "....yyyy....", "...yYYYYY...",
        "..yYYYYYYd..", "o.yYYYYYYd.o", "o.YYYYYYYd.o", "..YYYYYYdd..",
        "...YYYYdd...", "....dddd....", "..o......o..", ".....oo.....",
    ],
    "partly": [
        ".o..o.......", "...yyy......", "o.yYYYY.o...", "..YYYYww....",
        ".oYYYwWWw...", "...wwWWWWw..", "..wWWWWWWWw.", ".wWWWWWWWWWw",
        "wWWWWWWWWWWW", "WWWWWWWWWWWs", ".ssssssssss.", "............",
    ],
    "cloudy": [
        "............", "......ggg...", "....gGGGGg..", "...gGwwwGGg.",
        "..gwWWWWwkGk", ".wWWWWWWWWk.", "wWWWWWWWWWWw", "WWWWWWWWWWWW",
        "WWWWWWWWWWWs", ".ssssssssss.", "............", "............",
    ],
    "fog": [
        "............", "..gggggggg..", "............", "FFFFFFFFFF..",
        "............", "..FFFFFFFFFF", "............", "FFFFFFFFF...",
        "............", "..ffffffff..", "............", "............",
    ],
    "rain": [
        "....ggg.....", "..ggGGGgg...", ".gGGGGGGGg..", "gGGGGGGGGGg.",
        "GGGGGGGGGGGk", ".kkkkkkkkkk.", "............", "..b...b...b.",
        "..B..B...B..", ".B...B..B...", ".B..B...B...", "............",
    ],
    "snow": [
        "....ggg.....", "..ggGGGgg...", ".gGGGGGGGg..", "gGGGGGGGGGg.",
        "GGGGGGGGGGGk", ".kkkkkkkkkk.", "............", "..+.....+...",
        ".+*+...+*+..", "..+..+..+...", ".....*+.....", "......+.....",
    ],
    "storm": [
        "....DDD.....", "..DDDDDDD...", ".DDDDDDDDD..", "DDDDDDDDDDD.",
        "DDDDDDDzzzDK", ".KKKKKzZZKK.", ".....zZZ....", "....zZZZZZ..",
        "..B...ZZZ...", ".B...ZZ...B.", "....ZZ...B..", "....Z.......",
    ],
}


@cache
def small_icon(kind: str) -> Image.Image:
    """12x12 icon for condition() kinds; drawn on daytime."""
    img = Image.new("RGBA", (12, 12))
    for y, row in enumerate(_SMALL.get(kind, _SMALL["clear"])):
        for x, ch in enumerate(row):
            if ch in _SMALL_COLORS:
                img.putpixel((x, y), (*_SMALL_COLORS[ch], 255))
    return img


def _deg(value: Any) -> str:
    return f"{round(value)}°" if isinstance(value, int | float) else "--"


@register("forecast")
class Forecast(Container):
    """Daily forecast from the weather service's _daily list: one column per day with weekday,
    icon, high and low, plus the chance of rain when there is room below. w/h of 0 = parent size."""

    service: str = "weather"
    days: int = Field(3, ge=1, le=8, description="columns")
    start: int = Field(0, ge=0, le=15, description="first day: 0 = today, 1 = tomorrow")
    font: str = "4x6"
    color: str = "#ffffff"
    min_color: str = "#6fb4ff"
    label_color: str = "#9fb0c8"
    today_color: str = "#ffc34d"
    precip_color: str = Field("#4f8fe0", description="chance of rain")
    update_hz: float = Field(1, ge=0)

    _seen: Any = PrivateAttr(None)

    def update(self, now: float, ctx: Context) -> None:
        items = ctx.data.get(f"{self.service}._daily")
        if items is not self._seen:  # the service publishes a new list on every fetch
            self._seen = items
            self.mark_dirty()

    def draw_background(self, img, draw, ctx):
        items = self._seen if isinstance(self._seen, list) else []
        font = ctx.font(self.font)
        th = font.getbbox("Ag")[3]
        w, h = img.size
        for i, item in enumerate(items[self.start: self.start + self.days]):
            if not isinstance(item, dict):
                continue
            x0, x1 = w * i // self.days, w * (i + 1) // self.days
            cx = (x0 + x1) // 2

            def center(text: str, y: int, fill: str, cx=cx) -> None:
                draw.text((cx - int(font.getlength(text)) // 2, y), text, fill=fill, font=font)

            today = self.start + i == 0
            center(str(item.get("day") or ""), 0, self.today_color if today else self.label_color)
            img.alpha_composite(small_icon(condition(item.get("code"))), (cx - 6, th))
            y = th + 13  # the label's descender row and the icon's empty bottom row act as gaps
            center(_deg(item.get("max")), y, self.color)
            center(_deg(item.get("min")), y + th, self.min_color)
            precip = item.get("precip")
            if y + 3 * th <= h and isinstance(precip, int | float) and precip >= 10:
                center(f"{round(precip)}%", y + 2 * th, self.precip_color)
