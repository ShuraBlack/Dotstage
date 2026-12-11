"""Animated procedural effects: plasma, lava lamp, fire, matrix rain, Game of Life, starfield,
fireworks, aurora, ripples, tunnel, sparkle, equalizer, a bouncing logo; in fx_alife: a boids swarm,
other cellular automata and reaction-diffusion; in fx_lines: a 3D wireframe, parametric curves and a
sorting visualizer; in fx_shapes: an hourglass and metaballs.

They work as full scenes and as backgrounds under other elements (w/h 0 = parent size). A Pi 3
has no time for per-pixel Python loops, so every effect is built from whole-image Pillow
operations: precomputed fields + palette cycling, 3x3 kernels for fire and Life, simulations
at half resolution that are smoothed up, and per-object loops only for a few dozen drops/stars.
"""

from __future__ import annotations

import math
import random
from typing import Literal

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageOps
from pydantic import Field, PrivateAttr

from dotstage.nodes.base import Node
from dotstage.nodes.sky import _noise, _scrolling_noise  # shared with the sky's fog

# color stops; plasma cycles through them, the other effects use them as a dark-to-bright ramp
PALETTES = {
    "rainbow": ["#ff0040", "#ff8c00", "#ffe600", "#00e05a", "#00b4ff", "#7a2cff"],
    "sunset": ["#12001f", "#6a0d83", "#ce2f7a", "#ff6f3c", "#ffc94b"],
    "ocean": ["#000a20", "#003f88", "#0096c7", "#48cae4", "#d0f4ff"],
    "neon": ["#0d0026", "#7000ff", "#ff00a0", "#00e5ff", "#00ff90"],
    "ember": ["#0a0000", "#7a0000", "#e02000", "#ff7a00", "#ffd040", "#fff8d0"],
    "aurora": ["#00121a", "#005f73", "#00b37a", "#7dff9a", "#b56cff"],
    "vu": ["#00c853", "#76ff03", "#ffd600", "#ff6d00", "#ff1744"],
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


class Effect(Node):
    """Base: fills (x, y, w, h) with an opaque animated image. Subclasses implement setup(size)
    (precompute, rebuilt when the size or a field changes) and render(size, t) -> RGB image."""

    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    update_hz: float = Field(20, ge=0)  # an effect frame costs real CPU on a Pi; 20 still looks smooth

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


BURST = ((255, 70, 70), (255, 200, 60), (90, 255, 120), (80, 220, 255), (170, 110, 255), (255, 120, 220),
         (255, 255, 255))


class Fireworks(Effect):
    """Rockets rise and burst into falling sparks that fade out."""

    rate: float = Field(1.2, gt=0, le=5, description="rockets per second")
    trail: float = Field(0.5, ge=0, le=1, description="how long sparks keep glowing")

    _buf: Image.Image | None = PrivateAttr(None)
    _fade: list = PrivateAttr(default_factory=list)
    _rockets: list = PrivateAttr(default_factory=list)
    _sparks: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def _launch(self, w: int, h: int) -> None:
        rnd = self._rnd  # x, y, vy, burst height, color
        self._rockets.append([rnd.uniform(w * 0.15, w * 0.85), h - 1.0, -h * rnd.uniform(1.15, 1.45),
                              rnd.uniform(h * 0.12, h * 0.45), rnd.choice(BURST)])

    def setup(self, size):
        self._buf = Image.new("RGB", size)
        keep = math.exp(-self.dt / (0.08 + 0.5 * self.trail)) if self.dt else 0.0
        self._fade = [int(v * keep) for v in range(256)] * 3
        self._rockets, self._sparks = [], []
        self._launch(*size)  # something to see right away

    def render(self, size, t):
        w, h = size
        rnd, dt, g = self._rnd, self.dt, h * 0.9  # gravity in px/s²
        buf = self._buf.point(self._fade)
        d = ImageDraw.Draw(buf)
        if rnd.random() < self.rate * dt:
            self._launch(w, h)
        rockets = []
        for r in self._rockets:
            r[1] += r[2] * dt
            r[2] += g * dt
            if r[1] > r[3] and r[2] < -h * 0.15:
                d.point((r[0], r[1]), fill=(255, 220, 170))
                rockets.append(r)
                continue
            n = rnd.randint(22, 38)  # burst: sparks in a ring with some spread
            for k in range(n):
                a, v = 2 * math.pi * k / n + rnd.uniform(-0.1, 0.1), h * rnd.uniform(0.35, 0.6)
                self._sparks.append([r[0], r[1], v * math.cos(a), v * math.sin(a), rnd.uniform(0.9, 1.6),
                                     r[4] if rnd.random() < 0.85 else (255, 255, 255)])
        self._rockets = rockets
        drag = math.exp(-1.6 * dt)
        sparks = []
        for s in self._sparks[-400:]:
            s[2] *= drag
            s[3] = s[3] * drag + g * 0.35 * dt
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] -= dt
            if s[4] > 0 and 0 <= s[0] < w and s[1] < h:
                k = min(1.0, s[4] / 0.5)  # fade out over the last half second
                d.point((s[0], s[1]), fill=tuple(int(c * k) for c in s[5]))
                sparks.append(s)
        self._sparks = sparks
        self._buf = buf
        return buf


