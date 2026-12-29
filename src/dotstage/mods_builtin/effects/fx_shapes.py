"""Hourglass (the falling-sand step of `sand` in a glass) and crisp metaballs."""

from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from pydantic import Field, PrivateAttr

from dotstage.nodes.decor import to_rgb

from . import PALETTES, Effect, Palette, _colorize, _hex, fall, ramp

WALL = 255  # grid cells outside the glass
SHADES = 200  # palette indices 1..200: sand; then glass, outline, wood
GLASS, OUTLINE, WOOD, WOOD_LIGHT = 201, 202, 203, 204


class Hourglass(Effect):
    """An hourglass: the sand in the top chamber sinks with a funnel in the middle, a trickle of grains
    falls through the neck and piles up below. When it has run through, it turns over and starts again.
    The top is a precomputed order in which its grains leave; only the falling grains are simulated."""

    duration: float = Field(60, ge=5, le=86400, description="seconds until the sand has run through")
    color: str = Field("#ffb43c", description="sand")
    glass_color: str = "#5a7fb0"
    update_hz: float = Field(30, ge=0)

    _base: Image.Image | None = PrivateAttr(None)  # glass and frame as palette indices
    _rank: Image.Image | None = PrivateAttr(None)  # top sand: 1..255 = when the grain leaves, 0 = none
    _shade: Image.Image | None = PrivateAttr(None)  # top sand grain colors
    _box: tuple = PrivateAttr((0, 0, 1, 1))  # bottom chamber: x, y, gw, gh
    _grid: bytearray = PrivateAttr(default_factory=bytearray)
    _empty: bytes = PrivateAttr(b"")  # the bottom grid with walls only
    _free: set = PrivateAttr(default_factory=set)
    _grains: int = PrivateAttr(0)  # in the top chamber at the start
    _poured: int = PrivateAttr(0)
    _elapsed: float = PrivateAttr(0.0)
    _last: float | None = PrivateAttr(None)  # time of the last frame, None = just came on
    _turn: float = PrivateAttr(-1.0)  # seconds into turning over, -1 = running
    _center: tuple = PrivateAttr((0, 0))
    _pal: list = PrivateAttr(default_factory=list)
    _turns: int = PrivateAttr(0)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def reset(self):
        super().reset()
        self._last = None  # goes on where it was

    def setup(self, size):
        w, h = size
        rnd = random.Random(4)  # the same grain texture every time
        plate = max(1, h // 24)
        top, inner = plate + 1, h - 2 * plate - 2  # glass rows, between the wooden plates
        mid = top + (inner - 1) / 2
        cx = w // 2
        widest = max(2, min(w // 2 - 3, int(inner * 0.3)))
        half = [0] * h  # half width of the inside per row
        for y in range(top, top + inner):
            u = abs(y - mid) / ((inner - 1) / 2)
            half[y] = round(widest * math.sin(min(1.0, u * 1.15) * math.pi / 2) ** 1.3)
        base = Image.new("L", size)
        d = ImageDraw.Draw(base)
        for y in range(top, top + inner):
            d.line((cx - half[y], y, cx + half[y], y), fill=255)
        inside = base.copy()
        outline = ImageChops.subtract(inside.filter(ImageFilter.MaxFilter(3)), inside)
        base = inside.point(lambda v: GLASS if v else 0)
        base.paste(OUTLINE, mask=outline)
        for y0 in (0, h - plate - 1):  # wooden plates, a little wider than the glass
            d = ImageDraw.Draw(base)
            d.rectangle((cx - widest - 3, y0, cx + widest + 3, y0 + plate), fill=WOOD)
            d.line((cx - widest - 3, y0, cx + widest + 3, y0), fill=WOOD_LIGHT)
        self._base = base
        # top chamber: the lower 60 % of its cells hold sand; it leaves from the surface down, the
        # middle first (a funnel)
        cells = [(x, y) for y in range(top, math.ceil(mid)) for x in range(cx - half[y], cx + half[y] + 1)]
        cells.sort(key=lambda c: -c[1])
        sand = cells[:int(len(cells) * 0.6)]
        sand.sort(key=lambda c: c[1] + 0.8 * abs(c[0] - cx))
        self._grains = len(sand)
        self._rank, self._shade = Image.new("L", size), Image.new("L", size)
        for i, c in enumerate(sand):
            self._rank.putpixel(c, 1 + i * 254 // max(1, len(sand)))
            self._shade.putpixel(c, rnd.randint(1, SHADES))
        # bottom chamber as a byte grid for fall(): the glass around it is wall
        y0 = math.ceil(mid) if inner % 2 == 0 else int(mid)
        gw, gh = 2 * widest + 1, top + inner - y0
        self._box = (cx - widest, y0, gw, gh)
        self._empty = bytes(0 if abs(x - widest) <= half[y0 + y] else WALL for y in range(gh) for x in range(gw))
        self._center = (cx, mid)
        sand_rgb = to_rgb(self.color)
        dark = _hex(int(v * 0.6) for v in sand_rgb)
        light = _hex(min(255, int(v * 1.15) + 20) for v in sand_rgb)
        glass = to_rgb(self.glass_color)
        self._pal = [0, 0, 0, *ramp([dark, self.color, light], SHADES), *(v // 7 for v in glass), *glass,
                     0x6b, 0x3a, 0x17, 0xa0, 0x62, 0x30]
        self.restart()

    def restart(self) -> None:
        self._grid, self._free = bytearray(self._empty), set()
        self._poured, self._elapsed, self._turn = 0, 0.0, -1.0

    def step(self) -> None:
        """One tick: the grains due by now enter the neck, the falling ones move."""
        _, _, gw, gh = self._box
        grid, rnd = self._grid, self._rnd
        due = min(self._grains, int(self._grains * self._elapsed / self.duration)) - self._poured
        neck = gw // 2
        while due > 0 and neck < gw * gh and not grid[neck]:  # several at once: a column of grains
            grid[neck] = rnd.randint(1, SHADES)
            self._free.add(neck)
            self._poured, due, neck = self._poured + 1, due - 1, neck + gw
        if due > 0:  # the neck is jammed (a very short duration): they still count as poured
            self._poured += due
        fall(grid, self._free, gw, gh, rnd)

    def render(self, size, t):
        dt = self.dt if self._last is None else max(0.0, t - self._last)  # late frames must not slow the sand
        self._last = t
        if self._turn < 0:
            self._elapsed += dt
            self.step()
            if self._poured >= self._grains and not self._free:
                self._turn = 0.0
        else:
            self._turn += dt
        cut = min(255, int(255 * self._elapsed / self.duration))
        index = self._base.copy()
        index.paste(self._shade, mask=self._rank.point([255 if v > cut else 0 for v in range(256)]))
        x, y, gw, gh = self._box
        grid = Image.frombytes("L", (gw, gh), bytes(self._grid))
        index.paste(grid, (x, y), grid.point([255 if 0 < v < WALL else 0 for v in range(256)]))
        rgb = _colorize(index, self._pal)
        if self._turn >= 0:  # wait a moment, turn over within a second, start again
            k = min(1.0, max(0.0, self._turn - 0.8))
            if k:
                rgb = rgb.rotate(180 * (1 - math.cos(math.pi * k)) / 2, Image.Resampling.NEAREST,
                                 center=self._center)
            if self._turn >= 1.8:
                self._turns += 1
                self.restart()
        return rgb


class Metaballs(Effect):
    """Crisp metaballs: blobs that merge and split, with a bright edge band in a color that drifts
    through the palette. The field is falloff sprites added at half resolution, smoothed up and cut
    into bands by a lookup table."""

    palette: Palette = "neon"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    count: int = Field(5, ge=1, le=12, description="number of blobs")

    _balls: list = PrivateAttr(default_factory=list)
    _sprites: dict = PrivateAttr(default_factory=dict)
    _small: tuple = PrivateAttr((1, 1))
    _lut: list = PrivateAttr(default_factory=list)
    _inside: list = PrivateAttr(default_factory=list)  # brightness of the inside, from the edge in
    _cycle: list = PrivateAttr(default_factory=list)

    def _sprite(self, r: int) -> Image.Image:
        """Falloff (1 - d^2)^2 with a peak of 160, 0 outside radius r; cached."""
        if r not in self._sprites:
            g = Image.radial_gradient("L").point(lambda v: int(160 * max(0.0, 1 - (v / 128) ** 2) ** 2))
            self._sprites[r] = g.resize((2 * r, 2 * r), Image.Resampling.BILINEAR)
        return self._sprites[r]

    def setup(self, size):
        sw, sh = max(4, size[0] // 2), max(4, size[1] // 2)
        self._small = (sw, sh)
        rnd = random.Random(11)
        unit = min(sw, sh) ** 0.9
        self._balls = [(max(2, int(unit * rnd.uniform(0.45, 0.7))), rnd.uniform(0.25, 0.6), rnd.uniform(0.25, 0.6),
                        rnd.uniform(0, 6.28), rnd.uniform(0, 6.28)) for _ in range(self.count)]
        self._sprites = {}
        # field -> 0..6 outside (a faint glow), 7..15 the edge band, 16..255 inside (darker towards the middle)
        self._lut = [v * 6 // 40 if v < 40 else 7 + (v - 40) * 8 // 24 if v < 64 else 16 + (v - 64) * 239 // 191
                     for v in range(256)]
        stops = [c for c in PALETTES[self.palette] if sum(to_rgb(c)) >= 200]  # no dark edges
        self._cycle = ramp([*stops, stops[0]], 256)
        self._inside = [0.5 - 0.38 * i / 239 for i in range(240)]  # share of the edge color

    def render(self, size, t):
        sw, sh = self._small
        t *= self.speed
        pad = max(r for r, *_ in self._balls)
        field = Image.new("L", (sw + 2 * pad, sh + 2 * pad))
        for r, fx, fy, px, py in self._balls:  # Lissajous paths, so they meet in ever new ways
            x = sw * (0.5 + 0.42 * math.sin(t * fx + px))
            y = sh * (0.5 + 0.42 * math.sin(t * fy + py))
            box = (int(x) - r + pad, int(y) - r + pad)
            region = field.crop((*box, box[0] + 2 * r, box[1] + 2 * r))
            field.paste(ImageChops.add(region, self._sprite(r)), box)
        field = field.crop((pad, pad, pad + sw, pad + sh)).resize(size, Image.Resampling.BILINEAR)
        k = int(t * 20) % 256 * 3  # the edge color drifts through the palette
        edge = self._cycle[k:k + 3]
        glow = [v // 3 for v in edge]
        pal = [0, 0, 0]
        for i in range(1, 7):  # faint glow outside, rising towards the edge
            pal += [c * i // 7 for c in glow]
        pal += [0, 0, 0] * (16 - 7)
        for i in range(7, 16):  # bands 7..15: the bright edge
            pal[3 * i:3 * i + 3] = edge
        return _colorize(field.point(self._lut), pal + [int(c * f) for f in self._inside for c in edge])
