"""Widgets built from primitives, and the Scene root."""

from __future__ import annotations

import time
from typing import Literal

from pydantic import Field, PrivateAttr

from .base import Context, Group, Widget, bind, register
from .primitives import Rect, Text


def _text_height(ctx: Context, font: str) -> int:
    return ctx.font(font).getbbox("Ag")[3]


@register("label")
class Label(Widget):
    """Text in a box with optional background and border. w/h of 0 = parent size."""

    text: str = "Label"
    font: str = ""
    color: str = "#ffffff"
    background: str | None = None
    border: str | None = None
    border_width: int = Field(1, ge=0)
    radius: int = Field(0, ge=0)
    align: Literal["left", "center", "right"] = "center"
    padding: int = Field(1, ge=0)

    def build(self, ctx, size):
        w, h = size
        tx = {"left": self.padding, "right": w - self.padding}.get(self.align, w // 2)
        ty = max(0, (h - _text_height(ctx, self.font)) // 2)
        return [
            Rect(w=w, h=h, fill=self.background, outline=self.border,
                 width=self.border_width if self.border else 0, radius=self.radius),
            Text(x=tx, y=ty, text=self.text, font=self.font, color=self.color,
                 align=self.align, update_hz=self.update_hz),
        ]


@register("scrolling_text")
class ScrollingText(Widget):
    """Marquee. The text is drawn twice so the loop has no hole."""

    text: str = "Hello from Pyxel"
    font: str = ""
    color: str = "#ffffff"
    speed: float = Field(20, gt=0, description="pixels per second")
    gap: int = Field(16, ge=0)
    update_hz: float = Field(30, ge=0)

    _start: float = PrivateAttr(0.0)
    _width: int = PrivateAttr(0)

    def build(self, ctx, size):
        ty = max(0, (size[1] - _text_height(ctx, self.font)) // 2)
        self._start = time.monotonic()
        self._width = size[0]
        return [Text(y=ty, text=self.text, font=self.font, color=self.color, update_hz=1)
                for _ in range(2)]

    def update(self, now, ctx):
        first, second = self._parts
        text_w = int(ctx.font(self.font).getlength(bind(self.text, ctx.data)))
        span = text_w + self.gap
        offset = int((now - self._start) * self.speed) % max(span, 1)
        x = self._width - offset
        if first.x != x:
            first.x = x
            second.x = x - span if x > 0 else x + span


@register("clock")
class Clock(Widget):
    """Local time via strftime, e.g. "%H:%M:%S"."""

    format: str = "%H:%M"
    font: str = ""
    color: str = "#ffffff"
    align: Literal["left", "center", "right"] = "center"
    update_hz: float = Field(1, ge=0)

    def build(self, ctx, size):
        x = {"left": 0, "right": size[0]}.get(self.align, size[0] // 2)
        y = max(0, (size[1] - _text_height(ctx, self.font)) // 2)
        return [Text(x=x, y=y, text="", font=self.font, color=self.color, align=self.align)]

    def update(self, now, ctx):
        text = time.strftime(self.format)
        if self._parts and self._parts[0].text != text:
            self._parts[0].text = text


@register("date")
class Date(Clock):
    format: str = "%d.%m.%Y"


@register("scene")
class Scene(Group):
    """Root of what is on screen. duration is the default time in the playlist."""

    background: str = "#000000"
    duration: float = Field(10, gt=0)

    def draw_background(self, img, draw, ctx):
        draw.rectangle((0, 0, img.width, img.height), fill=self.background)

