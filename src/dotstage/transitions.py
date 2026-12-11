"""Scene transitions: (old frame, new frame, t in 0..1) -> mixed frame, all RGB, same size.

The engine freezes the last frame of the outgoing scene and keeps the incoming scene running, so
animated scenes stay alive during the transition. Mods add their own with api.register_transition.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

from PIL import Image, ImageChops

Transition = Callable[[Image.Image, Image.Image, float], Image.Image]
TRANSITIONS: dict[str, Transition] = {}


def register_transition(name: str) -> Callable[[Transition], Transition]:
    def deco(fn: Transition) -> Transition:
        TRANSITIONS[name] = fn
        return fn

    return deco


def ease(t: float) -> float:
    """Cubic ease-in-out: slow start and end look smoother on a coarse LED grid."""
    t = min(1.0, max(0.0, t))
    return 4 * t**3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


@register_transition("fade")
def fade(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    return Image.blend(a, b, t)


def _slide(dx: int, dy: int) -> Transition:
    """The new scene pushes the old one out in direction (dx, dy)."""

    def slide(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
        w, h = a.size
        ox, oy = round(dx * w * t), round(dy * h * t)
        out = Image.new("RGB", a.size)
        out.paste(a, (ox, oy))
        out.paste(b, (ox - dx * w, oy - dy * h))
        return out

    return slide


for _name, _d in {"slide-left": (-1, 0), "slide-right": (1, 0), "slide-up": (0, -1), "slide-down": (0, 1)}.items():
    register_transition(_name)(_slide(*_d))


@register_transition("wipe")
def wipe(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """A soft edge moves from left to right and reveals the new scene."""
    w, h = a.size
    edge = t * (w + 8) - 4
    mask = Image.new("L", (w, 1))
    mask.putdata([max(0, min(255, round((edge - x) * 64))) for x in range(w)])
    return Image.composite(b, a, mask.resize((w, h)))


_NOISE: dict[tuple[int, int], Image.Image] = {}


@register_transition("dissolve")
def dissolve(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """Pixels flip one by one in a fixed random order."""
    if a.size not in _NOISE:
        rnd = random.Random(7)
        noise = Image.new("L", a.size)
        noise.putdata([rnd.randrange(255) for _ in range(a.size[0] * a.size[1])])
        _NOISE[a.size] = noise
    level = t * 255
    return Image.composite(b, a, _NOISE[a.size].point(lambda v: 255 if v < level else 0))


_RADIUS: dict[tuple[int, int], Image.Image] = {}


@register_transition("iris")
def iris(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """A circle opens from the center and shows the new scene, with a soft edge."""
    w, h = a.size
    if a.size not in _RADIUS:  # distance from the center, 0..250 at the farthest corner
        cx, cy = (w - 1) / 2, (h - 1) / 2
        far = math.hypot(cx, cy) or 1
        dist = Image.new("L", a.size)
        dist.putdata([round(250 * math.hypot(x - cx, y - cy) / far) for y in range(h) for x in range(w)])
        _RADIUS[a.size] = dist
    soft = 1000 / max(w, h)  # about 4 pixels of edge, in distance units
    edge = t * (250 + 2 * soft) - soft
    return Image.composite(b, a, _RADIUS[a.size].point(lambda v: max(0, min(255, round((edge - v) * 255 / soft)))))


def _blocks(img: Image.Image, n: int) -> Image.Image:
    """img in n x n blocks of their average color."""
    if n <= 1:
        return img
    w, h = img.size
    small = img.resize((math.ceil(w / n), math.ceil(h / n)), Image.Resampling.BOX)
    return small.resize((small.width * n, small.height * n), Image.Resampling.NEAREST).crop((0, 0, w, h))


@register_transition("pixelate")
def pixelate(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """The old scene breaks up into big blocks, they change color, and the new scene resolves."""
    n = 1 + round((max(a.size) // 8 - 1) * (1 - abs(2 * t - 1)))  # 1 -> 8 (on 64 px) -> 1
    mix = min(1.0, max(0.0, (t - 0.4) / 0.2))
    return Image.blend(_blocks(a, n), _blocks(b, n), mix)


@register_transition("blinds")
def blinds(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """Venetian blinds: horizontal stripes open from their top edge, the upper ones a little earlier."""
    h = a.height
    s = max(2, h // 8)
    stripes = math.ceil(h / s)
    col = []
    for y in range(h):
        k, i = divmod(y, s)
        local = min(1.0, max(0.0, (t - 0.3 * k / stripes) / 0.7))
        col.append(max(0, min(255, round((local * s - i) * 255))))
    mask = Image.new("L", (1, h))
    mask.putdata(col)
    return Image.composite(b, a, mask.resize(a.size, Image.Resampling.NEAREST))


@register_transition("zoom")
def zoom(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """The new scene grows from the center over the old one, which dims."""
    w, h = a.size
    size = (round(w * t), round(h * t))
    out = a.point(lambda v: round(v * (1 - 0.6 * t)))
    if size[0] and size[1]:
        out.paste(b.resize(size, Image.Resampling.BOX), ((w - size[0]) // 2, (h - size[1]) // 2))
    return out


@register_transition("glitch")
def glitch(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    """A short digital glitch: rows jump sideways, the colors split, bands of the other scene flash in;
    hard cut in the middle."""
    g = 1 - abs(2 * t - 1)  # strength: 0 at both ends, full at the cut
    if g <= 0:
        return (a if t < 0.5 else b).copy()
    w, h = a.size
    src, other = (a, b) if t < 0.5 else (b, a)
    rnd = random.Random(int(t * 16))  # new glitch pattern 16 times per transition, the same for the same t
    dx = max(1, round(g * w / 20))
    r, gr, bl = src.split()
    out = Image.merge("RGB", (ImageChops.offset(r, dx, 0), gr, ImageChops.offset(bl, -dx, 0)))
    for _ in range(1 + round(g * 6)):
        y = rnd.randrange(h)
        y1 = min(h, y + rnd.randint(1, max(1, h // 8)))
        band = (other if rnd.random() < 0.3 * g else out).crop((0, y, w, y1))
        out.paste(ImageChops.offset(band, rnd.randint(-1, 1) * round(g * rnd.uniform(0.1, 0.35) * w), 0), (0, y))
    return out
