"""Charts: line, area or bar graph of a list from a service or of a value over time."""

from __future__ import annotations

import math
from typing import Any, Literal

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from .base import MAX_PX, Context, Node, bind, register
from .decor import paint, rgba
from .primitives import color


def numbers(items: Any, field: str = "") -> list[float]:
    """Numbers from a list of numbers or of dicts (field); entries that aren't numbers are skipped."""
    out = []
    for item in items if isinstance(items, list | tuple) else []:
        v = item.get(field) if isinstance(item, dict) else item
        if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v):
            out.append(float(v))
    return out


@register("graph")
class Graph(Node):
    """Chart of a list from the data store (key, e.g. "weather._hourly", with field "temp" for lists
    of objects) or of a single value over time (value, e.g. "{system.cpu_temp}", sampled every
    `every` seconds while the scene is shown). w of 0 = to the parent's edge."""

    key: str = ""
    field: str = ""
    value: str = ""
    every: float = Field(10, gt=0, description="seconds between samples of value")
    points: int = Field(32, ge=2, le=512, description="points shown: the latest of a history, the next ones of a forecast")
    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(12, ge=1, le=MAX_PX)
    style: Literal["area", "line", "bars"] = "area"
    color: str = "#ffb224"
    color2: str | None = Field(None, description="bars: gradient to this color at the bottom; area: fill color")
    min: float | None = Field(None, description="empty = lowest value")
    max: float | None = Field(None, description="empty = highest value")
    update_hz: float = Field(1, ge=0)

    _history: list[float] = PrivateAttr(default_factory=list)
    _sampled: float = PrivateAttr(-1e9)
    _series: tuple[float, ...] = PrivateAttr(())

    def reset(self) -> None:
        super().reset()
        self._sampled = -1e9  # sample right away when the scene comes back

    def update(self, now: float, ctx: Context) -> None:
        if self.value:
            if now - self._sampled >= self.every:
                self._sampled = now
                try:
                    self._history = [*self._history, float(bind(self.value, ctx.data))][-self.points:]
                except ValueError:
                    pass  # "--" while the service has no data yet
            series = tuple(self._history)
        else:
            items = numbers(ctx.data.get(self.key), self.field)
            # shortcut: lists run forward from now unless their key says "history"; add a field if a
            # service needs it otherwise
            series = tuple(items[-self.points:] if "history" in self.key else items[:self.points])
        if series != self._series:
            self._series = series
            self.mark_dirty()

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h)

    def draw(self, img, draw, ctx):
        series = self._series
        if not series:
            return
        w, h = self.w or img.width - self.x, self.h
        lo = min(series) if self.min is None else self.min
        hi = max(series) if self.max is None else self.max
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1

        def y_of(v: float) -> int:
            return round((h - 1) * (1 - (min(max(v, lo), hi) - lo) / (hi - lo)))

        mask = Image.new("L", (w, h))
        md = ImageDraw.Draw(mask)
        c1, c2 = color(self.color, ctx), color(self.color2, ctx)
        if self.style == "bars":
            step = w / len(series)
            for i, v in enumerate(series):
                x0, x1 = round(i * step), round((i + 1) * step) - (2 if step >= 3 else 1)
                md.rectangle((x0, y_of(v), max(x0, x1), h - 1), fill=255)
            paint(img, mask, self.x, self.y, c1, c2)
            return
        n = len(series)
        pts = [(round(i * (w - 1) / max(1, n - 1)), y_of(v)) for i, v in enumerate(series)]
        if n == 1:
            pts.append((w - 1, pts[0][1]))
        if self.style == "area":
            md.polygon([*pts, (pts[-1][0], h - 1), (pts[0][0], h - 1)], fill=255)
            # area: color2 (or the line color, translucent) fading out towards the bottom
            r, g, b, a = rgba(c2 or c1)
            top = f"#{r:02x}{g:02x}{b:02x}"
            paint(img, mask, self.x, self.y, f"{top}{0x66 if a == 255 and not c2 else a:02x}", f"{top}08")
            mask = Image.new("L", (w, h))
            md = ImageDraw.Draw(mask)
        md.line(pts, fill=255)
        paint(img, mask, self.x, self.y, c1)