class Aurora(Effect):
    """Northern lights: glowing curtains that sway and ripple over a starry sky."""

    palette: Palette = "aurora"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _sky: Image.Image | None = PrivateAttr(None)
    _pal: list = PrivateAttr(default_factory=list)

    def setup(self, size):
        w, h = size
        self._sky = Image.new("RGB", size)
        rnd = random.Random(7)  # fixed: the same sky every time
        for _ in range(w * h // 70):
            v = rnd.randint(35, 110)
            self._sky.putpixel((rnd.randrange(w), rnd.randrange(h)), (v, v, v + 15))
        self._pal = ramp(["#000000", *PALETTES[self.palette][1:]])

    def render(self, size, t):
        w, h = size
        t *= self.speed
        lum = Image.new("L", size)
        d = ImageDraw.Draw(lum)
        for x in range(w):
            u = x / w
            top = h * (0.16 + 0.12 * math.sin(u * 5.0 + t * 0.7) + 0.05 * math.sin(u * 13 - t * 1.3))
            length = h * (0.34 + 0.14 * math.sin(u * 3.1 - t * 0.5))
            v = 255 * max(0.1, 0.55 + 0.45 * math.sin(u * 9 + t * 1.7) * math.sin(u * 4.3 - t * 0.9))
            # curtain: faint at the top, bright at the lower edge
            for a, b, k in ((0, 0.5, 0.3), (0.5, 0.85, 0.6), (0.85, 1, 1)):
                d.line((x, top + length * a, x, top + length * b), fill=int(v * k))
        lum = lum.filter(ImageFilter.GaussianBlur(1.2))
        return ImageChops.lighter(self._sky, _colorize(lum, self._pal))


class Ripples(Effect):
    """Raindrops on water: rings spread out and fade."""

    palette: Palette = "ocean"
    rate: float = Field(3, gt=0, le=10, description="drops per second")

    _rings: list = PrivateAttr(default_factory=list)
    _pal: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        self._pal = ramp(PALETTES[self.palette])
        self._rings = [[size[0] / 2, size[1] / 2, 0.0]]  # x, y, age

    def render(self, size, t):
        w, h = size
        rnd, dt = self._rnd, self.dt
        if rnd.random() < self.rate * dt:
            self._rings.append([rnd.uniform(0, w), rnd.uniform(0, h), 0.0])
        life, speed = 2.2, max(w, h) * 0.32
        lum = Image.new("L", size, 30)  # calm water
        d = ImageDraw.Draw(lum)
        for ring in self._rings:
            ring[2] += dt
            x, y, age = ring
            k = 1 - age / life
            if age < 0.15:
                d.point((x, y), fill=255)  # the splash
            for offset, gain in ((0, 1.0), (-3.5, 0.5)):  # leading wave and a smaller one behind it
                r = age * speed + offset
                if r > 0.5:
                    d.ellipse((x - r, y - r, x + r, y + r), outline=int(30 + 210 * k * gain))
        self._rings = [r for r in self._rings if r[2] < life]
        return _colorize(lum.filter(ImageFilter.GaussianBlur(0.6)), self._pal)


class Tunnel(Effect):
    """Flight through a striped, twisting tunnel (demo-scene classic)."""

    palette: Palette = "neon"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    twist: float = Field(1, ge=0, le=4, description="how much the walls spiral")

    _index: Image.Image | None = PrivateAttr(None)
    _shade: Image.Image | None = PrivateAttr(None)
    _pal: bytes = PrivateAttr(b"")

    def setup(self, size):
        w, h = size
        cx, cy, span = (w - 1) / 2, (h - 1) / 2, max(w, h)
        idx, shade = [], []
        for y in range(h):
            for x in range(w):
                r = math.hypot(x - cx, y - cy) + 0.5
                depth = span * 24 / r
                idx.append(int(depth) & 255)
                # walls: 8 light/dark segments per turn (a whole number, so no seam), twisting with depth
                segment = math.floor(math.atan2(y - cy, x - cx) / (2 * math.pi) * 8 + depth / 64 * self.twist)
                light = 255 if segment % 2 else 150
                shade.append(min(255, int(2.2 * r / span * light)))  # the far end is dark
        self._index = Image.new("L", size)
        self._index.putdata(idx)
        self._shade = Image.new("L", size)
        self._shade.putdata(shade)
        self._shade = Image.merge("RGB", (self._shade,) * 3)
        stops = PALETTES[self.palette]
        pal = ramp([*stops, stops[0]])
        # bands: every other 16 steps darker, so the walls show rings moving towards you
        self._pal = bytes(v if (i // 3 // 16) % 2 else v * 2 // 7 for i, v in enumerate(pal))

    def render(self, size, t):
        shift = 3 * (int(-t * self.speed * 90) % 256)
        rgb = _colorize(self._index.copy(), self._pal[shift:] + self._pal[:shift])
        return ImageChops.multiply(rgb, self._shade)


class Sparkle(Effect):
    """Glitter: pixels flash up and fade out, like starlight or snow in the sun."""

    color: str = "#9fd8ff"
    density: float = Field(0.4, ge=0.05, le=1, description="how many pixels sparkle")
    trail: float = Field(0.5, ge=0, le=1, description="how long sparkles keep glowing")

    _buf: Image.Image | None = PrivateAttr(None)
    _fade: list = PrivateAttr(default_factory=list)
    _pal: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        self._buf = Image.new("L", size)
        keep = math.exp(-self.dt / (0.1 + 0.6 * self.trail)) if self.dt else 0.0
        self._fade = [int(v * keep) for v in range(256)]
        self._pal = ramp(["#000000", self.color, "#ffffff"])

    def render(self, size, t):
        w, h = size
        rnd = self._rnd
        buf = self._buf.point(self._fade)
        expected = self.density * w * h * self.dt * 0.1
        for _ in range(int(expected) + (rnd.random() < expected % 1)):
            x, y, v = rnd.randrange(w), rnd.randrange(h), rnd.randint(150, 255)
            buf.putpixel((x, y), v)
            if v > 235:  # the brightest get a small cross
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        buf.putpixel((nx, ny), max(buf.getpixel((nx, ny)), v // 3))
        self._buf = buf
        return _colorize(buf.copy(), self._pal)


class Equalizer(Effect):
    """Spectrum bars that dance like a music visualizer (random, not real audio)."""

    palette: Palette = "vu"
    bars: int = Field(16, ge=2, le=64)
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _levels: list = PrivateAttr(default_factory=list)
    _targets: list = PrivateAttr(default_factory=list)
    _peaks: list = PrivateAttr(default_factory=list)
    _grad: Image.Image | None = PrivateAttr(None)
    _rows: Image.Image | None = PrivateAttr(None)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        w, h = size
        column = Image.new("L", (1, h))
        column.putdata([int(255 * (h - 1 - y) / max(1, h - 1)) for y in range(h)])  # bottom 0, top 255
        self._grad = _colorize(column, ramp(PALETTES[self.palette])).resize(size)
        # LED segments: every third row stays dark on bigger displays
        self._rows = Image.new("L", size, 255)
        if h >= 24:
            d = ImageDraw.Draw(self._rows)
            for y in range(h - 3, -1, -3):
                d.line((0, y, w, y), fill=0)
        self._levels = [0.0] * self.bars
        self._targets = [0.0] * self.bars
        self._peaks = [0.0] * self.bars

    def render(self, size, t):
        w, h = size
        rnd, dt, n = self._rnd, self.dt * self.speed, self.bars
        bw = w / n
        mask = Image.new("L", size)
        d = ImageDraw.Draw(mask)
        for i in range(n):
            if rnd.random() < 7 * dt:  # new beat for this band; low bands are louder
                self._targets[i] = rnd.random() ** 1.4 * (1 - 0.45 * i / n)
            level = self._levels[i] + (self._targets[i] - self._levels[i]) * min(1.0, 14 * dt)
            self._levels[i] = level
            self._peaks[i] = max(level, self._peaks[i] - 0.45 * dt)
            x0 = int(i * bw)
            x1 = max(x0, int((i + 1) * bw) - 1 - (bw >= 3))  # 1 px gap between wide bars
            top = h - 1 - int(level * (h - 1))
            d.rectangle((x0, top, x1, h - 1), fill=255)
            py = h - 1 - int(self._peaks[i] * (h - 1))
            d.line((x0, py, x1, py), fill=255)
        out = Image.new("RGB", size)
        out.paste(self._grad, (0, 0), ImageChops.multiply(mask, self._rows))
        return out


def fall(grid: bytearray, free: set, gw: int, gh: int, rnd: random.Random) -> int:
    """One tick of falling sand on a gw x gh byte grid (0 = empty, anything else blocks): every grain
    in free (grid indices, updated in place) moves down, else diagonally down. Returns how many settled."""
    settled = 0
    for i in sorted(free, reverse=True):  # bottom first: a grain below has already moved
        below = i + gw
        if below >= gw * gh:
            target = None
        elif not grid[below]:
            target = below
        else:
            target = None
            col = i % gw
            for dx in (-1, 1) if rnd.random() < 0.5 else (1, -1):
                if 0 <= col + dx < gw and not grid[below + dx] and not grid[i + dx]:
                    target = below + dx
                    break
        if target is not None:
            grid[target], grid[i] = grid[i], 0
            free.discard(i)
            free.add(target)
        elif below >= gw * gh or below not in free:  # resting on the floor or the pile: settle
            free.discard(i)
            settled += 1
    return settled


class Sand(Effect):
    """Falling sand: grains rain from a wandering spout in slowly shifting colors and pile up in
    layers; when the pile reaches the top, the floor opens, the sand drains away and it starts over.
    Only the falling grains are simulated (a few dozen); the pile is a byte grid."""

    palette: Palette = "rainbow"
    speed: float = Field(1, gt=0, le=5, description="1 = normal: a full pile in about a minute")
    grain: int = Field(1, ge=1, le=4, description="pixels per grain")
    update_hz: float = Field(30, ge=0)

    _grid: bytearray = PrivateAttr(default_factory=bytearray)  # 0 = empty, else palette index
    _dims: tuple = PrivateAttr((1, 1))
    _free: list = PrivateAttr(default_factory=list)  # grid indices of falling grains
    _settled: int = PrivateAttr(0)
    _draining: bool = PrivateAttr(False)
    _spout: list = PrivateAttr(default_factory=list)
    _hue: float = PrivateAttr(0.0)
    _pal: list = PrivateAttr(default_factory=list)
    _restarts: int = PrivateAttr(0)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        gw, gh = max(4, size[0] // self.grain), max(4, size[1] // self.grain)
        self._dims = (gw, gh)
        stops = [c for c in PALETTES[self.palette] if sum(_rgb(c)) >= 200] or ["#ffd040", "#ff7a00"]  # no dark grains
        self._pal = [0, 0, 0, *ramp([*stops, stops[0]], 255)]
        self.restart()

    def restart(self) -> None:
        gw, gh = self._dims
        self._grid = bytearray(gw * gh)
        self._free, self._settled, self._draining = [], 0, False
        self._spout = [self._rnd.uniform(1, gw - 2)] * 2  # x, where it glides to
        self._hue = self._rnd.uniform(0, 254)

    def step(self) -> None:
        (gw, gh), grid, rnd = self._dims, self._grid, self._rnd
        if self._draining:  # every column sinks out through the floor at its own pace
            for x in range(gw):
                if rnd.random() < 0.55:
                    grid[x::gw] = b"\0" + grid[x::gw][:-1]
            if not any(grid):
                self._restarts += 1
                self.restart()
            return
        # the spout glides from one low spot to the next, so the pile grows in dunes and colored layers
        x, target = self._spout
        if abs(target - x) < 1:
            target = max((rnd.randrange(1, gw - 1) for _ in range(3)), key=lambda c: grid[c::gw].count(0))
        x += max(-0.15, min(0.15, (target - x) * 0.05)) * self.speed
        self._spout = [x, target]
        per_tick = gw * gh / 45 * self.speed * self.dt  # ~45 s to fill the area
        self._hue = (self._hue + 254 * per_tick / (gw * gh * 0.7)) % 254
        free = set(self._free)
        for _ in range(int(per_tick) + (rnd.random() < per_tick % 1)):
            i = min(gw - 1, max(0, int(x + rnd.uniform(-1.5, 1.5))))
            if not grid[i]:
                grid[i] = 1 + int(self._hue + rnd.uniform(-5, 5)) % 254
                free.add(i)
        self._settled += fall(grid, free, gw, gh, rnd)
        self._free = list(free)
        # (nearly) full: most of the area, or the pile reaches the top across a good part of the width
        if self._settled > gw * gh * 0.75 or grid[gw:2 * gw].count(0) < gw * 0.6:
            self._draining = True

    def render(self, size, t):
        self.step()
        index = Image.frombytes("L", self._dims, bytes(self._grid))
        rgb = _colorize(index, self._pal)
        if self.grain > 1:
            rgb = rgb.resize((rgb.width * self.grain, rgb.height * self.grain), Image.Resampling.NEAREST)
        if rgb.size == size:
            return rgb
        out = Image.new("RGB", size)
        out.paste(rgb, ((size[0] - rgb.width) // 2, size[1] - rgb.height))
        return out


# pixel fish facing right: b body, s stripe/belly, t tail and fins, e eye
FISH_SHAPES = (
    ("...bb...", "t.bsbbb.", "ttbsbbeb", "t.bsbbb.", "...bb..."),  # clownfish-like, with a stripe
    ("..bbb...", "t.bbbbb.", "ttbbbbeb", "t.ssssb.", "..ttt..."),  # round, light belly
    ("..bb..", "t.bbbe", "tbssbb", "..tt.."),  # small
    (".bbbbb.", "tbbbbeb", ".sssss."),  # slim
)
FISH_COLORS = (  # body, stripe/belly, tail
    ("#ff6a00", "#ffffff", "#ff3d00"), ("#ffd400", "#fff3a0", "#ff9d00"), ("#2f7bff", "#ffe14a", "#ffd000"),
    ("#ff2d55", "#ff9ab0", "#c8102e"), ("#00e0c6", "#ff3b3b", "#00a3ff"), ("#c86bff", "#ffd1ff", "#8a2be2"),
)


def _fish_sprite(shape: tuple[str, ...], colors: tuple[str, str, str]) -> Image.Image:
    cmap = {"b": colors[0], "s": colors[1], "t": colors[2], "e": "#000000"}
    img = Image.new("RGBA", (len(shape[0]), len(shape)))
    for y, row in enumerate(shape):
        for x, ch in enumerate(row):
            if ch in cmap:
                img.putpixel((x, y), (*_rgb(cmap[ch]), 255))
    return img


class Aquarium(Effect):
    """A small aquarium: pixel fish swim and turn around, bubbles rise, seaweed sways over a sand
    bottom in dark water."""

    water: str = Field("#0a3d62", description="color at the surface; it gets darker towards the bottom")
    fish: int = Field(5, ge=0, le=12, description="number of fish")
    bubbles: float = Field(1, ge=0, le=5, description="1 = normal")
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    update_hz: float = Field(20, ge=0)

    _bg: Image.Image | None = PrivateAttr(None)
    _fishes: list = PrivateAttr(default_factory=list)
    _bubbles: list = PrivateAttr(default_factory=list)
    _weeds: list = PrivateAttr(default_factory=list)
    _floor: int = PrivateAttr(0)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        w, h = size
        rnd = random.Random(5)  # fixed: the same tank every time, only the fish differ
        sand_h = max(3, h // 10)
        self._floor = h - sand_h
        r, g, b = _rgb(self.water)
        col = Image.new("RGB", (1, h))
        col.putdata([(int(r * k), int(g * k), int(b * k)) for y in range(h) for k in [1 - 0.8 * y / h]])
        bg = col.resize(size)
        d = ImageDraw.Draw(bg)
        d.line((0, 0, w, 0), fill=(min(255, r * 2 + 30), min(255, g * 2 + 30), min(255, b * 2 + 30)))  # surface
        for y in range(self._floor, h):  # sand with a grainy texture and a lighter top edge
            for x in range(w):
                v = rnd.randint(-18, 18) + (25 if y == self._floor else 0) - 6 * (y - self._floor)
                d.point((x, y), fill=(min(255, 170 + v), min(255, 135 + v), max(0, 80 + v)))
        for _ in range(w // 10):  # pebbles
            x, v = rnd.randrange(w - 1), rnd.randint(70, 120)
            d.rectangle((x, h - 2, x + 1, h - 1), fill=(v, v, v + 10))
        self._bg = bg
        n = max(2, w // 9)
        self._weeds = [((i + rnd.uniform(0.2, 0.8)) * w / n, rnd.uniform(0.3, 0.65) * h, rnd.uniform(0, 6.28),
                        rnd.choice(("#1f9e3a", "#2fbf4a", "#6ab82a", "#178a5a")))
                       for i in range(n)]
        self._fishes = [self._new_fish(size) for _ in range(self.fish)]
        self._bubbles = []

    def _new_fish(self, size) -> list:
        w, rnd = size[0], self._rnd
        k = rnd.randrange(len(FISH_SHAPES))
        right = _fish_sprite(FISH_SHAPES[k], rnd.choice(FISH_COLORS))
        sprites = (right, right.transpose(Image.Transpose.FLIP_LEFT_RIGHT))
        y = rnd.uniform(1, self._floor - right.height - 1)  # x, y, direction, speed, target y, sprites
        return [rnd.uniform(0, w - right.width), y, rnd.choice((1, -1)), rnd.uniform(3, 8), y, sprites]

    def render(self, size, t):
        w, h = size
        rnd, dt = self._rnd, self.dt * self.speed
        out = self._bg.copy()
        d = ImageDraw.Draw(out)
        for x0, height, phase, color in self._weeds:  # sways more towards the tip
            pts = [(x0 + 2.2 * (k / height) ** 1.5 * math.sin(t * self.speed * 1.3 + phase - k * 0.22), self._floor - k)
                   for k in range(0, int(height), 2)]
            d.line(pts, fill=color, width=2 if w >= 64 and h >= 48 else 1)
        if rnd.random() < self.bubbles * 2.5 * dt:
            self._bubbles.append([rnd.uniform(2, w - 2), float(self._floor), rnd.uniform(5, 9), rnd.uniform(0, 6.28)])
        bubbles = []
        for bub in self._bubbles:
            bub[1] -= bub[2] * dt
            if bub[1] >= 0:
                bx = bub[0] + 0.8 * math.sin(t * 3 + bub[3])
                d.point((bx, bub[1]), fill=(150, 220, 255) if bub[1] > h * 0.3 else (200, 240, 255))
                bubbles.append(bub)
        self._bubbles = bubbles
        for f in self._fishes:
            x, y, direction, v, ty, sprites = f
            fw, fh = sprites[0].size
            if rnd.random() < 0.08 * dt or not -1 <= x + direction * v * dt <= w - fw + 1:
                direction = -direction  # turn around: now and then, and always at the glass
            if rnd.random() < 0.3 * dt:  # new depth and pace
                ty, v = rnd.uniform(1, self._floor - fh - 1), rnd.uniform(3, 8)
            x += direction * v * dt
            y += max(-2 * dt, min(2 * dt, ty - y))
            f[:5] = [x, y, direction, v, ty]
            sprite = sprites[direction < 0]
            out.paste(sprite, (round(x), round(y + 0.4 * math.sin(t * 2 + v))), sprite)
        return out


MAZE_STEPS = ((0, -1), (1, 0), (0, 1), (-1, 0))


class Maze(Effect):
    """A maze carves itself (randomized depth-first search), then a solver walks from the entrance
    at the top left to the exit at the bottom right, backing out of dead ends; after a pause it
    starts over. The maze is a byte grid of wall and passage blocks, colored and scaled in one go."""

    color: str = Field("#1f6bff", description="passages")
    head_color: str = "#ffffff"
    path_color: str = Field("#ffc400", description="the solver's way; dead ends stay dimmed")
    cell: int = Field(2, ge=1, le=8, description="pixels per passage and wall")
    speed: float = Field(1, gt=0, le=5, description="1 = normal: about 12 s to carve")

    _grid: bytearray = PrivateAttr(default_factory=bytearray)  # 0 wall, 1 passage, 2 dead end, 3 solver path
    _dims: tuple = PrivateAttr((2, 2))  # cells; the grid has 2n+1 blocks per side
    _stack: list = PrivateAttr(default_factory=list)  # the carver's or solver's way back
    _phase: str = PrivateAttr("carve")  # carve, solve, done
    _budget: float = PrivateAttr(0.0)  # moves due, or seconds shown when done
    _pal: list = PrivateAttr(default_factory=list)
    _restarts: int = PrivateAttr(0)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        self._dims = (max(2, (size[0] // self.cell - 1) // 2), max(2, (size[1] // self.cell - 1) // 2))
        path = _rgb(self.path_color)
        self._pal = [0, 0, 0, *_rgb(self.color), *(v // 3 for v in path), *path, *_rgb(self.head_color)]
        self.restart()

    def _at(self, x: int, y: int) -> int:
        return (2 * y + 1) * (2 * self._dims[0] + 1) + 2 * x + 1

    def restart(self) -> None:
        gw, gh = self._dims
        bw = 2 * gw + 1
        self._grid = bytearray(bw * (2 * gh + 1))
        self._grid[bw] = self._grid[-bw - 1] = 1  # entrance on the left, exit on the right
        start = (self._rnd.randrange(gw), self._rnd.randrange(gh))
        self._grid[self._at(*start)] = 1
        self._stack, self._phase, self._budget = [start], "carve", 0.0

    def step(self) -> None:
        """One move of the carver (into an untouched cell) or the solver (along an unvisited passage)."""
        (gw, gh), grid, stack = self._dims, self._grid, self._stack
        x, y = stack[-1]
        here, carve = self._at(x, y), self._phase == "carve"
        moves = []
        for dx, dy in MAZE_STEPS:
            if 0 <= x + dx < gw and 0 <= y + dy < gh:
                n = self._at(x + dx, y + dy)
                if (not grid[n]) if carve else (grid[(here + n) // 2] and grid[n] == 1):
                    moves.append((x + dx, y + dy))
        if moves:
            nxt = self._rnd.choice(moves)
            n = self._at(*nxt)
            grid[(here + n) // 2] = grid[n] = 1 if carve else 3
            stack.append(nxt)
            if not carve and nxt == (gw - 1, gh - 1):
                grid[n + 1], self._phase, self._budget = 3, "done", 0.0
            return
        stack.pop()
        if carve and not stack:  # every cell carved: the solver sets off from the entrance
            self._stack, self._phase = [(0, 0)], "solve"
            grid[self._at(0, 0) - 1] = grid[self._at(0, 0)] = 3
        elif not carve:
            grid[here] = grid[(here + self._at(*stack[-1])) // 2] = 2

    def render(self, size, t):
        gw, gh = self._dims
        if self._phase == "done":
            self._budget += self.dt
            if self._budget > 4:
                self._restarts += 1
                self.restart()
        else:  # every cell is entered and left once: 2 moves per cell
            self._budget += 2 * gw * gh / 12 * self.speed * self.dt
            while self._budget >= 1 and self._phase != "done":
                self._budget -= 1
                self.step()
        grid = bytearray(self._grid)
        if self._phase != "done":
            grid[self._at(*self._stack[-1])] = 4
        rgb = _colorize(Image.frombytes("L", (2 * gw + 1, 2 * gh + 1), bytes(grid)), self._pal)
        big = rgb.resize((rgb.width * self.cell, rgb.height * self.cell), Image.Resampling.NEAREST)
        out = Image.new("RGB", size)
        out.paste(big, ((size[0] - big.width) // 2, (size[1] - big.height) // 2))
        return out


# Misiurewicz points: on the boundary, with detail at every depth that escapes in few iterations
MANDEL_SPOTS = ((-0.1010963638456222, 0.9562865108091415), (0.3663629834227643, 0.5915337732614452),
                (-1.2228637871299002, 0.3168822638871364))
ZOOM_LIMIT = 36  # doublings; deeper, neighbouring pixels are only a few hundred float steps apart


class Mandelbrot(Effect):
    """Endless slow zoom into the Mandelbrot set, visiting a few spots in turn. Each doubling gets a
    sharp keyframe at twice the resolution, computed a few rows per frame by Pillow's built-in C
    renderer; in between, the view zooms smoothly into the previous keyframe."""

    palette: Palette = "sunset"
    speed: float = Field(1, gt=0, le=5, description="1 = normal: twice as close every 3 seconds")

    _dims: tuple = PrivateAttr((2, 2))  # keyframe size: twice the area
    _spot: int = PrivateAttr(0)
    _z: float = PrivateAttr(0.0)  # zoom in doublings
    _kz: int = PrivateAttr(0)  # zoom of the keyframe
    _key: Image.Image | None = PrivateAttr(None)  # RGB
    _next: Image.Image | None = PrivateAttr(None)  # L, for the zoom _kz + 1, filled up to _rows
    _rows: int = PrivateAttr(0)
    _pal: list = PrivateAttr(default_factory=list)

    def setup(self, size):
        self._dims = (2 * size[0], 2 * size[1])
        stops = PALETTES[self.palette]
        self._pal = [0, 0, 0, *ramp([*stops, stops[0]], 255)]
        self.dive(self._spot)

    def dive(self, spot: int) -> None:
        self._spot, self._z, self._kz = spot % len(MANDEL_SPOTS), 0.0, 0
        self._key = self._color(self._strip(0, 0, self._dims[1]), 0)
        self._next, self._rows = Image.new("L", self._dims), 0

    def _strip(self, z: int, y0: int, y1: int) -> Image.Image:
        w, h = self._dims
        cx, cy = MANDEL_SPOTS[self._spot]
        px = 3.2 * 0.5 ** z / w
        left, top = cx - px * w / 2, cy - px * h / 2
        return Image.effect_mandelbrot((w, y1 - y0), (left, top + y0 * px, left + w * px, top + y1 * px),
                                       64 + 16 * z)  # deeper views need more iterations to escape

    def _color(self, index: Image.Image, z: int) -> Image.Image:
        q = 64 + 16 * z  # Pillow stores escape step k as k * 255 // q: one palette cycle per 32 steps
        return _colorize(index.point([0] + [1 + int(v * q / 32) % 255 for v in range(1, 256)]), self._pal)

    def render(self, size, t):
        w2, h2 = self._dims
        rate = self.speed / 3  # doublings per second
        if self._rows < h2:  # the next keyframe is done after 70 % of a doubling
            n = math.ceil(h2 * rate * self.dt / 0.7) if self.dt else h2
            self._next.paste(self._strip(self._kz + 1, self._rows, min(h2, self._rows + n)), (0, self._rows))
            self._rows += n
        self._z = min(self._z + rate * self.dt, self._kz + 1)
        if self._z >= self._kz + 1 and self._rows >= h2:
            if self._kz + 1 >= ZOOM_LIMIT:
                self.dive(self._spot + 1)
            else:
                self._kz += 1
                self._key, self._next, self._rows = self._color(self._next, self._kz), Image.new("L", self._dims), 0
        f = 2 ** (self._z - self._kz)
        cw, ch = w2 / f, h2 / f
        return self._key.resize(size, Image.Resampling.BILINEAR, box=((w2 - cw) / 2, (h2 - ch) / 2,
                                                                       (w2 + cw) / 2, (h2 + ch) / 2))


LOGO = "dotstage-logo"  # assets_builtin/images, made by scripts/make_brand.py
BOUNCE_COLORS = ("#ff4040", "#40ff70", "#4090ff", "#ff40f0", "#40f0ff", "#fff040")
# vertical speed / horizontal speed, irrational (1 / plastic number): with equal speeds a square area
# (64x64) gives a closed diamond that only ever touches the middle of each edge
BOUNCE_SLANT = 0.7548776662


def _axis(span: int, travel: float) -> tuple[int, int]:
    """(position, bounces so far) of something going back and forth over 0..span."""
    if span <= 0:
        return 0, 0
    n, rest = divmod(travel, span)
    return round(rest if n % 2 == 0 else span - rest), int(n)


class Bounce(Effect):
    """An image glides diagonally and bounces off the edges, with a new color at every bounce, like the
    old screensavers. Its position follows from the time alone, so skipped frames don't make it drift."""

    asset: str = Field(LOGO, description="image; empty = the Dotstage logo")
    height: int = Field(0, ge=0, le=512, description="image height in pixels; 0 = its own size, at most half the area")
    speed: float = Field(1, gt=0, le=10, description="1 = normal (8 pixels per second)")
    color_change: bool = Field(True, description="new color at every bounce (between them its own colors)")

    _src: Image.Image | None = PrivateAttr(None)
    _sprites: dict = PrivateAttr(default_factory=dict)  # (size, color) -> image
    _at: tuple = PrivateAttr(())  # (x, y, bounces) last drawn

    def update(self, now, ctx):
        if self._src is None or not self._size:  # not drawn yet, or a field changed
            return super().update(now, ctx)
        at = self._place(self._size, now)
        if at != self._at:  # it moves 8 pixels a second: most frames would repeat the last picture
            self._at, self._t = at, now
            self._frame += 1
            self.mark_dirty()

    def draw(self, img, draw, ctx):
        src = ctx.image(self.asset or LOGO)
        if src is not self._src:  # another image or a re-upload
            self._src, self._out = src, None
            self._sprites.clear()
        super().draw(img, draw, ctx)

    def _fit(self, area: tuple[int, int]) -> tuple[int, int]:
        sw, sh = self._src.size
        h = self.height or sh
        w = sw * h / sh
        limit = area if self.height else (area[0] // 2, area[1] // 2)
        k = min(1.0, limit[0] / w, limit[1] / h)
        return max(1, int(w * k)), max(1, int(h * k))

    def _sprite(self, size: tuple[int, int], color: str) -> Image.Image:
        key = (size, color)
        if key not in self._sprites:
            if len(self._sprites) > 20:
                self._sprites.clear()
            src = self._src.convert("RGBA")
            method = Image.Resampling.LANCZOS if size[0] < src.width else Image.Resampling.NEAREST
            sprite = src.resize(size, method)
            if color:  # brightness of the image in the new color; its brightest pixel gets the full color
                gray = sprite.convert("L")
                tinted = ImageOps.colorize(gray, "black", color, whitepoint=max(1, gray.getextrema()[1]))
                tinted.putalpha(sprite.getchannel("A"))
                sprite = tinted
            self._sprites[key] = sprite
        return self._sprites[key]

    def render(self, size, t):
        out = Image.new("RGB", size)
        if self._src is None:
            return out
        x, y, turn = self._place(size, t)
        sprite = self._sprite(self._fit(size), BOUNCE_COLORS[turn - 1] if turn else "")
        out.paste(sprite, (x, y), sprite)
        return out

    def _place(self, size: tuple[int, int], t: float) -> tuple[int, int, int]:
        """(x, y, color index) at time t."""
        w, h = self._fit(size)
        travel = 8 * self.speed * t
        x, nx = _axis(size[0] - w, travel)
        y, ny = _axis(size[1] - h, travel * BOUNCE_SLANT + (size[1] - h) / 2)  # not in a corner at the start
        return x, y, (nx + ny) % (len(BOUNCE_COLORS) + 1) if self.color_change else 0


def setup(api) -> None:
    for name, cls in (("plasma", Plasma), ("lava_lamp", LavaLamp), ("fire", Fire),
                      ("matrix_rain", MatrixRain), ("life", Life), ("starfield", Starfield),
                      ("fireworks", Fireworks), ("aurora", Aurora), ("ripples", Ripples), ("tunnel", Tunnel),
                      ("sparkle", Sparkle), ("equalizer", Equalizer), ("sand", Sand), ("aquarium", Aquarium),
                      ("maze", Maze), ("mandelbrot", Mandelbrot), ("bounce", Bounce)):
        api.register_node(name)(cls)
    # imported here: the submodules import from this module
    from .fx_lines import Curves, Sorting, Wireframe
    for name, cls in (("wireframe", Wireframe), ("curves", Curves), ("sorting", Sorting)):
        api.register_node(name)(cls)
    from .fx_shapes import Hourglass, Metaballs
    for name, cls in (("hourglass", Hourglass), ("metaballs", Metaballs)):
        api.register_node(name)(cls)
    from .fx_alife import Automaton, Reaction, Swarm  # same here
    for name, cls in (("swarm", Swarm), ("automaton", Automaton), ("reaction", Reaction)):
        api.register_node(name)(cls)
