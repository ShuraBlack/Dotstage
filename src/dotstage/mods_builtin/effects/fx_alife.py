"""Artificial-life effects: a boids swarm, other cellular automata (Langton's ant, elementary rules,
Wireworld) and Gray-Scott reaction-diffusion. Same rules as the package: whole-image Pillow work,
per-object Python loops only for a few dozen birds or ants, or one row of cells."""

from __future__ import annotations

import math
import random
from typing import Literal

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageMath
from pydantic import Field, PrivateAttr

from dotstage.mods_builtin.effects import PALETTES, Effect, Palette, _colorize, ramp
from dotstage.nodes.decor import to_rgb


def _blowup(rgb: Image.Image, cell: int, size: tuple[int, int]) -> Image.Image:
    """Cells -> pixels, centered in the area."""
    if cell > 1:
        rgb = rgb.resize((rgb.width * cell, rgb.height * cell), Image.Resampling.NEAREST)
    if rgb.size == size:
        return rgb
    out = Image.new("RGB", size)
    out.paste(rgb, ((size[0] - rgb.width) // 2, (size[1] - rgb.height) // 2))
    return out


SWARM_COLORS = {"birds": "#5fd0ff", "fireflies": "#c8ff3c"}


class Swarm(Effect):
    """Boids: birds keep apart, align with and stay near their neighbours, leaving short trails; or
    fireflies that wander slowly and blink with a soft glow. O(n²) per frame, so at most 40."""

    style: Literal["birds", "fireflies"] = "birds"
    color: str = Field("", description="empty = light blue birds, yellow-green fireflies")
    count: int = Field(22, ge=3, le=40, description="number of birds or fireflies")
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    trail: float = Field(0.4, ge=0, le=1, description="how long trails keep glowing")

    _buf: Image.Image | None = PrivateAttr(None)
    _agents: list = PrivateAttr(default_factory=list)  # x, y, vx, vy, blink period, blink phase
    _fade: list = PrivateAttr(default_factory=list)
    _pal: list = PrivateAttr(default_factory=list)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        w, h = size
        rnd = self._rnd
        self._buf = Image.new("L", size)
        keep = math.exp(-self.dt / (0.04 + 0.5 * self.trail)) if self.dt else 0.0
        self._fade = [int(v * keep) for v in range(256)]
        self._pal = ramp(["#000000", self.color or SWARM_COLORS[self.style], "#ffffff"])
        self._agents = []
        for _ in range(self.count):
            a = rnd.uniform(0, 2 * math.pi)
            self._agents.append([rnd.uniform(0, w), rnd.uniform(0, h), math.cos(a), math.sin(a),
                                 rnd.uniform(2.5, 6), rnd.uniform(0, 1)])

    def _flock(self, w: int, h: int, dt: float, t: float) -> None:
        unit = min(w, h)
        top, low = unit * 0.5 * self.speed, unit * 0.25 * self.speed  # px/s
        view, near = (unit * 0.28) ** 2, (unit * 0.12) ** 2
        agents, rnd = self._agents, self._rnd
        tx, ty = w * (0.5 + 0.4 * math.sin(t * 0.21)), h * (0.5 + 0.4 * math.sin(t * 0.33))  # a wandering lure
        moves = []
        for a in agents:
            x, y, vx, vy = a[:4]
            n = cx = cy = ax = ay = sx = sy = 0.0
            for b in agents:
                if b is a:
                    continue
                dx = (b[0] - x + w / 2) % w - w / 2  # the sky wraps around
                dy = (b[1] - y + h / 2) % h - h / 2
                d2 = dx * dx + dy * dy
                if d2 < view:
                    n += 1
                    cx, cy, ax, ay = cx + dx, cy + dy, ax + b[2], ay + b[3]
                    if d2 < near:
                        sx, sy = sx - dx / (d2 + 0.5), sy - dy / (d2 + 0.5)
            if n:  # cohesion, alignment, separation
                vx += (cx / n * 0.4 + (ax / n - vx) * 1.2 + sx * unit * 0.6) * dt
                vy += (cy / n * 0.4 + (ay / n - vy) * 1.2 + sy * unit * 0.6) * dt
            vx += (((tx - x + w / 2) % w - w / 2) * 0.25 + rnd.uniform(-1, 1) * unit * 0.3) * dt
            vy += (((ty - y + h / 2) % h - h / 2) * 0.25 + rnd.uniform(-1, 1) * unit * 0.3) * dt
            v = math.hypot(vx, vy) or 1.0
            k = min(top, max(low, v)) / v
            moves.append((vx * k, vy * k))
        for a, (vx, vy) in zip(agents, moves, strict=True):
            a[2:4] = vx, vy

    def _wander(self, w: int, h: int, dt: float, t: float) -> None:
        unit, rnd = min(w, h), self._rnd
        for a in self._agents:  # a slowly turning heading, no flocking
            ang = math.atan2(a[3], a[2]) + rnd.uniform(-2, 2) * dt
            v = unit * 0.06 * self.speed
            a[2:4] = math.cos(ang) * v, math.sin(ang) * v

    def render(self, size, t):
        w, h = size
        dt = self.dt
        buf = self._buf.point(self._fade)
        d = ImageDraw.Draw(buf)
        birds = self.style == "birds"
        (self._flock if birds else self._wander)(w, h, dt, t)
        flash = Image.new("L", size)
        fd = ImageDraw.Draw(flash)
        for a in self._agents:
            x, y = a[0] + a[2] * dt, a[1] + a[3] * dt
            nx, ny = x % w, y % h
            if birds:
                if (nx, ny) == (x, y):  # no streak across the screen when it wraps
                    d.line((a[0], a[1], nx, ny), fill=150)
                d.point((nx, ny), fill=255)
            else:  # mostly dark, a smooth flash now and then
                glow = max(0.0, math.sin(2 * math.pi * (t * self.speed / a[4] + a[5]))) ** 6
                d.point((nx, ny), fill=int(12 + 120 * glow))
                fd.point((nx, ny), fill=int(255 * glow))
            a[0], a[1] = nx, ny
        self._buf = buf
        if birds:
            return _colorize(buf.copy(), self._pal)
        halo = flash.filter(ImageFilter.GaussianBlur(1.3)).point(lambda v: min(255, v * 3))
        index = ImageChops.lighter(ImageChops.lighter(buf, halo), flash)
        return _colorize(index, self._pal)


# Wireworld: 0 empty, 1 electron head, 2 tail, 3 copper; code = 16 * state + head neighbours
WIRE_KERNEL = ImageFilter.Kernel((3, 3), [1, 1, 1, 1, 0, 1, 1, 1, 1], scale=1)
WIRE_RULE = [(0, 2, 3, 1 if c % 16 in (1, 2) else 3)[c // 16] if c < 64 else 0 for c in range(256)]
WIRE_HEADS = [1 if v == 1 else 0 for v in range(256)]
TURNS = ((1, 0), (0, 1), (-1, 0), (0, -1))  # right, down, left, up: +1 = clockwise


def _circuit(gw: int, gh: int, rnd: random.Random) -> bytearray:
    """Copper loops (clocks, each with an electron or two) and wires wandering away from their
    corners to a dead end. Everything lies on even rows and columns and a wire stops before it would
    touch other copper: electrons only flow out, so they never pile up in the loops."""
    grid = bytearray(gw * gh)

    def free(x0, y0, x1, y1):
        return all(not grid[y * gw + x] for y in range(max(0, y0), min(gh, y1 + 1))
                   for x in range(max(0, x0), min(gw, x1 + 1)))

    loops = []
    for _ in range(40):
        lw, lh = rnd.randrange(4, max(5, min(14, gw - 4)), 2), rnd.randrange(2, max(3, min(8, gh - 4)), 2)
        x, y = rnd.randrange(2, max(3, gw - lw - 2), 2), rnd.randrange(2, max(3, gh - lh - 2), 2)
        if x + lw >= gw - 1 or y + lh >= gh - 1 or not free(x - 2, y - 2, x + lw + 2, y + lh + 2):
            continue
        ring = ([(x + i, y) for i in range(lw)] + [(x + lw, y + i) for i in range(lh)]
                + [(x + lw - i, y + lh) for i in range(lw)] + [(x, y + lh - i) for i in range(lh)])  # clockwise
        for cx, cy in ring:
            grid[cy * gw + cx] = 3
        loops.append(((x, y, lw, lh), ring))
        if len(loops) >= max(2, gw * gh // 300):
            break
    for (x, y, lw, lh), _ in loops:
        for _ in range(rnd.choice((1, 2, 2))):
            cx, cy = rnd.choice(((x, y), (x + lw, y), (x, y + lh), (x + lw, y + lh)))
            dx, dy = rnd.choice(((-1 if cx == x else 1, 0), (0, -1 if cy == y else 1)))  # away from the loop
            for _ in range(rnd.randrange(3, 30)):
                nx, ny = cx + 2 * dx, cy + 2 * dy
                if not (1 <= nx < gw - 1 and 1 <= ny < gh - 1 and free(nx - 1, ny - 1, nx + 1, ny + 1)):
                    break
                grid[(cy + dy) * gw + cx + dx] = grid[ny * gw + nx] = 3
                cx, cy = nx, ny
                if rnd.random() < 0.3:
                    i = TURNS.index((dx, dy))
                    dx, dy = TURNS[(i + rnd.choice((1, 3))) % 4]
    for (_, _, lw, lh), ring in loops:  # on a straight edge: next to a corner the head would also fire backwards
        k = rnd.randrange(2, lw - 1)
        for i in (k, lw + lh + k)[:rnd.choice((1, 1, 2))]:  # a second electron on the opposite side
            (hx, hy), (tx, ty) = ring[i], ring[i - 1]
            grid[hy * gw + hx], grid[ty * gw + tx] = 1, 2
    return grid


class Automaton(Effect):
    """Other cellular automata: Langton's ants leave colored trails; an elementary automaton
    (rule 30, 90 or 110) grows one row at a time and scrolls upward; Wireworld sends electrons
    from clock loops through copper wires. Each starts over when it gets stuck, full or old."""

    rule: Literal["langton", "rule30", "rule90", "rule110", "wireworld"] = "langton"
    palette: Palette = "neon"
    cell: int = Field(2, ge=1, le=8, description="pixels per cell")
    speed: float = Field(1, gt=0, le=5, description="1 = normal")

    _grid: bytearray = PrivateAttr(default_factory=bytearray)
    _wire: Image.Image | None = PrivateAttr(None)
    _dims: tuple = PrivateAttr((1, 1))
    _ants: list = PrivateAttr(default_factory=list)  # x, y, direction, color
    _seen: list = PrivateAttr(default_factory=list)
    _budget: float = PrivateAttr(0.0)
    _age: float = PrivateAttr(0.0)  # steps since the start
    _gen: int = PrivateAttr(0)
    _pal: list = PrivateAttr(default_factory=list)
    _restarts: int = PrivateAttr(0)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        self._dims = (max(4, size[0] // self.cell), max(4, size[1] // self.cell))
        stops = PALETTES[self.palette]
        bright = [c for c in stops if sum(to_rgb(c)) >= 200] or ["#ffd040", "#ff7a00"]
        if self.rule == "langton":  # 0 empty, 1..8 trails of the ants, 9 the ants themselves
            self._pal = [0, 0, 0, *(v for i in range(8) for v in to_rgb(bright[i % len(bright)])), 255, 255, 255]
        elif self.rule == "wireworld":
            copper = to_rgb(stops[1] if len(stops) > 2 else bright[0])
            self._pal = [0, 0, 0, 255, 255, 255, *to_rgb(bright[-1]), *(v * 2 // 5 for v in copper)]
        else:  # rows cycle through the palette
            self._pal = [0, 0, 0, *ramp([*bright, bright[0]], 255)]
        self.restart()

    def restart(self) -> None:
        (gw, gh), rnd = self._dims, self._rnd
        self._budget, self._age, self._seen = 0.0, 0.0, []
        if self.rule == "langton":
            self._grid = bytearray(gw * gh)
            n = max(3, min(8, gw * gh // 150))
            self._ants = [[rnd.randrange(gw), rnd.randrange(gh), rnd.randrange(4), 1 + i] for i in range(n)]
        elif self.rule == "wireworld":
            self._wire = Image.frombytes("L", (gw, gh), bytes(_circuit(gw, gh, rnd)))
        else:
            self._grid = bytearray(gw * gh)
            if self.rule == "rule110":
                row = [rnd.random() < 0.5 for _ in range(gw)]
            else:  # a single cell the first time, then a few random ones
                cells = {gw // 2} if not self._restarts else {rnd.randrange(gw) for _ in range(rnd.randint(1, 3))}
                row = [x in cells for x in range(gw)]
            self._grid[-gw:] = bytes(1 + self._gen % 255 if c else 0 for c in row)

    def _ant_steps(self, n: int) -> None:
        (gw, gh), grid = self._dims, self._grid
        for ant in self._ants:
            x, y, d, c = ant
            for _ in range(n):
                i = y * gw + x
                if grid[i]:  # on a trail: turn left and clear it; on empty: turn right and paint
                    d, grid[i] = (d + 3) % 4, 0
                else:
                    d, grid[i] = (d + 1) % 4, c
                x, y = (x + TURNS[d][0]) % gw, (y + TURNS[d][1]) % gh
            ant[:3] = x, y, d
        filled = gw * gh - grid.count(0)
        if filled > gw * gh * 0.45 or self._age > 120 * gw * gh / 25:  # crowded, or a couple of minutes old
            self._restarts += 1
            self.restart()

    def _row(self) -> None:
        gw, grid = self._dims[0], self._grid
        rule = int(self.rule[4:])
        last = [0, *(1 if c else 0 for c in grid[-gw:]), 0]  # dead cells beyond the edges: rule 90 on a
        row = [rule >> (4 * last[x] + 2 * last[x + 1] + last[x + 2]) & 1 for x in range(gw)]  # ring of 2^n dies
        key = bytes(row)
        if not any(row) or key in self._seen:  # died out or repeating: boring
            self._restarts += 1
            self.restart()
            return
        self._seen = [*self._seen[-self._dims[1]:], key]
        self._gen += 1
        shade = 1 + self._gen % 255
        self._grid = grid[gw:] + bytes(shade if c else 0 for c in row)

    def _wire_step(self) -> None:
        wire = self._wire
        heads = wire.point(WIRE_HEADS)
        code = ImageChops.add(wire.point(lambda v: v * 16), heads.filter(WIRE_KERNEL))
        self._wire = code.point(WIRE_RULE)
        if not self._wire.point(WIRE_HEADS).getbbox() or self._age > 1500:  # dead, or time for a new board
            self._restarts += 1
            self.restart()

    def render(self, size, t):
        gw, gh = self._dims
        if self.rule == "langton":
            n = int(gw * gh / 20 * self.speed * self.dt) + 1  # steps per ant and frame
            self._age += n
            self._ant_steps(n)
            index = Image.frombytes("L", (gw, gh), bytes(self._grid))
            for x, y, *_ in self._ants:
                index.putpixel((x, y), 9)
        else:
            self._budget += (8 if self.rule == "wireworld" else 6) * self.speed * self.dt
            while self._budget >= 1:
                self._budget -= 1
                self._age += 1
                self._wire_step() if self.rule == "wireworld" else self._row()
            index = self._wire.copy() if self.rule == "wireworld" else Image.frombytes("L", (gw, gh), bytes(self._grid))
        return _blowup(_colorize(index, self._pal), self.cell, size)


# Gray-Scott: (feed, kill, diffusion of U; V diffuses half as fast), each makes its own kind of pattern
REACTION_PRESETS = ((0.029, 0.057, 0.15), (0.0545, 0.062, 0.25))  # maze, coral
RD_ONE = 1024  # fixed point: U * V * V still fits into 32 bits
RD_MARGIN = 6  # simulated but not shown: the fixed edge (U = 1) grows a band of V there


def _spread(d: float, center: float, offset: float) -> ImageFilter.Kernel:
    """3x3 diffusion (Karl Sims' weights: 0.2 sides, 0.05 corners) with the rest of a linear update."""
    side, corner = 0.2 * d, 0.05 * d
    return ImageFilter.Kernel((3, 3), [corner, side, corner, side, center, side, corner, side, corner],
                              scale=1, offset=offset)


class Reaction(Effect):
    """Gray-Scott reaction-diffusion: from a few seeds, maze- or coral-like patterns grow until they
    fill the area and settle, then it starts over with new seeds and the other pattern. Pillow has no
    float kernels, so U and V are fixed-point "I" images: a 3x3 kernel does diffusion, feed and kill
    in one pass, ImageMath the U * V² reaction."""

    palette: Palette = "ocean"
    speed: float = Field(1, gt=0, le=3, description="1 = normal: about 30 s to grow")  # Pi 3 budget

    _u: Image.Image | None = PrivateAttr(None)
    _v: Image.Image | None = PrivateAttr(None)
    _kernels: tuple = PrivateAttr(())
    _scale: int = PrivateAttr(1)
    _area: tuple = PrivateAttr((64, 32))
    _budget: float = PrivateAttr(0.0)
    _snap: Image.Image | None = PrivateAttr(None)  # V a second ago
    _steps: int = PrivateAttr(0)
    _still: int = PrivateAttr(0)  # seconds without change
    _preset: int = PrivateAttr(0)
    _pal: list = PrivateAttr(default_factory=list)
    _restarts: int = PrivateAttr(0)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def setup(self, size):
        # shortcut: one sim cell per pixel up to 64 px; bigger panels simulate at a coarser scale (cost is per op, not per pixel)
        self._scale = max(1, round(max(size) / 64))
        self._area = size
        self._pal = ramp(["#000000", *PALETTES[self.palette][1:]])
        self.restart()

    def restart(self) -> None:
        w, h = (s // self._scale + 2 * RD_MARGIN for s in self._area)
        f, k, du = REACTION_PRESETS[self._preset % len(REACTION_PRESETS)]
        dv = du / 2
        self._kernels = (_spread(du, 1 - du - f, f * RD_ONE),  # U' = U + du·lap U - UV² + f(1 - U)
                         _spread(dv, 1 - dv - f - k, 0))  # V' = V + dv·lap V + UV² - (f + k)V
        rnd = self._rnd
        self._u, self._v = Image.new("I", (w, h), RD_ONE), Image.new("I", (w, h), 0)
        for _ in range(max(3, w * h // 400)):
            x, y = rnd.randrange(RD_MARGIN, w - RD_MARGIN - 3), rnd.randrange(RD_MARGIN, h - RD_MARGIN - 3)
            box = (x, y, x + rnd.randint(2, 3), y + rnd.randint(2, 3))
            self._u.paste(RD_ONE // 2, box)
            self._v.paste(RD_ONE // 2, box)
        self._budget, self._steps, self._still, self._snap = 0.0, 0, 0, None

    def step(self) -> None:
        a, b = self._u.filter(self._kernels[0]), self._v.filter(self._kernels[1])
        r = ImageMath.lambda_eval(lambda e: (e["u"] * e["v"] * e["v"] + RD_ONE * RD_ONE // 2) / (RD_ONE * RD_ONE),
                                  u=self._u, v=self._v)
        self._u = ImageMath.lambda_eval(lambda e: e["a"] - e["r"], a=a, r=r)
        self._v = ImageMath.lambda_eval(lambda e: e["b"] + e["r"], b=b, r=r)
        self._steps += 1

    def _shown(self) -> Image.Image:
        w, h = self._v.size
        return self._v.crop((RD_MARGIN, RD_MARGIN, w - RD_MARGIN, h - RD_MARGIN)).point(
            lambda v: v * (255 * 2.6 / RD_ONE)).convert("L")

    def render(self, size, t):
        self._budget += 60 * self.speed * self.dt  # sim steps per second
        while self._budget >= 1:
            self._budget -= 1
            self.step()
            if self._steps % 60 == 0:  # once a (sim) second: has anything changed?
                now = self._shown()
                moved = self._snap is None or ImageChops.difference(now, self._snap).point(
                    lambda d: 255 if d > 6 else 0).getbbox()
                self._still = 0 if moved else self._still + 1
                self._snap = now
                if self._still >= 4 or not now.getbbox():  # settled (shown for a few seconds) or died out
                    self._restarts += 1
                    self._preset += 1
                    self.restart()
        return _colorize(self._shown().resize(size, Image.Resampling.BICUBIC), self._pal)
