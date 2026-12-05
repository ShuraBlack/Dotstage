"""Animated procedural effects: plasma, lava lamp, fire, matrix rain, Game of Life, starfield.

They work as full scenes and as backgrounds under other elements (w/h 0 = parent size). A Pi 3
has no time for per-pixel Python loops, so every effect is built from whole-image Pillow
operations: precomputed fields + palette cycling, 3x3 kernels for fire and Life, simulations
at half resolution that are smoothed up, and per-object loops only for a few dozen drops/stars.
"""

from __future__ import annotations

import math
import os
import random
from typing import Literal

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter
from pydantic import Field, PrivateAttr

from pyxel.nodes.base import Node

# color stops; plasma cycles through them, the other effects use them as a dark-to-bright ramp
PALETTES = {
    "rainbow": ["#ff0040", "#ff8c00", "#ffe600", "#00e05a", "#00b4ff", "#7a2cff"],
    "sunset": ["#12001f", "#6a0d83", "#ce2f7a", "#ff6f3c", "#ffc94b"],
    "ocean": ["#000a20", "#003f88", "#0096c7", "#48cae4", "#d0f4ff"],
    "neon": ["#0d0026", "#7000ff", "#ff00a0", "#00e5ff", "#00ff90"],
    "ember": ["#0a0000", "#7a0000", "#e02000", "#ff7a00", "#ffd040", "#fff8d0"],
    "aurora": ["#00121a", "#005f73", "#00b37a", "#7dff9a", "#b56cff"],
}
Palette = Literal[tuple(PALETTES)]  # type: ignore[valid-type]


def _rgb(c: str) -> tuple[int, int, int]:
    try:
        return ImageColor.getrgb(c)[:3]
    except ValueError:
        return (255, 0, 255)


def _hex(rgb) -> str:
    return "#" + "".join(f"{v:02x}" for v in rgb)


def ramp(stops: list[str], n: int = 256) -> list[int]:
    """Flat [r, g, b, ...] list of n colors interpolated through the stops (for putpalette)."""
    rgb = [_rgb(c) for c in stops]
    out: list[int] = []
    for i in range(n):
        t = i / max(1, n - 1) * (len(rgb) - 1)
        k = min(int(t), len(rgb) - 2) if len(rgb) > 1 else 0
        a, b = rgb[k], rgb[min(k + 1, len(rgb) - 1)]
        out += [round(x + (y - x) * (t - k)) for x, y in zip(a, b, strict=True)]
    return out


def _colorize(index: Image.Image, palette: list[int] | bytes) -> Image.Image:
    index.putpalette(palette)  # L -> P: the palette maps 0..255 to colors in C
    return index.convert("RGB")


def _noise(size: tuple[int, int]) -> Image.Image:
    return Image.frombytes("L", size, os.urandom(size[0] * size[1]))


class Effect(Node):
    """Base: fills (x, y, w, h) with an opaque animated image. Subclasses implement setup(size)
    (precompute, rebuilt when the size or a field changes) and render(size, t) -> RGB image."""

    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    update_hz: float = Field(25, ge=0)

    _t: float = PrivateAttr(0.0)
    _frame: int = PrivateAttr(-1)
    _drawn: int = PrivateAttr(-2)
    _size: tuple = PrivateAttr(())
    _out: Image.Image | None = PrivateAttr(None)

    def __setattr__(self, key, value):
        super().__setattr__(key, value)
        if not key.startswith("_"):
            self._size = ()  # a changed field rebuilds the precomputed state

    def update(self, now, ctx):
        frame = int(now * self.update_hz) if self.update_hz else 0
        if frame != self._frame:
            self._frame, self._t = frame, now
            self.mark_dirty()

    @property
    def dt(self) -> float:
        return 1 / self.update_hz if self.update_hz else 0.0

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def draw(self, img, draw, ctx):
        size = (max(1, self.w or img.width - self.x), max(1, self.h or img.height - self.y))
        if self._size != size:
            self.setup(size)
            self._size, self._out = size, None
        if self._out is None or self._drawn != self._frame:  # parent redraws reuse the frame
            self._drawn = self._frame
            self._out = self.render(size, self._t)
        img.paste(self._out, (self.x, self.y))

    def setup(self, size: tuple[int, int]) -> None:
        pass

    def render(self, size: tuple[int, int], t: float) -> Image.Image:
        return Image.new("RGB", size)


