"""Filters every element can carry ("filters": [...]), applied in order to what it draws.

Leaves are drawn onto an empty layer first, containers (groups, widgets, the scene) filter their
own layer. Everything is whole-image Pillow work; amounts are clamped so a typo can't stall the Pi.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from PIL import Image, ImageChops, ImageColor, ImageEnhance, ImageFilter, ImageOps
from pydantic import BaseModel, ConfigDict, Field

FilterType = Literal[
    "threshold", "color_key", "outline", "glow", "opacity", "brightness", "contrast", "saturation",
    "hue", "tint", "invert", "posterize", "pixelate", "blur",
]
# amount when none is given; the unit depends on the filter (see the docs table)
DEFAULTS = {
    "threshold": 64, "color_key": 40, "outline": 1, "glow": 2, "opacity": 50, "brightness": 150,
    "contrast": 150, "saturation": 0, "hue": 90, "tint": 100, "invert": 0, "posterize": 3,
    "pixelate": 2, "blur": 1,
}


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: FilterType
    amount: float | None = Field(None, description="strength; meaning and default depend on the type")
    color: str = Field("#000000", description="color_key: the color removed; tint and outline: the color used")


def _rgb(value: str) -> tuple[int, int, int]:
    try:
        return ImageColor.getrgb(value)[:3]
    except ValueError:
        return (255, 0, 255)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _keep_alpha(img: Image.Image, fn: Callable[[Image.Image], Image.Image]) -> Image.Image:
    """Run fn on the colors only."""
    out = fn(img.convert("RGB")).convert("RGBA")
    out.putalpha(img.getchannel("A"))
    return out


def _premultiplied(img: Image.Image, fn: Callable[[Image.Image], Image.Image]) -> Image.Image:
    """Blur/resize with premultiplied alpha, else transparent (black) pixels darken the edges."""
    return fn(img.convert("RGBa")).convert("RGBA")


def _cut(img: Image.Image, keep: Image.Image) -> Image.Image:
    """Make pixels transparent where keep is 0."""
    img.putalpha(ImageChops.multiply(img.getchannel("A"), keep))
    return img


def _threshold(img, a, _c):
    level = int(_clamp(a, 0, 255))
    return _cut(img, img.convert("L").point(lambda v: 255 if v >= level else 0))


def _color_key(img, a, c):
    tol = int(_clamp(a, 0, 255))
    diff = ImageChops.difference(img.convert("RGB"), Image.new("RGB", img.size, _rgb(c)))
    r, g, b = diff.split()
    far = ImageChops.lighter(ImageChops.lighter(r, g), b)  # largest channel difference
    return _cut(img, far.point(lambda v: 255 if v > tol else 0))


def _outline(img, a, c):
    n = int(_clamp(a, 1, 4))
    ring = Image.new("RGBA", img.size, (*_rgb(c), 255))
    ring.putalpha(img.getchannel("A").filter(ImageFilter.MaxFilter(2 * n + 1)))
    return Image.alpha_composite(ring, img)


def _glow(img, a, _c):
    halo = _premultiplied(img, lambda i: i.filter(ImageFilter.GaussianBlur(_clamp(a, 0.5, 6))))
    halo.putalpha(halo.getchannel("A").point(lambda v: min(255, v * 2)))
    return Image.alpha_composite(halo, img)


def _opacity(img, a, _c):
    k = _clamp(a, 0, 100) / 100
    img.putalpha(img.getchannel("A").point(lambda v: int(v * k)))
    return img


def _enhance(cls):
    return lambda img, a, _c: _keep_alpha(img, lambda rgb: cls(rgb).enhance(_clamp(a, 0, 500) / 100))


def _hue(img, a, _c):
    shift = int(a % 360 * 256 / 360)

    def rotate(rgb):
        h, s, v = rgb.convert("HSV").split()
        return Image.merge("HSV", (h.point(lambda x: (x + shift) % 256), s, v)).convert("RGB")

    return _keep_alpha(img, rotate)


def _tint(img, a, c):
    k = _clamp(a, 0, 100) / 100
    return _keep_alpha(img, lambda rgb: Image.blend(
        rgb, ImageOps.colorize(rgb.convert("L"), (0, 0, 0), _rgb(c)), k))


def _pixelate(img, a, _c):
    b = int(_clamp(a, 1, 16))
    return _premultiplied(img, lambda i: i.resize((max(1, i.width // b), max(1, i.height // b)),
                                                  Image.Resampling.BOX).resize(i.size, Image.Resampling.NEAREST))


FILTERS: dict[str, Callable[[Image.Image, float, str], Image.Image]] = {
    "threshold": _threshold,
    "color_key": _color_key,
    "outline": _outline,
    "glow": _glow,
    "opacity": _opacity,
    "brightness": _enhance(ImageEnhance.Brightness),
    "contrast": _enhance(ImageEnhance.Contrast),
    "saturation": _enhance(ImageEnhance.Color),
    "hue": _hue,
    "tint": _tint,
    "invert": lambda img, _a, _c: _keep_alpha(img, ImageOps.invert),
    "posterize": lambda img, a, _c: _keep_alpha(img, lambda rgb: ImageOps.posterize(rgb, int(_clamp(a, 1, 8)))),
    "pixelate": _pixelate,
    "blur": lambda img, a, _c: _premultiplied(img, lambda i: i.filter(ImageFilter.GaussianBlur(_clamp(a, 0, 6)))),
}


def apply_filters(img: Image.Image, filters: list[Filter]) -> Image.Image:
    """RGBA in, RGBA out (may be a new image)."""
    for f in filters:
        img = FILTERS[f.type](img, DEFAULTS[f.type] if f.amount is None else f.amount, f.color)
    return img
