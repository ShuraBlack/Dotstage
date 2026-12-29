"""Decoration: gradients, pixel icons, progress bars, and EPX upscaling for crisp big text."""

from __future__ import annotations

import time
from functools import cache, lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Literal

from PIL import Image, ImageChops, ImageColor
from pydantic import Field, PrivateAttr, field_validator

from .base import MAX_PX, Context, Node, bind, register


# ---- color helpers ---------------------------------------------------------------------------
def rgba(value: str) -> tuple[int, int, int, int]:
    try:
        return ImageColor.getcolor(value, "RGBA")
    except ValueError:
        return (255, 0, 255, 255)


def to_rgb(value: str) -> tuple[int, int, int]:
    return rgba(value)[:3]


def gradient(size: tuple[int, int], colors: list[str], direction: str = "vertical") -> Image.Image:
    """RGBA gradient through all colors (alpha allowed, e.g. "#00000000" -> "#000000c0")."""
    w, h = max(1, size[0]), max(1, size[1])
    stops = [rgba(c) for c in colors] or [(0, 0, 0, 0)]
    n = {"horizontal": w, "diagonal": w + h - 1}.get(direction, h)

    def at(i: int) -> tuple[int, ...]:
        if len(stops) == 1 or n == 1:
            return stops[0]
        t = i / (n - 1) * (len(stops) - 1)
        k = min(int(t), len(stops) - 2)
        a, b, f = stops[k], stops[k + 1], t - k
        return tuple(round(x + (y - x) * f) for x, y in zip(a, b, strict=True))

    strip = [at(i) for i in range(n)]
    if direction == "horizontal":
        line = Image.new("RGBA", (w, 1))
        line.putdata(strip)
        return line.resize((w, h), Image.Resampling.NEAREST)
    if direction == "diagonal":
        img = Image.new("RGBA", (w, h))
        img.putdata([strip[x + y] for y in range(h) for x in range(w)])
        return img
    col = Image.new("RGBA", (1, h))
    col.putdata(strip)
    return col.resize((w, h), Image.Resampling.NEAREST)


# ---- EPX / Scale2x / Scale3x: enlarge 1-bit masks with smooth diagonals -----------------------
def _around(m: Image.Image):
    """g(dx, dy): the mask's neighbors in that direction, for all pixels at once (outside = empty)."""
    w, h = m.size
    big = Image.new("L", (w + 2, h + 2))
    big.paste(m, (1, 1))
    return lambda dx, dy: big.crop((1 + dx, 1 + dy, 1 + dx + w, 1 + dy + h))


_ne = ImageChops.difference  # masks hold only 0 and 255
_and, _or = ImageChops.darker, ImageChops.lighter


def _eq(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.invert(_ne(a, b))


def _weave(cells: list[Image.Image]) -> Image.Image:
    """Every source pixel becomes k x k pixels, one from each of the k*k cells (row by row)."""
    k = int(len(cells) ** 0.5)
    w, h = cells[0].size
    out = Image.new("L", (w * k, h * k))
    for i, cell in enumerate(cells):
        rows = [bytes(255 * (i == y * k + x) for x in range(k)) * w for y in range(k)]
        out.paste(cell.resize(out.size, Image.Resampling.NEAREST), (0, 0), Image.frombytes("L", out.size, b"".join(rows) * h))
    return out


def _scale2x(m: Image.Image) -> Image.Image:
    g = _around(m)
    a, b, c, d = g(0, -1), g(1, 0), g(-1, 0), g(0, 1)

    def corner(p, q, r, s):  # its two sides agree and the other two do not
        return Image.composite(p, m, _and(_eq(p, q), _and(_ne(p, s), _ne(q, r))))

    return _weave([corner(a, c, b, d), corner(b, a, d, c), corner(c, d, a, b), corner(d, b, c, a)])


def _scale3x(m: Image.Image) -> Image.Image:
    g = _around(m)
    a, b, c, d, f, gg, hh, i = (g(*at) for at in ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)))
    on = _and(_ne(b, hh), _ne(d, f))
    db, bf, dh, hf = _eq(d, b), _eq(b, f), _eq(d, hh), _eq(hh, f)

    def edge(value, first, far1, second, far2):
        return value, _or(_and(first, _ne(m, far1)), _and(second, _ne(m, far2)))

    cells = [(d, db), edge(b, db, c, bf, a), (f, bf),
             edge(d, db, gg, dh, a), (m, on), edge(f, bf, i, hf, c),
             (d, dh), edge(hh, dh, i, hf, gg), (f, hf)]
    return _weave([Image.composite(value, m, _and(on, cond)) for value, cond in cells])


