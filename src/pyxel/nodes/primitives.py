"""Leaf nodes that draw directly onto their parent's layer. Colors are any Pillow color string."""

from __future__ import annotations

from typing import Literal

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from .base import Context, Node, bind, register


@register("pixel")
class Pixel(Node):
    color: str = "#ffffff"

    def draw(self, img, draw, ctx):
        draw.point((self.x, self.y), fill=self.color)


@register("line")
class Line(Node):
    x2: int = 0
    y2: int = 0
    color: str = "#ffffff"
    width: int = Field(1, ge=1)

    def draw(self, img, draw, ctx):
        draw.line((self.x, self.y, self.x2, self.y2), fill=self.color, width=self.width)


@register("rect")
class Rect(Node):
    w: int = Field(8, ge=1)
    h: int = Field(8, ge=1)
    fill: str | None = None
    outline: str | None = "#ffffff"
    width: int = Field(1, ge=0)
    radius: int = Field(0, ge=0)

    def draw(self, img, draw, ctx):
        box = (self.x, self.y, self.x + self.w - 1, self.y + self.h - 1)
        draw.rounded_rectangle(
            box, radius=self.radius, fill=self.fill, outline=self.outline, width=self.width
        )


@register("circle")
class Circle(Node):
    """(x, y) is the center, like DrawCircle in rpi-rgb-led-matrix."""

    r: int = Field(4, ge=0)
    fill: str | None = None
    outline: str | None = "#ffffff"
    width: int = Field(1, ge=0)

    def draw(self, img, draw, ctx):
        box = (self.x - self.r, self.y - self.r, self.x + self.r, self.y + self.r)
        draw.ellipse(box, fill=self.fill, outline=self.outline, width=self.width)


@register("polygon")
class Polygon(Node):
    """points are relative to (x, y)."""

    points: list[tuple[int, int]] = [(0, 0), (4, 0), (2, 4)]
    fill: str | None = None
    outline: str | None = "#ffffff"
    width: int = Field(1, ge=0)

    def draw(self, img, draw, ctx):
        pts = [(self.x + px, self.y + py) for px, py in self.points]
        draw.polygon(pts, fill=self.fill, outline=self.outline, width=self.width)


@register("text")
class Text(Node):
    """Text with data placeholders, e.g. "{weather.temp:.0f}°C". Set update_hz to refresh them."""

    text: str = "Pyxel"
    font: str = ""
    color: str = "#ffffff"
    align: Literal["left", "center", "right"] = "left"  # relative to x

    _shown: str = PrivateAttr("")

    def update(self, now: float, ctx: Context) -> None:
        shown = bind(self.text, ctx.data)
        if shown != self._shown:
            self._shown = shown
            self.mark_dirty()

    def draw(self, img, draw, ctx):
        text = bind(self.text, ctx.data)
        font = ctx.font(self.font)
        x = self.x
        if self.align != "left":
            # manual alignment: Pillow anchors only work with TrueType, not BDF bitmap fonts
            width = draw.textlength(text, font=font)
            x -= int(width) // (2 if self.align == "center" else 1)
        draw.text((x, self.y), text, fill=self.color, font=font)


@register("image")
class ImageNode(Node):
    """Image from the asset manager, optionally scaled to w x h."""

    asset: str = ""
    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)

    def source(self, ctx: Context) -> Image.Image | None:
        return ctx.image(self.asset)

    def draw(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: Context) -> None:
        src = self.source(ctx)
        if src is None:
            return
        if self.w and self.h and src.size != (self.w, self.h):
            src = src.resize((self.w, self.h), Image.Resampling.NEAREST)
        img.alpha_composite(src, (self.x, self.y))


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
