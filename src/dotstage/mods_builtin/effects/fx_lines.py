"""Line-art effects: a rotating wireframe, parametric curves and a sorting visualizer.

Each frame draws a few dozen to a few hundred lines with ImageDraw (C), mostly on a canvas at twice the
size that is smoothed down, so slow motion doesn't crawl from pixel to pixel.
"""

from __future__ import annotations

import colorsys
import itertools
import math
import random
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from . import PALETTES, Effect, Palette, ramp

SS = 2  # supersampling of the line canvases


def _colors(palette: str, n: int = 256) -> list[tuple[int, int, int]]:
    flat = ramp(PALETTES[palette], n)
    return [tuple(flat[i:i + 3]) for i in range(0, 3 * n, 3)]


def _polyhedron(verts: list[tuple[float, float, float]]) -> tuple[list, list]:
    """Vertices scaled to radius 1, edges between all pairs at the shortest distance."""
    r = max(math.hypot(*v) for v in verts)
    verts = [tuple(c / r for c in v) for v in verts]
    pairs = list(itertools.combinations(range(len(verts)), 2))
    d = {p: math.dist(verts[p[0]], verts[p[1]]) for p in pairs}
    short = min(d.values())
    return verts, [p for p in pairs if d[p] < short * 1.01]


def _torus(major: int = 14, minor: int = 6, ratio: float = 0.42) -> tuple[list, list]:
    verts, edges = [], []
    for i in range(major):
        a = 2 * math.pi * i / major
        for j in range(minor):
            b = 2 * math.pi * j / minor
            r = (1 + ratio * math.cos(b)) / (1 + ratio)
            verts.append((r * math.cos(a), r * math.sin(a), ratio * math.sin(b) / (1 + ratio)))
            k = i * minor + j
            edges += [(k, i * minor + (j + 1) % minor), (k, (i + 1) % major * minor + j)]
    return verts, edges


PHI = (1 + 5 ** 0.5) / 2
SHAPES = {
    "cube": lambda: _polyhedron(list(itertools.product((-1, 1), repeat=3))),
    "octahedron": lambda: _polyhedron([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]),
    "icosahedron": lambda: _polyhedron([p for a, b in itertools.product((-1, 1), (-PHI, PHI))
                                        for p in ((0, a, b), (a, b, 0), (b, 0, a))]),
    "torus": _torus,
}


class Wireframe(Effect):
    """A wireframe solid tumbles in 3D; near edges are bright, far ones dark (by the palette)."""

    shape: Literal["cube", "octahedron", "icosahedron", "torus"] = "cube"
    palette: Palette = "neon"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _model: tuple = PrivateAttr(())
    _cols: list = PrivateAttr(default_factory=list)

    def setup(self, size):
        small = min(size) < 48  # fewer torus segments, or they blur into a solid ring
        self._model = _torus(10, 4) if self.shape == "torus" and small else SHAPES[self.shape]()
        self._cols = _colors(self.palette)

    def render(self, size, t):
        w, h = size[0] * SS, size[1] * SS
        t *= self.speed
        ax, ay, az = 0.53 * t + 0.4, 0.71 * t, 0.29 * t  # different rates: it never repeats exactly
        sx, cx, sy, cy, sz, cz = (f(a) for a in (ax, ay, az) for f in (math.sin, math.cos))
        dist = 3.5  # camera distance in object radii
        scale = 0.46 * min(w, h) * (dist - 1)
        pts = []
        for x, y, z in self._model[0]:
            y, z = y * cx - z * sx, y * sx + z * cx
            x, z = x * cy + z * sy, -x * sy + z * cy
            x, y = x * cz - y * sz, x * sz + y * cz
            k = scale / (dist + z)
            pts.append((w / 2 + x * k, h / 2 + y * k, z))
        img = Image.new("RGB", (w, h))
        draw = ImageDraw.Draw(img)
        for z, i, j in sorted(((pts[i][2] + pts[j][2], i, j) for i, j in self._model[1]), reverse=True):
            # far to near, so near edges are drawn on top; z -2 (near) .. 2 (far) -> color 255 .. 50
            draw.line((pts[i][:2], pts[j][:2]), fill=self._cols[round(152 - 51 * z)], width=SS)
        return img.resize(size, Image.Resampling.BOX)


def _hypotrochoid(rnd: random.Random) -> tuple[int, int, float]:
    while True:
        big, small = rnd.randint(5, 13), rnd.randint(2, 9)
        loops = small // math.gcd(big, small)
        if small < big and 2 <= loops <= 7:
            return big, small, small * rnd.uniform(0.5, 1.3)