def scale_mask(mask: Image.Image, k: int, smooth: bool = True) -> Image.Image:
    """Enlarge a text/icon mask by k (1-4). smooth: EPX keeps diagonals round instead of stairs."""
    if k <= 1:
        return mask
    if not smooth:
        return mask.resize((mask.width * k, mask.height * k), Image.Resampling.NEAREST)
    mask = mask.point(lambda v: 255 if v >= 128 else 0)
    if k == 3:
        return _scale3x(mask)
    out = _scale2x(mask)
    return _scale2x(out) if k >= 4 else out


def paint(img: Image.Image, mask: Image.Image, x: int, y: int, fill: str,
          fill2: str | None = None) -> None:
    """Fill the mask's shape at (x, y) with a color or a top-to-bottom gradient."""
    left, top = max(0, -x), max(0, -y)  # only the part inside img: a long scrolling text is mostly outside
    right, bottom = min(mask.width, img.width - x), min(mask.height, img.height - y)
    if right <= left or bottom <= top:
        return
    box, size = (left, top, right, bottom), (right - left, bottom - top)
    src = (gradient((size[0], mask.height), [fill, fill2]).crop((0, top, size[0], bottom)) if fill2
           else Image.new("RGBA", size, rgba(fill)))
    layer = Image.new("RGBA", size)
    layer.paste(src, (0, 0), mask.crop(box))
    img.alpha_composite(layer, (x + left, y + top))


# ---- nodes -----------------------------------------------------------------------------------
@register("gradient")
class Gradient(Node):
    """Color gradient over w x h (0 = to the parent's edge). Colors may be transparent, e.g.
    ["#00000000", "#000000d0"] darkens the bottom of a photo so text stays readable."""

    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(0, ge=0, le=MAX_PX)
    colors: list[str] = Field(default_factory=lambda: ["#1d2b64", "#000000"], min_length=1, max_length=6)
    direction: Literal["vertical", "horizontal", "diagonal"] = "vertical"

    _cache: tuple = PrivateAttr(())

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def draw(self, img, draw, ctx):
        from .primitives import color  # placeholders, e.g. "{notify.last_color}"

        size = (self.w or img.width - self.x, self.h or img.height - self.y)
        key = (size, tuple(color(c, ctx) for c in self.colors), self.direction)
        if not self._cache or self._cache[0] != key:
            self._cache = (key, gradient(size, list(key[1]), self.direction))
        img.alpha_composite(self._cache[1], (self.x, self.y))


# 1-bit pixel icons; "#" = set. Keep them small: they sit next to 5-7 px text.
ICONS: dict[str, list[str]] = {
    "bell": ["...##...", "..####..", ".######.", ".######.", ".######.", "########", "........", "...##..."],
    "music": ["..######", "..######", "..#....#", "..#....#", "..#..###", ".##.####", "###..##.", "##......"],
    "calendar": [".#....#.", "########", "########", "#......#", "#.##.#.#", "#......#", "#.#.##.#",
                 "########"],
    "clock": ["..####..", ".#....#.", "#...#..#", "#...#..#", "#...###.", "#......#", ".#....#.",
              "..####.."],
    "home": ["...##...", "..####..", ".######.", "########", ".#....#.", ".#.##.#.", ".#.##.#.", ".######."],
    "mail": ["########", "##....##", "#.#..#.#", "#..##..#", "#......#", "########"],
    "heart": [".##.##.", "#######", "#######", ".#####.", "..###..", "...#..."],
    "thermo": ["..#..", ".#.#.", ".#.#.", ".###.", ".###.", "#####", "#####", ".###."],
    "drop": ["..#..", "..#..", ".###.", "#####", "#####", "#####", ".###."],
    "snow": ["#..#..#", ".#.#.#.", "..###..", "#######", "..###..", ".#.#.#.", "#..#..#"],
    "wind": ["....###.", ".......#", "#######.", "........", "#####...", ".....#..", "...##..."],
    "sun": ["...#...", ".#...#.", "..###..", "#.###.#", "..###..", ".#...#.", "...#..."],
    "moon": ["..##...", ".##....", "##.....", "##.....", "##....#", ".##..##", "..####."],
    "cloud": ["....##...", ".##.####.", "#########", "#########", ".#######."],
    "up": ["..#..", ".###.", "#####", "..#..", "..#.."],
    "down": ["..#..", "..#..", "#####", ".###.", "..#.."],
    "play": ["#....", "###..", "#####", "###..", "#...."],
    "pause": ["##.##", "##.##", "##.##", "##.##", "##.##"],
    "dot": [".##.", "####", "####", ".##."],
}

