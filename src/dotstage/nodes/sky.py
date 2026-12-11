"""Sky background: colors by time of day (or one fixed color), stars at night, and weather on top:
drifting clouds, rain, thunderstorm with lightning, snow, fog, or falling leaves / cherry blossoms.
`auto` follows the weather service's code.

Cheap enough for a Pi 3: clouds are pre-rendered sprites, fog is a precomputed noise strip that
scrolls sideways (pasted as a mask), the particles are a few dozen to ~150 points, lines and sprites.
"""

from __future__ import annotations

import math
import os
import random
from typing import Any, Literal

from PIL import Image, ImageColor, ImageDraw, ImageFilter
from pydantic import Field, PrivateAttr, model_validator

from .base import Context, Node, register
from .weather import _mix, condition, local_hour, sky_colors

# auto: weather condition -> (kind, intensity factor); a clear day stands still (no redraws, cheap on a Pi)
AUTO = {"clear": ("clear", 1.0), "partly": ("clouds", 0.55), "cloudy": ("clouds", 1.0), "fog": ("fog", 1.0),
        "rain": ("rain", 1.0), "snow": ("snow", 1.0), "storm": ("storm", 1.0)}
# kind -> clouds above it: (coverage 0..1, color) or None
CLOUDS = {"rain": (0.6, (70, 78, 96)), "storm": (0.95, (62, 62, 88)), "snow": (0.4, (96, 104, 124))}
LIT = (215, 215, 245)  # clouds in a lightning flash
LEAF_COLORS = ((255, 120, 0), (214, 42, 30), (255, 194, 26), (170, 84, 30), (240, 80, 10))
PETAL_COLORS = ((255, 183, 197), (255, 143, 177), (255, 214, 224), (255, 240, 245))
LEAF_SHAPES = ((".#", "##"), ("##.", ".##"), ("#.", "##", ".#"))  # each tumbles: drawn mirrored every other step
PETAL_SHAPES = (("#",), ("##",), ("#.", ".#"))
STAR_PX = 85  # one star per this many pixels (24 on 64x32)


def _rgb(c: str) -> tuple[int, int, int]:
    try:
        return ImageColor.getrgb(c)[:3]
    except ValueError:
        return (255, 0, 255)


def _noise(size: tuple[int, int]) -> Image.Image:
    return Image.frombytes("L", size, os.urandom(size[0] * size[1]))


def _scrolling_noise(w: int, h: int, cells: tuple[int, int], amp: int) -> Image.Image:
    """Smooth noise 0..amp, w x h, stacked twice so any h-high window wraps without a seam."""
    small = _noise((max(2, cells[0]), max(3, cells[1])))
    small.paste(small.crop((0, 0, small.width, 1)), (0, small.height - 1))  # last row = first
    tile = small.point(lambda v: v * amp // 255).resize((w, h), Image.Resampling.BICUBIC)
    out = Image.new("L", (w, 2 * h))
    out.paste(tile, (0, 0))
    out.paste(tile, (0, h))
    return out


def _sprites(shapes, colors) -> list[tuple[Image.Image, Image.Image]]:
    """(sprite, mirrored) per shape and color."""
    out = []
    for shape in shapes:
        for c in colors:
            img = Image.new("RGBA", (len(shape[0]), len(shape)))
            for y, row in enumerate(shape):
                for x, ch in enumerate(row):
                    if ch == "#":
                        img.putpixel((x, y), (*c, 255))
            out.append((img, img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)))
    return out


def _puff(s: int, color, rnd: random.Random) -> Image.Image:
    """Cloud sprite about s px wide: a few round bumps on a flat bottom, light on top, darker below."""
    sw, sh = s + 2, int(s * 0.5) + 2
    mask = Image.new("L", (sw, sh))
    d = ImageDraw.Draw(mask)
    bottom = sh - 1.5
    n = 3 + (s > 20)
    for i in range(n):
        x, r = 1 + s * (0.18 + 0.64 * i / (n - 1)), s * rnd.uniform(0.13, 0.2) * (1.4 if 0 < i < n - 1 else 1)
        y = bottom - r * rnd.uniform(0.7, 1.1)
        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    d.rectangle((1 + s * 0.12, bottom - s * 0.12, 1 + s * 0.88, bottom), fill=255)
    mask.paste(0, (0, int(bottom) + 1, sw, sh))  # flat underside
    col = Image.new("RGB", (1, sh))
    col.putdata([tuple(min(255, int(v * (1.15 - 0.6 * y / sh))) for v in color) for y in range(sh)])
    sprite = col.resize((sw, sh))
    sprite.putalpha(mask.filter(ImageFilter.GaussianBlur(0.6)))
    return sprite