class Curves(Effect):
    """Line art from parametric curves: a spirograph that draws itself, a morphing Lissajous figure
    with an afterglow, or a pendulum wave whose bobs drift in and out of step."""

    mode: Literal["spirograph", "lissajous", "pendulum_wave"] = "spirograph"
    palette: Palette = "rainbow"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _buf: Image.Image | None = PrivateAttr(None)
    _cols: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)
    _spiro: tuple = PrivateAttr(())  # (big, small, pen)
    _progress: float = PrivateAttr(0.0)  # spirograph: share of the curve drawn; > 1 = holding, fading

    def setup(self, size):
        self._buf = Image.new("RGB", (size[0] * SS, size[1] * SS))
        self._cols = [c for c in _colors(self.palette) if sum(c) > 150]  # no near-black lines
        self._spiro, self._progress = _hypotrochoid(self._rnd), 0.0

    def render(self, size, t):
        getattr(self, "_" + self.mode)(t * self.speed, self.dt * self.speed)
        return self._buf.resize(size, Image.Resampling.BOX)

    def _fade(self, seconds: float, dt: float) -> None:
        keep = math.exp(-dt / seconds) if dt else 0.0
        self._buf = self._buf.point([int(v * keep) for v in range(256)] * 3)

    def _spirograph(self, t, dt):
        w, h = self._buf.size
        big, small, pen = self._spiro
        loops = small // math.gcd(big, small)
        span = 2 * math.pi * loops
        scale = 0.47 * min(w, h) / (big - small + pen)
        cols = self._cols
        before, self._progress = self._progress, self._progress + dt / (2.5 * loops)  # 2.5 s per loop

        def at(u: float) -> tuple[float, float]:
            a = u * span
            k = (big - small) / small * a
            return (w / 2 + scale * ((big - small) * math.cos(a) + pen * math.cos(k)),
                    h / 2 + scale * ((big - small) * math.sin(a) - pen * math.sin(k)))

        if before < 1:
            n = 90 * loops  # segments of the whole curve
            draw = ImageDraw.Draw(self._buf)
            for s in range(int(before * n), min(n, math.ceil(self._progress * n))):
                draw.line((at(s / n), at((s + 1) / n)), fill=cols[s * len(cols) // n], width=SS)
        elif self._progress > 1 + 3 / (2.5 * loops):  # held 3 s: fade out, then a new curve
            self._fade(0.4, dt)
            if self._progress > 1 + 5 / (2.5 * loops):
                self._buf = Image.new("RGB", (w, h))
                self._spiro, self._progress = _hypotrochoid(self._rnd), 0.0

    def _lissajous(self, t, dt):
        w, h = self._buf.size
        self._fade(0.35, dt)
        a, b = ((1, 2), (3, 2), (3, 4), (5, 4), (2, 3), (5, 6))[int(t / 20) % 6]
        phase = t * 0.4
        n = 240
        pts = [(w / 2 + (w / 2 - SS) * math.sin(a * u + phase), h / 2 + (h / 2 - SS) * math.sin(b * u))
               for u in (2 * math.pi * i / n for i in range(n + 1))]
        draw = ImageDraw.Draw(self._buf)
        cols, shift = self._cols, int(t * 30)
        for i in range(0, n, 20):  # the colors run along the curve
            draw.line(pts[i:i + 21], fill=cols[(i * len(cols) // n + shift) % len(cols)], width=SS)

    def _pendulum_wave(self, t, dt):
        w, h = self._buf.size
        self._fade(0.15, dt)
        n = max(4, w // (4 * SS))
        draw = ImageDraw.Draw(self._buf)
        cols, amp, mid = self._cols, h / 2 - 2.5 * SS, h / 2
        for k in range(n):
            x = (k + 0.5) * w / n
            # pendulum k swings 30 + k times a minute: in step again every 60 s, two rows at 30 s
            y = mid + amp * math.cos(2 * math.pi * (30 + k) / 60 * t)
            col = cols[k * (len(cols) - 1) // (n - 1)]
            draw.line((x, mid, x, y), fill=tuple(c // 4 for c in col), width=SS)
            r = 1.2 * SS
            draw.ellipse((x - r, y - r, x + r, y + r), fill=col)


Op = tuple[str, int, int]  # ("cmp", i, j), ("swap", i, j) or ("set", index, value)


def _bubble(a: list[int]):
    for end in range(len(a) - 1, 0, -1):
        swapped = False
        for j in range(end):
            yield "cmp", j, j + 1
            if a[j] > a[j + 1]:
                a[j], a[j + 1] = a[j + 1], a[j]
                swapped = True
                yield "swap", j, j + 1
        if not swapped:
            return


def _insertion(a: list[int]):
    for i in range(1, len(a)):
        for j in range(i, 0, -1):
            yield "cmp", j - 1, j
            if a[j - 1] <= a[j]:
                break
            a[j - 1], a[j] = a[j], a[j - 1]
            yield "swap", j - 1, j


def _quick(a: list[int], lo: int = 0, hi: int | None = None):
    hi = len(a) - 1 if hi is None else hi
    if lo >= hi:
        return
    p = lo
    for j in range(lo, hi):  # Lomuto: the last element is the pivot
        yield "cmp", j, hi
        if a[j] < a[hi]:
            if j != p:
                a[j], a[p] = a[p], a[j]
                yield "swap", j, p
            p += 1
    if p != hi:
        a[p], a[hi] = a[hi], a[p]
        yield "swap", p, hi
    yield from _quick(a, lo, p - 1)
    yield from _quick(a, p + 1, hi)


def _merge(a: list[int], lo: int = 0, hi: int | None = None):
    hi = len(a) if hi is None else hi
    if hi - lo < 2:
        return
    mid = (lo + hi) // 2
    yield from _merge(a, lo, mid)
    yield from _merge(a, mid, hi)
    left, right, i, j = a[lo:mid], a[mid:hi], 0, 0
    for k in range(lo, hi):
        if i < len(left) and j < len(right):
            yield "cmp", lo + i, mid + j
        if j >= len(right) or (i < len(left) and left[i] <= right[j]):
            a[k], i = left[i], i + 1
        else:
            a[k], j = right[j], j + 1
        yield "set", k, a[k]


def _heap(a: list[int]):
    def sift(root: int, end: int):
        while 2 * root + 1 < end:
            child = 2 * root + 1
            if child + 1 < end:
                yield "cmp", child, child + 1
                if a[child + 1] > a[child]:
                    child += 1
            yield "cmp", root, child
            if a[root] >= a[child]:
                return
            a[root], a[child] = a[child], a[root]
            yield "swap", root, child
            root = child

    n = len(a)
    for root in range(n // 2 - 1, -1, -1):
        yield from sift(root, n)
    for end in range(n - 1, 0, -1):
        a[0], a[end] = a[end], a[0]
        yield "swap", 0, end
        yield from sift(0, end)


SORTS = {"bubble": _bubble, "insertion": _insertion, "quick": _quick, "merge": _merge, "heap": _heap}


class Sorting(Effect):
    """Sorting algorithms at work: rainbow bars get shuffled, then sorted step by step with the
    compared bars lit up; when done, a sweep checks the order, a pause, and it starts over."""

    algorithm: Literal["random", "bubble", "insertion", "quick", "merge", "heap"] = "random"
    speed: float = Field(1, gt=0, le=5, description="1 = normal: a sort takes about 12 seconds")

    _vals: list = PrivateAttr(default_factory=list)
    _ops: list = PrivateAttr(default_factory=list)
    _pos: float = PrivateAttr(0.0)
    _rate: float = PrivateAttr(0.0)  # ops per second
    _phase: str = PrivateAttr("shuffle")  # shuffle, sort, done
    _hold: float = PrivateAttr(0.0)
    _lit: tuple = PrivateAttr(())
    _algo: str = PrivateAttr("")
    _cols: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        n = max(4, size[0] // 2)
        self._vals = list(range(n))
        self._cols = [tuple(round(255 * c) for c in colorsys.hsv_to_rgb(0.83 * v / n, 1, 1)) for v in range(n)]
        self._shuffle()

    def _shuffle(self) -> None:
        a, ops = self._vals[:], []
        for i in range(len(a) - 1, 0, -1):  # Fisher-Yates, shown as swaps
            j = self._rnd.randint(0, i)
            a[i], a[j] = a[j], a[i]
            ops.append(("swap", i, j))
        self._start("shuffle", ops, 1.5)

    def _start(self, phase: str, ops: list[Op], seconds: float) -> None:
        self._phase, self._ops, self._pos, self._lit = phase, ops, 0.0, ()
        self._rate = len(ops) / seconds

    def _next_phase(self) -> None:
        if self._phase == "shuffle":
            if self.algorithm == "random":  # another one than last time
                self._algo = self._rnd.choice([s for s in SORTS if s != self._algo])
            else:
                self._algo = self.algorithm
            self._start("sort", list(SORTS[self._algo](self._vals[:])), 12)
        elif self._phase == "sort":
            self._start("done", [("cmp", i, i) for i in range(len(self._vals))], 1)
            self._hold = 2.5
        else:
            self._shuffle()

    def step(self, dt: float) -> None:
        end = min(len(self._ops), int(self._pos + self._rate * dt))
        for op, i, j in self._ops[int(self._pos):end]:
            if op == "swap":
                self._vals[i], self._vals[j] = self._vals[j], self._vals[i]
            elif op == "set":
                self._vals[i] = j
            self._lit = (i, j) if op != "set" else (i,)
        self._pos += self._rate * dt
        if self._pos >= len(self._ops):
            if self._phase == "done":
                self._lit = ()
                self._hold -= dt
                if self._hold > 0:
                    return
            self._next_phase()

    def render(self, size, t):
        self.step(self.dt * self.speed)
        w, h = size
        n = len(self._vals)
        img = Image.new("RGB", size)
        draw = ImageDraw.Draw(img)
        sweep = self._lit[0] if self._phase == "done" and self._lit else -1
        for i, v in enumerate(self._vals):
            x0, x1 = i * w // n, (i + 1) * w // n - 1
            top = h - 1 - (v + 1) * (h - 1) // n
            col = (255, 255, 255) if i in self._lit else self._cols[v]
            if i not in self._lit and (self._phase != "done" or i > sweep >= 0):
                col = tuple(c * 2 // 3 for c in col)  # dimmed until the final sweep has checked them
            draw.rectangle((x0, top, x1, h - 1), fill=col)
        return img