# All Lucide icons (the web UI's set, ISC) as "lucide:<name>", pre-rendered by scripts/build_icons.py
LUCIDE = Path(str(files("dotstage") / "assets_builtin" / "icons"))
LUCIDE_CELL, LUCIDE_COLS = 48, 64


@cache
def lucide_names() -> dict[str, int]:
    """name -> position in the atlas."""
    return {n: i for i, n in enumerate((LUCIDE / "lucide.txt").read_text(encoding="utf-8").split())}


@cache
def _lucide_atlas() -> Image.Image:
    with Image.open(LUCIDE / "lucide.png") as atlas:
        return atlas.convert("L")


def is_icon(name: str) -> bool:
    return name in ICONS or (name.startswith("lucide:") and name[7:] in lucide_names())


@lru_cache(maxsize=256)
def icon_mask(name: str, size: int = 16) -> Image.Image:
    """Mask of a pixel icon (its own size) or of a Lucide icon at size x size. Do not modify it."""
    if name.startswith("lucide:") and (i := lucide_names().get(name[7:])) is not None:
        x, y = (i % LUCIDE_COLS) * LUCIDE_CELL, (i // LUCIDE_COLS) * LUCIDE_CELL
        cell = _lucide_atlas().crop((x, y, x + LUCIDE_CELL, y + LUCIDE_CELL))
        return cell.resize((size, size), Image.Resampling.BOX)  # averaging the big cell = antialiasing
    rows = ICONS.get(name) or ICONS["dot"]
    mask = Image.new("L", (max(len(r) for r in rows), len(rows)))
    mask.putdata([255 if ch == "#" else 0 for r in rows for ch in r.ljust(mask.width, ".")])
    return mask


@register("icon")
class Icon(Node):
    """Icon in one color (optionally a gradient): one of the small pixel icons or any Lucide icon
    ("lucide:<name>", drawn at size). scale enlarges it."""

    icon: str = Field("bell", description='pixel icon (e.g. "bell") or "lucide:<name>"')
    size: int = Field(16, ge=6, le=48, description="Lucide icons: width and height in pixels")
    color: str = "#ffb224"
    color2: str | None = Field(None, description="second color: gradient from top to bottom")
    scale: int = Field(1, ge=1, le=4)

    @field_validator("icon")
    @classmethod
    def _known(cls, v: str) -> str:
        if not is_icon(v):
            raise ValueError(f"unknown icon {v!r}")
        return v

    def _mask(self) -> Image.Image:
        return scale_mask(icon_mask(self.icon, self.size), self.scale, smooth=False)

    def bounds(self, ctx, parent):
        m = self._mask()
        return (self.x, self.y, m.width, m.height)

    def draw(self, img, draw, ctx):
        from .primitives import color  # placeholders in colors, e.g. "{notify.last_color}"

        paint(img, self._mask(), self.x, self.y, color(self.color, ctx), color(self.color2, ctx))


@register("progress")
class Progress(Node):
    """Bar for a value between min and max: a placeholder like "{system.load}" or a time format
    like "%S" (seconds of the minute). w of 0 = to the parent's edge."""

    value: str = "%S"
    min: float = 0
    max: float = 59
    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(1, ge=1, le=MAX_PX)
    color: str = "#ffb224"
    color2: str | None = Field(None, description="end color: gradient along the bar")
    track: str | None = "#1c1c1c"
    update_hz: float = Field(2, ge=0)

    _ratio: float = PrivateAttr(-1.0)

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h)

    def ratio(self, ctx: Context) -> float:
        timefmt = "%" in self.value and "{" not in self.value
        raw = time.strftime(self.value) if timefmt else bind(self.value, ctx.data)
        try:
            v = float(raw)
        except ValueError:
            return 0.0
        span = self.max - self.min
        return min(1.0, max(0.0, (v - self.min) / span)) if span else 0.0

    def update(self, now: float, ctx: Context) -> None:
        r = self.ratio(ctx)
        if r != self._ratio:
            self._ratio = r
            self.mark_dirty()

    def draw(self, img, draw, ctx):
        w = self.w or img.width - self.x
        if self.track:
            draw.rectangle((self.x, self.y, self.x + w - 1, self.y + self.h - 1), fill=self.track)
        filled = round(w * max(0.0, self._ratio))
        if filled <= 0:
            return
        bar = gradient((w, self.h), [self.color, self.color2 or self.color], "horizontal")
        img.alpha_composite(bar.crop((0, 0, filled, self.h)), (self.x, self.y))