class Plasma(Effect):
    """Demo-scene plasma: three sine fields drift against each other, the palette cycles."""

    palette: Palette = "rainbow"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _fields: list = PrivateAttr(default_factory=list)
    _pal: bytes = PrivateAttr(b"")

    def setup(self, size):
        w, h = size
        big_w, big_h = 2 * w, 2 * h  # each frame shows a moving w x h window of these fields
        cx, cy = big_w / 2, big_h / 2
        fns = (
            lambda x, y: math.sin(math.hypot(x - cx, y - cy) / 5.5),
            lambda x, y: math.sin((x * 0.6 + y * 0.8) / 6.5),
            lambda x, y: math.sin(x / 8.0) * math.cos(y / 6.0),
        )
        self._fields = []
        for fn in fns:  # half resolution, smoothed up: 4x fewer sin() calls (matters on a Pi)
            sw, sh = big_w // 2 + 1, big_h // 2 + 1
            small = Image.new("L", (sw, sh))
            small.putdata([int(42.5 * (1 + fn(2 * x, 2 * y))) for y in range(sh) for x in range(sw)])
            self._fields.append(small.resize((2 * sw, 2 * sh), Image.Resampling.BILINEAR))
        stops = PALETTES[self.palette]
        self._pal = bytes(ramp([*stops, stops[0]]))  # cyclic, so the rotation has no seam

    def render(self, size, t):
        w, h = size
        t *= self.speed
        paths = ((0.37, 0.29, 0.0), (0.23, 0.31, 2.0), (0.17, 0.41, 4.0))
        crops = []
        for f, (a, b, p) in zip(self._fields, paths, strict=True):
            ox = int(w / 2 * (1 + math.sin(t * a + p)))
            oy = int(h / 2 * (1 + math.cos(t * b + p)))
            crops.append(f.crop((ox, oy, ox + w, oy + h)))
        index = ImageChops.add(ImageChops.add(crops[0], crops[1]), crops[2])
        shift = 3 * (int(t * 40) % 256)
        return _colorize(index, self._pal[shift:] + self._pal[:shift])


