"""Widgets built from primitives, and the Scene root."""

from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import Field, PrivateAttr

from ..i18n import Lang, strftime
from ..i18n import text as i18n_text
from .base import MAX_PX, Context, Group, Widget, bind, register
from .primitives import Rect, Text


def _text_height(ctx: Context, font: str, scale: int = 1) -> int:
    return ctx.font(font).getbbox("Ag")[3] * scale


@register("label")
class Label(Widget):
    """Text in a box with optional background and border. w/h of 0 = parent size."""

    text: str = "Label"
    font: str = ""
    color: str = "#ffffff"
    color2: str | None = Field(None, description="second color: gradient from top to bottom")
    scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
    background: str | None = None
    border: str | None = None
    border_width: int = Field(1, ge=0)
    radius: int = Field(0, ge=0, le=MAX_PX)
    align: Literal["left", "center", "right"] = "center"
    padding: int = Field(1, ge=0)
    shadow: str | None = Field(None, description="1px shadow color for text on images")

    def build(self, ctx, size):
        w, h = size
        tx = {"left": self.padding, "right": w - self.padding}.get(self.align, w // 2)
        ty = max(0, (h - _text_height(ctx, self.font, self.scale)) // 2)
        return [
            Rect(w=w, h=h, fill=self.background, outline=self.border,
                 width=self.border_width if self.border else 0, radius=self.radius),
            Text(x=tx, y=ty, text=self.text, font=self.font, color=self.color, color2=self.color2,
                 scale=self.scale, align=self.align, update_hz=self.update_hz, shadow=self.shadow),
        ]


@register("scrolling_text")
class ScrollingText(Widget):
    """Marquee. The text is drawn twice so the loop has no hole. Text that fits stays centered
    unless always is set."""

    text: str = "Hello from Dotstage"
    font: str = ""
    color: str = "#ffffff"
    color2: str | None = Field(None, description="second color: gradient from top to bottom")
    scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
    speed: float = Field(20, gt=0, description="pixels per second")
    gap: int = Field(16, ge=0, le=MAX_PX)
    always: bool = Field(False, description="scroll even if the text fits")
    update_hz: float = Field(30, ge=0)
    shadow: str | None = Field(None, description="1px shadow color for text on images")

    _start: float = PrivateAttr(0.0)
    _width: int = PrivateAttr(0)

    def build(self, ctx, size):
        ty = max(0, (size[1] - _text_height(ctx, self.font, self.scale)) // 2)
        self._start = time.monotonic()
        self._width = size[0]
        return [Text(y=ty, text=self.text, font=self.font, color=self.color, color2=self.color2,
                     scale=self.scale, update_hz=1, shadow=self.shadow) for _ in range(2)]

    def update(self, now, ctx):
        first, second = self._parts
        text_w = int(ctx.font(self.font).getlength(bind(self.text, ctx.data))) * self.scale
        if text_w <= self._width and not self.always:
            x, other = (self._width - text_w) // 2, -10_000  # fits: centered, no second copy
        else:
            span = text_w + self.gap
            x = self._width - int((now - self._start) * self.speed) % max(span, 1)
            other = x - span if x > 0 else x + span
        if first.x != x or second.x != other:
            first.x, second.x = x, other


@register("clock")
class Clock(Widget):
    """Local time via strftime, e.g. "%H:%M:%S"; %a/%A/%b/%B are written in lang."""

    format: str = "%H:%M"
    font: str = ""
    color: str = "#ffffff"
    color2: str | None = Field(None, description="second color: gradient from top to bottom")
    scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
    blink: bool = Field(False, description="colon blinks every second")
    lang: Lang = "en"
    align: Literal["left", "center", "right"] = "center"
    update_hz: float = Field(1, ge=0)
    shadow: str | None = Field(None, description="1px shadow color for text on images")

    def build(self, ctx, size):
        x = {"left": 0, "right": size[0]}.get(self.align, size[0] // 2)
        y = max(0, (size[1] - _text_height(ctx, self.font, self.scale)) // 2)
        return [Text(x=x, y=y, text="", font=self.font, color=self.color, color2=self.color2,
                     scale=self.scale, align=self.align, shadow=self.shadow)]

    def update(self, now, ctx):
        t = time.time()
        text = strftime(self.format, self.lang, time.localtime(t))
        if self.blink and int(t) % 2:
            text = text.replace(":", " ")
        if self._parts and self._parts[0].text != text:
            self._parts[0].text = text


@register("date")
class Date(Clock):
    format: str = "%d.%m.%Y"
    update_hz: float = Field(0.2, ge=0)


def _lines(ctx: Context, font: str, rows: list[tuple[str, str, str, str, str | None]], width: int,
           prefix_font: str | None = None, stacked: bool = False) -> list:
    """One entry per row: optional color marker, prefix (e.g. time) in its own color, then text.
    stacked puts the prefix on its own line above the text. Text wider than the row scrolls."""
    prefix_font = font if prefix_font is None else prefix_font
    text_h, prefix_h = _text_height(ctx, font), _text_height(ctx, prefix_font)
    row_h = (prefix_h + 1 + text_h + 3) if stacked else max(text_h, prefix_h) + 2
    out: list = []
    for i, (prefix, prefix_color, text, text_color, marker) in enumerate(rows):
        y, x = i * row_h, 0
        if marker:
            out.append(Rect(y=y, w=2, h=row_h - (3 if stacked else 2), fill=marker, outline=None, width=0))
            x = 4
        ty = y
        if prefix and stacked:
            out.append(Text(x=x, y=y, text=prefix, font=prefix_font, color=prefix_color))
            ty = y + prefix_h + 1
        elif prefix:
            out.append(Text(x=x, y=y + text_h - prefix_h, text=prefix, font=prefix_font, color=prefix_color))
            x += int(ctx.font(prefix_font).getlength(prefix + " "))
        if ctx.font(font).getlength(text) > width - x:
            out.append(ScrollingText(x=x, y=ty, w=max(width - x, 1), h=text_h, text=text, font=font,
                                     color=text_color))
        else:
            out.append(Text(x=x, y=ty, text=text, font=font, color=text_color))
    return out


def _safe(value: Any) -> str:
    return str(value).replace("{", "(").replace("}", ")")  # data must not act as placeholders


@register("notification_list")
class NotificationList(Widget):
    """Latest notifications, one per line: marker in the notification's color, time, title."""

    font: str = ""
    lines: int = Field(3, ge=1, le=20)
    show_time: bool = True
    color: str = "#e8e8e8"
    time_color: str = "#7a7f88"
    time_font: str = "4x6"
    update_hz: float = Field(1, ge=0)
    empty_text: str = Field("", description="shown when there are none; empty = 'No messages' in lang")
    empty_color: str = "#555555"
    lang: Lang = "en"

    _seen: int = PrivateAttr(-1)

    def build(self, ctx, size):
        items = ctx.data.get("notify._list") or []
        if not items:
            return [Text(text=self.empty_text or i18n_text("no_messages", self.lang), font=self.font,
                         color=self.empty_color)]
        return _lines(ctx, self.font, [
            (item.get("time", "") if self.show_time else "", self.time_color, _safe(item.get("title", "")),
             self.color, item.get("color", "#ffffff"))
            for item in items[: self.lines]
        ], size[0], self.time_font)

    def update(self, now, ctx):
        items = ctx.data.get("notify._list") or []
        newest = items[0].get("id", 0) if items else 0
        if newest != self._seen:
            self._seen = newest
            self._built = False  # rebuild the lines next tick


@register("data_list")
class DataList(Widget):
    """Lines from a list in the data store, e.g. key "calendar._events" with prefix "{when}" and
    format "{title}". An item's own "color" wins over the marker color."""

    key: str = "calendar._events"
    format: str = "{title}"
    prefix: str = Field("{when}", description="drawn first in prefix_color, e.g. the time")
    font: str = ""
    prefix_font: str = Field("", description="font of the prefix; empty = same as font")
    stacked: bool = Field(False, description="prefix on its own line above the text")
    color: str = "#ffffff"
    prefix_color: str = "#ffb224"
    marker: str | None = Field(None, description="color of a small bar at the start of each line")
    lines: int = Field(3, ge=1, le=20)
    update_hz: float = Field(1, ge=0)
    empty_text: str = "-"
    empty_color: str = "#555555"

    _seen: Any = PrivateAttr(None)

    def build(self, ctx, size):
        items = ctx.data.get(self.key) or []
        if not items:
            return [Text(text=self.empty_text, font=self.font, color=self.empty_color)]
        rows = []
        for item in items[: self.lines]:
            fields = {k: _safe(v) for k, v in (item if isinstance(item, dict) else {"value": item}).items()}
            marker = (fields.get("color") or self.marker) if self.marker else None
            rows.append((bind(self.prefix, fields), self.prefix_color, bind(self.format, fields),
                         fields.get("color") if not self.marker and fields.get("color") else self.color,
                         marker))
        return _lines(ctx, self.font, rows, size[0], self.prefix_font or self.font, self.stacked)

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
    transition: str | None = Field(None, description="transition into this scene; empty = default from the settings")
    transition_time: float | None = Field(None, ge=0, le=5, description="seconds; empty = default from the settings")

    def draw_background(self, img, draw, ctx):
        draw.rectangle((0, 0, img.width, img.height), fill=self.background)

