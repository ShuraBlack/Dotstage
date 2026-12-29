"""Leaf nodes that draw directly onto their parent's layer. Colors are any Pillow color string."""

from __future__ import annotations

import weakref
from functools import lru_cache
from typing import Literal

from PIL import Image, ImageColor, ImageDraw, ImageOps
from pydantic import Field, PrivateAttr

from .base import MAX_PX, Context, Node, bind, register
from .decor import paint, scale_mask


def color(value: str | None, ctx: Context) -> str | None:
    """Colors may use placeholders too, e.g. "{notify.last_color}"; invalid -> magenta."""
    if not value or "{" not in value:
        return value
    bound = bind(value, ctx.data)
    try:
        ImageColor.getrgb(bound)
    except ValueError:
        return "#ff00ff"
    return bound


@register("pixel")
class Pixel(Node):
    color: str = "#ffffff"

    def draw(self, img, draw, ctx):
        draw.point((self.x, self.y), fill=color(self.color, ctx))

    def bounds(self, ctx, parent):
        return (self.x, self.y, 1, 1)


@register("line")
class Line(Node):
    x2: int = 0
    y2: int = 0
    color: str = "#ffffff"
    width: int = Field(1, ge=1, le=MAX_PX)

    def draw(self, img, draw, ctx):
        draw.line((self.x, self.y, self.x2, self.y2), fill=color(self.color, ctx), width=self.width)

    def bounds(self, ctx, parent):
        x, y = min(self.x, self.x2), min(self.y, self.y2)
        return (x, y, abs(self.x2 - self.x) + 1, abs(self.y2 - self.y) + 1)


@register("rect")
class Rect(Node):
    """w/h of 0 = up to the parent's edge."""

    w: int = Field(8, ge=0, le=MAX_PX)
    h: int = Field(8, ge=0, le=MAX_PX)
    fill: str | None = None
    outline: str | None = "#ffffff"
    width: int = Field(1, ge=0, le=MAX_PX)
    radius: int = Field(0, ge=0, le=MAX_PX)

    def draw(self, img, draw, ctx):
        w, h = self.w or img.width - self.x, self.h or img.height - self.y
        box = (self.x, self.y, self.x + w - 1, self.y + h - 1)
        self._draw_box(draw, box, ctx)

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def _draw_box(self, draw, box, ctx):
        draw.rounded_rectangle(
            box, radius=self.radius, fill=color(self.fill, ctx), outline=color(self.outline, ctx),
            width=self.width,
        )


@register("circle")
class Circle(Node):
    """(x, y) is the center, like DrawCircle in rpi-rgb-led-matrix."""

    r: int = Field(4, ge=0, le=MAX_PX)
    fill: str | None = None
    outline: str | None = "#ffffff"
    width: int = Field(1, ge=0, le=MAX_PX)

    def draw(self, img, draw, ctx):
        box = (self.x - self.r, self.y - self.r, self.x + self.r, self.y + self.r)
        self._ellipse(draw, box, ctx)

    def bounds(self, ctx, parent):
        return (self.x - self.r, self.y - self.r, 2 * self.r + 1, 2 * self.r + 1)

    def _ellipse(self, draw, box, ctx):
        draw.ellipse(box, fill=color(self.fill, ctx), outline=color(self.outline, ctx), width=self.width)


@register("polygon")
class Polygon(Node):
    """points are relative to (x, y)."""

    points: list[tuple[int, int]] = [(0, 0), (4, 0), (2, 4)]
    fill: str | None = None
    outline: str | None = "#ffffff"
    width: int = Field(1, ge=0, le=MAX_PX)

    def draw(self, img, draw, ctx):
        pts = self._points()
        self._poly(draw, pts, ctx)

    def _points(self):
        return [(self.x + px, self.y + py) for px, py in self.points] or [(self.x, self.y)]

    def bounds(self, ctx, parent):
        xs, ys = [p[0] for p in self._points()], [p[1] for p in self._points()]
        return (min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)

    def _poly(self, draw, pts, ctx):
        draw.polygon(pts, fill=color(self.fill, ctx), outline=color(self.outline, ctx), width=self.width)


@lru_cache(maxsize=8)  # the two copies of a scrolling text share it
def _text_mask(font, text: str, scale: int) -> Image.Image:
    box = font.getbbox(text or " ")
    m = Image.new("L", (max(1, box[2]), max(1, box[3], font.getbbox("Ag")[3])))
    d = ImageDraw.Draw(m)
    d.fontmode = "1"
    d.text((0, 0), text, fill=255, font=font)
    return scale_mask(m, scale)


