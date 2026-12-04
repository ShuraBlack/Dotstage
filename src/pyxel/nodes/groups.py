"""Widgets built from primitives, and the Scene root."""

from __future__ import annotations

import time
from typing import Any, Literal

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
    shadow: str | None = Field(None, description="1px shadow color for text on images")

    def build(self, ctx, size):
        w, h = size
        tx = {"left": self.padding, "right": w - self.padding}.get(self.align, w // 2)
        ty = max(0, (h - _text_height(ctx, self.font)) // 2)
        return [
            Rect(w=w, h=h, fill=self.background, outline=self.border,
                 width=self.border_width if self.border else 0, radius=self.radius),
            Text(x=tx, y=ty, text=self.text, font=self.font, color=self.color,
                 align=self.align, update_hz=self.update_hz, shadow=self.shadow),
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
    shadow: str | None = Field(None, description="1px shadow color for text on images")

    _start: float = PrivateAttr(0.0)
    _width: int = PrivateAttr(0)

    def build(self, ctx, size):
        ty = max(0, (size[1] - _text_height(ctx, self.font)) // 2)
        self._start = time.monotonic()
        self._width = size[0]
        return [Text(y=ty, text=self.text, font=self.font, color=self.color, update_hz=1,
                     shadow=self.shadow) for _ in range(2)]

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
    shadow: str | None = Field(None, description="1px shadow color for text on images")

    def build(self, ctx, size):
        x = {"left": 0, "right": size[0]}.get(self.align, size[0] // 2)
        y = max(0, (size[1] - _text_height(ctx, self.font)) // 2)
        return [Text(x=x, y=y, text="", font=self.font, color=self.color, align=self.align,
                     shadow=self.shadow)]

    def update(self, now, ctx):
        text = time.strftime(self.format)
        if self._parts and self._parts[0].text != text:
            self._parts[0].text = text


@register("date")
class Date(Clock):
    format: str = "%d.%m.%Y"


@register("notification_list")
class NotificationList(Widget):
    """Latest notifications, one per line: "HH:MM title" in the notification's color."""

    font: str = ""
    lines: int = Field(3, ge=1, le=20)
    show_time: bool = True
    update_hz: float = Field(1, ge=0)
    empty_text: str = "Keine Nachrichten"

    _seen: int = PrivateAttr(-1)

    def build(self, ctx, size):
        line_h = max(1, _text_height(ctx, self.font) + 1)
        items = ctx.data.get("notify._list") or []
        if not items:
            return [Text(text=self.empty_text, font=self.font, color="#666666")]
        return [
            Text(y=i * line_h, font=self.font, color=item.get("color", "#ffffff"),
                 text=(f"{item.get('time', '')} " if self.show_time else "")
                 + item.get("title", "").replace("{", "(").replace("}", ")"))
            for i, item in enumerate(items[: self.lines])
        ]

    def update(self, now, ctx):
        items = ctx.data.get("notify._list") or []
        newest = items[0].get("id", 0) if items else 0
        if newest != self._seen:
            self._seen = newest
            self._built = False  # rebuild the lines next tick


@register("data_list")
class DataList(Widget):
    """Lines from a list in the data store, e.g. key "calendar._events" with
    format "{when} {title}". Each item's own "color" wins over the widget color."""

    key: str = "calendar._events"
    format: str = "{when} {title}"
    font: str = ""
    color: str = "#ffffff"
    lines: int = Field(3, ge=1, le=20)
    update_hz: float = Field(1, ge=0)
    empty_text: str = "-"

    _seen: Any = PrivateAttr(None)

    def build(self, ctx, size):
        line_h = max(1, _text_height(ctx, self.font) + 1)
        items = ctx.data.get(self.key) or []
        if not items:
            return [Text(text=self.empty_text, font=self.font, color="#666666")]
        out = []
        for i, item in enumerate(items[: self.lines]):
            fields = item if isinstance(item, dict) else {"value": item}
            line = bind(self.format, {k: str(v).replace("{", "(") for k, v in fields.items()})
            out.append(Text(y=i * line_h, text=line, font=self.font,
                            color=fields.get("color") or self.color))
        return out

    def update(self, now, ctx):
        items = ctx.data.get(self.key)
        if items is not self._seen:  # services publish a new list object on every change
            self._seen = items
            self._built = False


@register("scene")
class Scene(Group):
    """Root of what is on screen. duration is the default time in the playlist."""

    background: str = "#000000"
    duration: float = Field(10, gt=0)

    def draw_background(self, img, draw, ctx):
        draw.rectangle((0, 0, img.width, img.height), fill=self.background)