class LavaLamp(Effect):
    """Soft metaballs that rise, merge and sink again, lit from below."""

    palette: Palette = "sunset"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    blobs: int = Field(6, ge=1, le=12)

    _balls: list = PrivateAttr(default_factory=list)
    _sprites: dict = PrivateAttr(default_factory=dict)
    _base: Image.Image | None = PrivateAttr(None)
    _lut: list = PrivateAttr(default_factory=list)
    _pal: list = PrivateAttr(default_factory=list)

    def _sprite(self, rx: int, ry: int) -> Image.Image:
        """Additive falloff (1 - r^2)^2, 0 outside the radius; cached per size."""
        if (rx, ry) not in self._sprites:
            g = Image.radial_gradient("L").point(
                lambda v: int(230 * max(0.0, 1 - (v / 128) ** 2) ** 2))
            self._sprites[(rx, ry)] = g.resize((2 * rx, 2 * ry), Image.Resampling.BILINEAR)
        return self._sprites[(rx, ry)]

    def setup(self, size):
        sw, sh = max(4, size[0] // 2), max(4, size[1] // 2)  # field at half resolution
        unit = 1.5 * min(sw, sh) ** 0.85  # big lamps get relatively smaller blobs
        rnd = random.Random(7)
        self._balls = [
            (max(2, int(unit * rnd.uniform(0.3, 0.45))), (i + 0.5) / self.blobs + rnd.uniform(-0.08, 0.08),
             rnd.uniform(9, 16), rnd.uniform(0, 6.28))
            for i in range(self.blobs)
        ]
        self._sprites = {}
        # heat from below: the bottom of the lamp glows and blobs merge there
        heat = Image.linear_gradient("L").resize((sw, sh)).point(lambda v: v * 50 // 255)
        self._base = heat
        threshold = 96
        lut = []
        for v in range(256):
            if v < threshold - 10:
                lut.append(int(63 * (v / (threshold - 10)) ** 2))
            elif v < threshold + 6:
                lut.append(64 + (v - threshold + 10) * 3)
            else:
                lut.append(min(255, 112 + (v - threshold - 6) * 143 // (255 - threshold - 6)))
        self._lut = lut
        stops = PALETTES[self.palette]
        bg = [_rgb(stops[0]), _rgb(stops[1])]
        glow = _hex((a * 2 + b) // 3 for a, b in zip(*bg, strict=True))
        self._pal = ramp([stops[0], glow], 64) + ramp(stops[1:], 192)

    def render(self, size, t):
        sw, sh = self._base.size
        t *= self.speed
        pad = max(rx for rx, *_ in self._balls) + 2
        field = Image.new("L", (sw + 2 * pad, sh + 2 * pad))
        field.paste(self._base, (pad, pad))
        parts = [(sw * 0.5, sh + 1, sw // 2 + 2, max(2, sh // 4)),  # wax pool at the bottom
                 (sw * 0.5, -1, sw // 3 + 1, max(2, sh // 6))]  # and a little at the top
        for r, xf, period, phase in self._balls:
            y = sh * (0.5 - 0.62 * math.sin(t * 6.28 / period + phase))
            x = sw * xf + sw * 0.07 * math.sin(t * 0.5 + phase * 3)
            rr = r * (1 + 0.12 * math.sin(t * 0.8 + phase))
            parts.append((x, y, int(rr), int(rr * 1.15)))  # a bit taller than wide, like wax
        for x, y, rx, ry in parts:
            sprite = self._sprite(rx, ry)
            box = (int(x) - rx + pad, int(y) - ry + pad)
            box = (min(max(box[0], 0), field.width - 2 * rx), min(max(box[1], 0), field.height - 2 * ry))
            region = field.crop((*box, box[0] + 2 * rx, box[1] + 2 * ry))
            field.paste(ImageChops.add(region, sprite), box)
        field = field.crop((pad, pad, pad + sw, pad + sh)).resize(size, Image.Resampling.BILINEAR)
        return _colorize(field.point(self._lut), self._pal)


def _scrolling_noise(w: int, h: int, cells: tuple[int, int], amp: int) -> Image.Image:
    """Smooth noise 0..amp, w x h, stacked twice so any h-high window wraps without a seam."""
    small = _noise((max(2, cells[0]), max(3, cells[1])))
    small.paste(small.crop((0, 0, small.width, 1)), (0, small.height - 1))  # last row = first
    tile = small.point(lambda v: v * amp // 255).resize((w, h), Image.Resampling.BICUBIC)
    out = Image.new("L", (w, 2 * h))
    out.paste(tile, (0, 0))
    out.paste(tile, (0, h))
    return out


class Fire(Effect):
    """Flames: a heat gradient from below, carved into tongues by two layers of tall noise that
    scroll upward at different speeds (like a shader fire, but in whole-image operations)."""

    palette: Palette = "ember"
    intensity: float = Field(0.75, ge=0.1, le=1, description="how high the flames reach")
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _base: Image.Image | None = PrivateAttr(None)
    _mask: Image.Image | None = PrivateAttr(None)
    _layers: list = PrivateAttr(default_factory=list)
    _pal: list = PrivateAttr(default_factory=list)

    def setup(self, size):
        w, h = size
        top = h * (1 - (0.35 + 0.6 * self.intensity))
        col = Image.new("L", (1, h))
        col.putdata([int(255 * ((y - top) / (h - top)) ** 0.8) if y > top else 0 for y in range(h)])
        self._base = col.resize(size)
        # less noise near the bottom: the fire keeps a solid, bright bed
        col.putdata([int(255 * (1 - 0.55 * (y / max(1, h - 1)) ** 3)) for y in range(h)])
        self._mask = col.resize(size)
        self._layers = [  # (noise, pixels per second as a share of the height)
            (_scrolling_noise(w, 2 * h, (w // 6, 2 * h // 10), 235), 1.3),
            (_scrolling_noise(w, h, (w // 4, h // 5), 120), 2.2),
        ]
        self._pal = ramp(["#000000", *PALETTES[self.palette][1:]])

    def render(self, size, t):
        w, h = size
        crops = []
        for noise, v in self._layers:
            period = noise.height // 2
            o = (period - int(t * self.speed * v * h) % period) % period
            crops.append(noise.crop((0, o, w, o + h)))
        cool = ImageChops.multiply(ImageChops.add(*crops), self._mask)
        return _colorize(ImageChops.subtract(self._base, cool), self._pal)


def _glyphs() -> list[Image.Image]:
    """3x5 pseudo-katakana: random strokes, every glyph has a vertical spine and a crossbar."""
    rnd = random.Random(3)
    out = []
    while len(out) < 32:
        bits = [[rnd.random() < 0.3 for _ in range(3)] for _ in range(5)]
        col = rnd.choice((0, 1, 2))
        for r in range(rnd.choice((0, 1)), 5):
            bits[r][col] = True
        bits[rnd.choice((0, 2))] = [True, True, True]
        if not 6 <= sum(map(sum, bits)) <= 9:
            continue
        g = Image.new("L", (3, 5))
        g.putdata([255 if b else 0 for row in bits for b in row])
        out.append(g)
    return out


GLYPHS = _glyphs()


class MatrixRain(Effect):
    """Falling glyph trails with bright heads; the trails fade out behind them."""

    color: str = "#00ff46"
    head_color: str = "#d8ffe0"
    density: float = Field(0.4, ge=0.05, le=1, description="how many drops fall at once")
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    trail: float = Field(0.4, ge=0, le=1, description="how long trails keep glowing")

    _buf: Image.Image | None = PrivateAttr(None)
    _drops: list = PrivateAttr(default_factory=list)
    _fade: list = PrivateAttr(default_factory=list)
    _shades: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        self._buf = Image.new("RGB", size)
        self._drops = []
        keep = math.exp(-self.dt / (0.15 + 0.8 * self.trail)) if self.dt else 0.0
        self._fade = [int(v * keep) for v in range(256)] * 3
        r, g, b = _rgb(self.color)
        self._shades = [(int(r * k), int(g * k), int(b * k)) for k in (1.0, 0.8, 0.6)]
        rows = size[1] // 6 + 1
        self._drops = [[c, self._rnd.uniform(-rows, rows), self._rnd.uniform(6, 13)]
                       for c in range((size[0] + 1) // 4) if self._rnd.random() < self.density * 0.8]

    def render(self, size, t):
        w, h = size
        cols, rows = (w + 1) // 4, h // 6 + 1
        rnd = self._rnd
        buf = self._buf.point(self._fade)
        head = _rgb(self.head_color)
        if rnd.random() < 0.6:  # flicker: a random glyph in the trails changes shape
            x, y = rnd.randrange(cols) * 4, rnd.randrange(rows) * 6
            if buf.getpixel((x + 1, min(y + 2, h - 1)))[1] > 40:
                buf.paste((0, 0, 0), (x, y, x + 3, y + 5))
                buf.paste(self._shades[2], (x, y), rnd.choice(GLYPHS))
        for d in self._drops:
            col, y, v = d
            ny = y + v * self.speed * self.dt
            for row in range(int(y), int(ny) + 1):  # cells the head passed become trail
                buf.paste(rnd.choice(self._shades), (col * 4, row * 6), rnd.choice(GLYPHS))
            buf.paste(head, (col * 4, int(ny) * 6), rnd.choice(GLYPHS))
            d[1] = ny
        self._drops = [d for d in self._drops if d[1] < rows + 1]
        spawn = self.density * cols * self.speed * self.dt * 0.9
        while rnd.random() < spawn:
            busy = {d[0] for d in self._drops if d[1] < 3}
            free = [c for c in range(cols) if c not in busy]
            if free:
                self._drops.append([rnd.choice(free), -1.0, rnd.uniform(6, 13)])
            spawn -= 1
        self._buf = buf
        return buf


LIFE_KERNEL = ImageFilter.Kernel((3, 3), [2, 2, 2, 2, 1, 2, 2, 2, 2], scale=1)  # 2*neighbors + self
LIFE_RULE = [255 if v in (5, 6, 7) else 0 for v in range(256)]  # alive: 2-3 neighbors, born: 3


class Life(Effect):
    """Conway's Game of Life on a wrapping grid. Cells change color as they age, dead cells
    leave fading trails, and a stuck or empty board is seeded anew."""

    palette: Palette = "neon"
    cell: int = Field(2, ge=1, le=8, description="pixels per cell")
    density: float = Field(0.35, ge=0.05, le=0.9, description="share of living cells when seeding")
    trail: float = Field(0.6, ge=0, le=1, description="how long dead cells keep glowing")
    update_hz: float = Field(10, ge=0)

    _cells: Image.Image | None = PrivateAttr(None)  # 0 / 255
    _age: Image.Image | None = PrivateAttr(None)
    _glow: Image.Image | None = PrivateAttr(None)
    _seen: list = PrivateAttr(default_factory=list)
    _same: int = PrivateAttr(0)
    _population: int = PrivateAttr(-1)
    _pal: list = PrivateAttr(default_factory=list)
    _reseeds: int = PrivateAttr(0)

    def setup(self, size):
        gw, gh = max(3, size[0] // self.cell), max(3, size[1] // self.cell)
        self._age = Image.new("L", (gw, gh))
        self._glow = Image.new("L", (gw, gh))
        self.seed()
        stops = PALETTES[self.palette]
        dim = _hex(v // 3 for v in _rgb(stops[2]))
        # 0..127: trail of dead cells, 128..255: living cells from young to old
        self._pal = ramp(["#000000", dim, stops[1]], 128) + ramp([stops[-1], stops[3], stops[2], stops[1]], 128)

    def seed(self) -> None:
        gw, gh = self._age.size
        limit = int(256 * self.density)
        self._cells = _noise((gw, gh)).point(lambda v: 255 if v < limit else 0)
        self._age = Image.new("L", (gw, gh))
        self._seen, self._same, self._population = [], 0, -1

    def step(self) -> None:
        cells = self._cells
        gw, gh = cells.size
        ones = cells.point(lambda v: v // 255)
        pad = Image.new("L", (gw + 2, gh + 2))
        for dx in (-gw, 0, gw):  # wrap around: the board is a torus
            for dy in (-gh, 0, gh):
                pad.paste(ones, (1 + dx, 1 + dy))
        cells = pad.filter(LIFE_KERNEL).crop((1, 1, gw + 1, gh + 1)).point(LIFE_RULE)
        self._age = ImageChops.multiply(ImageChops.add(self._age, Image.new("L", (gw, gh), 20)), cells)
        self._cells = cells
        population = cells.histogram()[255]
        key = cells.tobytes()
        self._same = self._same + 1 if population == self._population else 0
        self._population = population
        # stuck = repeats a recent state (still lifes, oscillators), a constant population
        # for long (gliders on an empty board) or (almost) dead
        if key in self._seen or self._same > 60 or population < max(3, gw * gh // 33):
            self._reseeds += 1
            self.seed()
        else:
            self._seen = [*self._seen[-47:], key]

    def render(self, size, t):
        self.step()
        decay = int(6 + 120 * (1 - self.trail) ** 2)
        self._glow = ImageChops.lighter(ImageChops.subtract(self._glow, Image.new("L", self._glow.size, decay)),
                                        self._cells)
        alive = ImageChops.multiply(self._age.point(lambda v: 128 + min(v, 255) // 2), self._cells)
        index = ImageChops.lighter(self._glow.point(lambda v: v * 70 // 255), alive)
        rgb = _colorize(index, self._pal)
        gw, gh = rgb.size
        big = rgb.resize((gw * self.cell, gh * self.cell), Image.Resampling.NEAREST)
        if big.size == size:
            return big
        out = Image.new("RGB", size)
        out.paste(big, ((size[0] - big.width) // 2, (size[1] - big.height) // 2))
        return out


TINTS = ((1, 1, 1), (1, 1, 1), (0.7, 0.82, 1), (1, 0.88, 0.65))  # white, blue and warm stars


class Starfield(Effect):
    """Flying through stars; at high speed they stretch into warp streaks."""

    color: str = "#ffffff"
    speed: float = Field(1, gt=0, le=10, description="1 = cruise, 5+ = warp")
    stars: int = Field(110, ge=5, le=300)

    _stars: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def _new(self, far: bool) -> list[float]:
        rnd = self._rnd
        z = rnd.uniform(0.6, 1.0) if far else rnd.uniform(0.05, 1.0)
        return [rnd.uniform(-1, 1), rnd.uniform(-1, 1), z, rnd.choice(TINTS)]

    def setup(self, size):
        self._stars = [self._new(False) for _ in range(self.stars)]

    def render(self, size, t):
        w, h = size
        out = Image.new("RGB", size)
        d = ImageDraw.Draw(out)
        cx, cy, f = w / 2, h / 2, max(w, h) * 0.55
        move = 0.25 * self.speed * self.dt
        tail = move * 3  # streaks: what the star covered in the last 3 frames
        r, g, b = _rgb(self.color)
        for s in self._stars:
            s[2] -= move
            x, y, z, (tr, tg, tb) = s
            sx, sy = cx + x / z * f if z > 0 else -1, cy + y / z * f if z > 0 else -1
            if z <= 0.01 or not (-2 <= sx < w + 2 and -2 <= sy < h + 2):
                s[:] = self._new(True)
                continue
            k = min(1.0, 0.15 + 1.1 * (1 - z) ** 1.3)
            c = (int(r * k * tr), int(g * k * tg), int(b * k * tb))
            z2 = z + tail
            d.line((cx + x / z2 * f, cy + y / z2 * f, sx, sy), fill=c)
            if z < 0.25:  # close stars are bigger
                d.rectangle((sx, sy, sx + 1, sy + 1), fill=c)
        return out


def setup(api) -> None:
    for name, cls in (("plasma", Plasma), ("lava_lamp", LavaLamp), ("fire", Fire),
                      ("matrix_rain", MatrixRain), ("life", Life), ("starfield", Starfield)):
        api.register_node(name)(cls)