@register("text")
class Text(Node):
    """Text with data placeholders, e.g. "{weather.temp:.0f}°C". Set update_hz to refresh them."""

    text: str = "Dotstage"
    font: str = ""
    color: str = "#ffffff"
    color2: str | None = Field(None, description="second color: gradient from top to bottom")
    scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
    align: Literal["left", "center", "right"] = "left"  # relative to x
    shadow: str | None = Field(None, description="1px shadow color, keeps text readable on images")

    _shown: str = PrivateAttr("")
    _mask: tuple = PrivateAttr(())

    def update(self, now: float, ctx: Context) -> None:
        shown = bind(self.text, ctx.data)
        if shown != self._shown:
            self._shown = shown
            self.mark_dirty()

    def mask(self, text: str, ctx: Context) -> Image.Image:
        """1-bit shape of the text, enlarged by scale; cached while text and style stay the same."""
        key = (text, self.font, self.scale)
        if not self._mask or self._mask[0] != key:
            self._mask = (key, _text_mask(ctx.font(self.font), text, self.scale))
        return self._mask[1]

    def _width(self, text: str, ctx: Context) -> int:
        return int(ctx.font(self.font).getlength(text)) * self.scale

    def draw(self, img, draw, ctx):
        text = bind(self.text, ctx.data)
        x = self.x
        if self.align != "left":
            # manual alignment: Pillow anchors only work with TrueType, not BDF bitmap fonts
            x -= self._width(text, ctx) // (2 if self.align == "center" else 1)
        if self.scale == 1 and not self.color2:
            font = ctx.font(self.font)
            if self.shadow:
                draw.text((x + 1, self.y + 1), text, fill=color(self.shadow, ctx), font=font)
            draw.text((x, self.y), text, fill=color(self.color, ctx), font=font)
            return
        m = self.mask(text, ctx)
        if self.shadow:
            paint(img, m, x + 1, self.y + 1, color(self.shadow, ctx))
        paint(img, m, x, self.y, color(self.color, ctx), color(self.color2, ctx))

    def bounds(self, ctx, parent):
        text = bind(self.text, ctx.data) or " "
        width = self._width(text, ctx)
        height = ctx.font(self.font).getbbox("Ag")[3] * self.scale
        x = self.x - {"left": 0, "center": width // 2, "right": width}[self.align]
        return (x, self.y, max(1, width), max(1, height))


Fit = Literal["none", "stretch", "cover", "contain"]


def fit_image(src: Image.Image, size: tuple[int, int], fit: str) -> Image.Image:
    """Scale to size: stretch, cover (crop) or contain (letterbox). Smooth when shrinking photos,
    hard pixels when enlarging pixel art."""
    if fit == "none" or src.size == size:
        return src
    shrink = src.width > size[0] or src.height > size[1]
    method = Image.Resampling.LANCZOS if shrink else Image.Resampling.NEAREST
    if fit == "cover":
        return ImageOps.fit(src, size, method)
    if fit == "contain":
        inner = ImageOps.contain(src, size, method)
        out = Image.new("RGBA", size)
        out.paste(inner, ((size[0] - inner.width) // 2, (size[1] - inner.height) // 2))
        return out
    return src.resize(size, method)


@register("image")
class ImageNode(Node):
    """Image from the asset manager. fit "none" keeps the original size; otherwise it is scaled to
    w x h (0 = parent size)."""

    asset: str = ""
    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(0, ge=0, le=MAX_PX)
    fit: Fit = "stretch"

    _fitted: dict = PrivateAttr(default_factory=dict)  # id(source) -> scaled copy

    def source(self, ctx: Context) -> Image.Image | None:
        return ctx.image(self.asset)

    def scaled(self, src: Image.Image, parent: tuple[int, int]) -> Image.Image:
        size = (self.w or parent[0], self.h or parent[1])
        if self.fit == "none" or src.size == size:
            return src
        key = (id(src), size, self.fit)
        hit = self._fitted.get(key)
        if hit is None or hit[0]() is not src:  # weak, so the asset cache can free src; its id may be reused
            if len(self._fitted) > 400:  # GIFs have one entry per frame; don't grow forever
                self._fitted.clear()
            hit = self._fitted[key] = (weakref.ref(src), fit_image(src, size, self.fit))
        return hit[1]

    def bounds(self, ctx, parent):
        src = self.source(ctx)
        if self.fit == "none" and src is not None:
            return (self.x, self.y, *src.size)
        return (self.x, self.y, self.w or parent[0], self.h or parent[1])

    def draw(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: Context) -> None:
        src = self.source(ctx)
        if src is not None:
            img.alpha_composite(self.scaled(src, img.size), (self.x, self.y))


@register("gif")
class Gif(ImageNode):
    """Animated GIF/WebP; frame timing comes from the file."""

    update_hz: float = Field(30, ge=0)

    _t0: float | None = PrivateAttr(None)
    _frame: int = PrivateAttr(0)

    def reset(self) -> None:
        super().reset()
        self._t0 = None

    def update(self, now: float, ctx: Context) -> None:
        frames = ctx.frames(self.asset)
        if not frames:
            return
        if self._t0 is None:
            self._t0 = now
        t = (now - self._t0) % sum(d for _, d in frames)
        index = 0
        for index, (_, duration) in enumerate(frames):  # noqa: B007 - index used after loop
            if t < duration:
                break
            t -= duration
        if index != self._frame:
            self._frame = index
            self.mark_dirty()

    def source(self, ctx: Context) -> Image.Image | None:
        frames = ctx.frames(self.asset)
        return frames[self._frame % len(frames)][0] if frames else None
