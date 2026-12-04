"""Scene transitions: (old frame, new frame, t in 0..1) -> mixed frame, all RGB, same size.

The engine freezes the last frame of the outgoing scene and keeps the incoming scene running, so
animated scenes stay alive during the transition. Mods add their own with api.register_transition.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from PIL import Image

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