@register("sky")
class Sky(Node):
    """Animated background: sky color by time of day (or a fixed color), stars at night, and the
    weather on top: clouds, rain, thunderstorm, snow, fog, or falling leaves / cherry blossoms."""

    kind: Literal["auto", "clear", "clouds", "rain", "storm", "snow", "fog", "leaves", "blossoms"] = Field(
        "auto", description="auto = from the weather service; clear = only the sky")
    service: str = Field("weather", description="weather service: code for auto, sunrise and sunset")
    intensity: float = Field(0.6, ge=0.1, le=1, description="how much falls (clouds and fog: how much of the sky)")
    background: str = Field("", description="empty = sky color by time of day; a color = always this color")
    update_hz: float = Field(20, ge=0)

    _look: tuple = PrivateAttr(())  # (kind, intensity factor, night) the state was built for
    _built: tuple = PrivateAttr(())  # (size, look)
    _frame: Any = PrivateAttr(-1)
    _drawn: Any = PrivateAttr(-2)
    _t: float = PrivateAttr(0.0)
    _out: Image.Image | None = PrivateAttr(None)
    _gradient: dict = PrivateAttr(default_factory=dict)
    _layers: list = PrivateAttr(default_factory=list)  # fog: (noise strip, px/s, color)
    _clouds_: list = PrivateAttr(default_factory=list)  # x, y, px/s, sprite, lit sprite
    _parts: list = PrivateAttr(default_factory=list)
    _splash: list = PrivateAttr(default_factory=list)
    _sprites: list = PrivateAttr(default_factory=list)
    _flash: float = PrivateAttr(0.0)
    _bolt: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    @model_validator(mode="before")
    @classmethod
    def _old_fields(cls, data: Any) -> Any:
        # scenes from before 0.14 have `particles` (drops / flakes / stars, default 24): now `intensity`
        if isinstance(data, dict) and "particles" in data:
            data = dict(data)
            p = data.pop("particles")
            if isinstance(p, int | float) and "intensity" not in data:
                data["intensity"] = min(1.0, max(0.1, p / 40))
        return data

    def __setattr__(self, key, value):
        super().__setattr__(key, value)
        if not key.startswith("_"):
            self._built = ()  # a changed field rebuilds the weather

    @property
    def dt(self) -> float:
        return 1 / self.update_hz if self.update_hz else 0.0

    def _sun(self, d: dict) -> tuple[float, float, float]:
        return (local_hour(), d.get(f"{self.service}.sunrise_h") or 7.0, d.get(f"{self.service}.sunset_h") or 19.0)

    def _overcast(self) -> bool:
        kind, k, _ = self._look
        return kind in ("rain", "storm", "snow", "fog") or (kind == "clouds" and k >= 1)

    def _stars(self) -> bool:
        return not self.background and self._look[2] and not self._overcast()

    def update(self, now: float, ctx: Context) -> None:
        d = ctx.data
        hour, sunrise, sunset = self._sun(d)
        night = not self.background and (hour < sunrise or hour > sunset)  # only dims the time-of-day sky
        kind, k = AUTO[condition(d.get(f"{self.service}.code"))] if self.kind == "auto" else (self.kind, 1.0)
        self._look = (kind, k, night)
        moving = kind != "clear" or self._stars()
        # a clear day stands still: redraw only when its colors may have moved on with the hour
        frame = (int(now * self.update_hz) if self.update_hz else 0) if moving else ("still", int(now // 30))
        if frame != self._frame:
            self._frame, self._t = frame, now
            self.mark_dirty()

    def bounds(self, ctx, parent):
        return (0, 0, *parent)

    def draw(self, img, draw, ctx):
        size = img.size
        if not self._look:  # drawn without an update first
            self.update(0, ctx)
        if self._built != (size, self._look):
            self._setup(size)
            self._built, self._out = (size, self._look), None
        if self._out is None or self._drawn != self._frame:  # parent redraws reuse the frame
            self._drawn = self._frame
            self._out = self._render(size, self._t, ctx.data)
        img.paste(self._out, (0, 0))

    # ---- background ----

    def _bg(self, size, d: dict) -> Image.Image:
        if self.background:
            top = bottom = _rgb(self.background)
        else:
            top, bottom = sky_colors(*self._sun(d))
            if self._overcast():  # greyer sky
                grey = (70, 75, 85) if self._look[0] in ("rain", "storm") else (120, 125, 135)
                top, bottom = _mix(top, grey, 0.55), _mix(bottom, grey, 0.55)
        key = (size, top, bottom)
        if key not in self._gradient:
            self._gradient.clear()
            col = Image.new("RGB", (1, size[1]))
            col.putdata([_mix(top, bottom, y / max(1, size[1] - 1)) for y in range(size[1])])
            self._gradient[key] = col.resize(size)
        return self._gradient[key]

    # ---- weather ----

    def _setup(self, size):
        w, h = size
        kind, k, night = self._look
        rnd, amount = self._rnd, self.intensity * k
        self._layers, self._parts, self._splash, self._flash, self._clouds_ = [], [], [], 0.0, []
        dim = 0.45 if night else 1.0
        if kind == "clouds":
            self._clouds(size, amount, tuple(int(v * dim) for v in (190, 198, 220)), 0.8)
        elif kind == "fog":
            for feature, v, c, gain in (((40, 10), 2, (80, 86, 96), 0.8), ((28, 6), 5, (140, 146, 156), 0.3 + 0.6 * amount)):
                c = tuple(int(x * (0.6 if night else 1)) for x in c)
                self._layers.append((self._strip(size, feature, lambda y: 0.4 + 0.6 * y / h, 0.3, gain), v, c))
        elif kind in CLOUDS:
            cover, color = CLOUDS[kind]
            self._clouds(size, cover, tuple(int(v * (0.7 if night else 1)) for v in color), 0.35)
        if kind in ("leaves", "blossoms"):
            self._sprites = _sprites(*((LEAF_SHAPES, LEAF_COLORS) if kind == "leaves" else (PETAL_SHAPES, PETAL_COLORS)))
        n = {"rain": 1 / 28, "storm": 1 / 20, "snow": 1 / 40, "leaves": 1 / 170, "blossoms": 1 / 90}.get(kind, 0)
        self._parts = [self._new(size, rnd.uniform(-h, h)) for _ in range(int(n * amount * w * h) + 1)] if n else []

    def _strip(self, size, feature, fade, cut: float, gain: float) -> Image.Image:
        """Smooth noise 2w wide that wraps sideways (blobs of about feature = (x, y) px), cut at `cut`
        (0..1), with contrast gain and faded by row (fade(y) 0..1)."""
        w, h = size
        period = 2 * w
        # _scrolling_noise wraps vertically; built rotated, it wraps sideways
        noise = _scrolling_noise(h, period, (h // feature[1], period // feature[0]), 255)
        noise = noise.transpose(Image.Transpose.TRANSPOSE)
        lo = 255 * cut
        noise = noise.point([int(min(255, max(0, (v - lo) * gain))) for v in range(256)])
        col = Image.new("L", (1, h))
        col.putdata([int(255 * max(0.0, min(1.0, fade(y)))) for y in range(h)])
        return Image.composite(noise, Image.new("L", noise.size), col.resize(noise.size))

    def _clouds(self, size, cover: float, color, reach: float) -> None:
        """Puffy clouds drifting through the upper part of the sky (reach: share of the height); the far
        ones smaller, fainter and slower. cover 0..1 sets how many and how big."""
        w, h = size
        rnd, base = self._rnd, min(w, 1.5 * h)
        self._clouds_ = []
        for i in range(round(1 + cover * w / 14)):
            far = i % 2 == 0
            s = int(base * rnd.uniform(0.35, 0.6) * (0.65 if far else 1) * (0.8 + 0.5 * cover))
            shape = rnd.getstate()  # lit copy: same shape
            sprites = []
            for c in (color, LIT):
                rnd.setstate(shape)
                sprite = _puff(s, c, rnd)
                if far:  # see-through instead of darker: looks right on a day sky and on black alike
                    sprite.putalpha(sprite.getchannel("A").point(lambda v: v * 3 // 5))
                sprites.append(sprite)
            y = h * rnd.uniform(-0.15, reach - 0.25)
            self._clouds_.append([rnd.uniform(-s, w), y, rnd.uniform(1, 2) * (2 if far else 4), *sprites])
        self._clouds_.sort(key=lambda c: c[2])  # far (slow) ones behind

    def _new(self, size, y: float) -> list:
        w, h = size
        rnd, kind = self._rnd, self._look[0]
        if kind in ("rain", "storm"):  # x, y, vy, near (brighter, faster, longer)
            near = rnd.random() < 0.4
            return [rnd.uniform(-w * 0.3, w), y, h * rnd.uniform(1.7, 2.3) * (1.3 if near else 1), near]
        if kind == "snow":  # x, y, vy, phase, big
            big = rnd.random() < 0.25
            return [rnd.uniform(0, w), y, h * rnd.uniform(0.1, 0.2) * (1.6 if big else 1), rnd.uniform(0, 6.28), big]
        # leaves/blossoms: x, y, vy, phase, sprite, sway
        petals = kind == "blossoms"
        return [rnd.uniform(-w * 0.2 if petals else 0, w), y, h * rnd.uniform(0.1, 0.22) * (0.8 if petals else 1),
                rnd.uniform(0, 6.28), rnd.randrange(len(self._sprites) or 1), rnd.uniform(1.5, 4)]

    def _render(self, size, t: float, d: dict) -> Image.Image:
        w, h = size
        kind = self._look[0]
        rnd, dt = self._rnd, self.dt
        storm = kind == "storm"
        if storm:
            self._flash -= dt
            if self._flash < -0.3 and rnd.random() < self.intensity * 0.35 * dt:  # a strike every ~5 s
                self._flash = 0.3
                x, y, pts = rnd.uniform(w * 0.15, w * 0.85), h * 0.2, []
                while y < h * rnd.uniform(0.7, 1.1):
                    pts.append((x, y))
                    x, y = x + rnd.uniform(-3, 3), y + rnd.uniform(2, 5)
                self._bolt = [*pts, (x, y)]
        lit = storm and self._flash > 0 and int(self._flash * 30) % 3 != 1  # flickers
        out = self._bg(size, d).copy()
        if lit:
            out = out.point(lambda v: min(255, v + 36))
        d_ = ImageDraw.Draw(out)
        if self._stars():
            stars = random.Random(42)  # same layout every frame, only time makes them twinkle
            for _ in range(w * h // STAR_PX):
                x, y, p = stars.randrange(w), stars.randrange(max(1, h * 2 // 3)), stars.random()
                level = int(120 + 120 * (0.5 + 0.5 * math.sin(t * 2 + p * 6.28)))
                d_.point((x, y), fill=(level, level, level))
        for c in self._clouds_:
            c[0] += c[2] * dt
            if c[0] > w:
                c[0] = -c[3].width - rnd.uniform(0, w / 3)
            out.paste(c[4 if lit else 3], (round(c[0]), round(c[1])), c[4 if lit else 3])
        for strip, v, color in self._layers:
            off = int(t * v) % (strip.width // 2)
            out.paste(color, (0, 0, w, h), strip.crop((off, 0, off + w, h)))
        if lit:
            d_.line(self._bolt, fill=(255, 255, 220))
        if kind in ("rain", "storm"):
            slant = 0.35 if storm else 0.15
            for p in self._parts:
                p[1] += p[2] * dt
                p[0] += p[2] * slant * dt
                if p[1] >= h:
                    if p[3]:
                        self._splash.append([p[0], 0.1])
                    p[:] = self._new(size, rnd.uniform(-h * 0.3, 0))
                    continue
                n = 3 if p[3] else 2  # length in px
                d_.line((p[0] - slant * n, p[1] - n, p[0], p[1]), fill=(150, 190, 255) if p[3] else (60, 90, 170))
            for s in self._splash:
                s[1] -= dt
                d_.point(((s[0] - 1, h - 2), (s[0] + 1, h - 2)), fill=(110, 150, 220))
            self._splash = [s for s in self._splash if s[1] > 0]
        elif kind == "snow":
            for p in self._parts:
                p[1] += p[2] * dt
                if p[1] >= h:
                    p[:] = self._new(size, -2)
                x = (p[0] + 2 * math.sin(t * 0.9 + p[3])) % w
                if p[4]:
                    d_.point(((x, p[1]), (x + 1, p[1]), (x, p[1] + 1), (x + 1, p[1] + 1)), fill=(255, 255, 255))
                else:
                    d_.point((x, p[1]), fill=(170, 185, 215))
        elif kind in ("leaves", "blossoms"):
            drift = 3 if kind == "blossoms" else 1  # px/s sideways in the breeze
            for p in self._parts:
                p[1] += p[2] * dt
                p[0] += drift * dt
                if p[1] >= h or p[0] > w + 3:
                    p[:] = self._new(size, -3)
                x = p[0] + p[5] * math.sin(t * 1.1 + p[3])
                sprite = self._sprites[p[4]][int(t * 3 + p[3]) % 2]  # tumbling
                out.paste(sprite, (round(x), round(p[1])), sprite)
        return out
