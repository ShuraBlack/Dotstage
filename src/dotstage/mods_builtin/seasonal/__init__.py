"""Seasonal scenes: a pixel Advent wreath whose candles follow the Advent Sundays, plus templates
for Advent, New Year's Eve (countdown, then fireworks) and birthdays from an iCal calendar.

The wreath is drawn once per size and candle count; each frame only adds the flames (a few pixels
and a small glow per candle), so it costs next to nothing on a Pi 3.
"""

from __future__ import annotations

import datetime as dt
import math
import random

from PIL import Image, ImageDraw, ImageFilter
from pydantic import Field, PrivateAttr

from dotstage.nodes.base import Node
from dotstage.nodes.decor import rgba


def advent_candles(day: dt.date) -> int:
    """Lit candles on this day: one more each Advent Sunday (the 4th is the last Sunday before
    Dec 25), all four from the 4th Advent through Jan 6, none from Jan 7 until the 1st Advent."""
    if day.month == 1:
        return 4 if day.day <= 6 else 0
    xmas = dt.date(day.year, 12, 25)
    first = xmas - dt.timedelta(days=(xmas.weekday() + 1) % 7 or 7) - dt.timedelta(weeks=3)
    return 0 if day < first else min(4, 1 + (day - first).days // 7)


def _shade(color: str, f: float) -> tuple[int, int, int, int]:
    r, g, b, a = rgba(color)
    return (min(255, round(r * f)), min(255, round(g * f)), min(255, round(b * f)), a)


class AdventWreath(Node):
    """Advent wreath of fir with ribbons and four candles. The number of lit candles follows the
    date (see advent_candles) unless `candles` is 0-4. w/h of 0 = to the parent's edge."""

    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    candles: int = Field(-1, ge=-1, le=4, description="lit candles; -1 = by date (Advent Sundays)")
    candle_color: str = "#c81e32"
    fir_color: str = "#1d6a2c"
    ribbon_color: str = "#e8b23a"
    update_hz: float = Field(12, ge=0)  # flame flicker

    _lit: int = PrivateAttr(0)
    _base: tuple = PrivateAttr(())  # (key, wreath image, candle tops [(x, y, width)] in lighting order)
    _glow: Image.Image | None = PrivateAttr(None)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def update(self, now, ctx):
        lit = self.candles if self.candles >= 0 else advent_candles(dt.date.today())
        if lit != self._lit or lit:  # lit flames flicker every frame
            self._lit = lit
            self.mark_dirty()

    def _wreath(self, w: int, h: int) -> tuple[Image.Image, list[tuple[int, int, int]]]:
        """The still picture, and where each candle's wick is."""
        img = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(img)
        rnd = random.Random(w * 1000 + h)  # same needles every time
        th = max(3.0, w / 9)  # ring thickness
        cw = max(2, round(w / 15))  # candle width
        ch = max(4, min(round(w * 0.2), round(h * 0.3)))  # candle height
        rx = w / 2 - th / 2 - 0.5
        ry = max(2.0, min(rx * 0.36, (h - ch - th - 6) / 2))
        cx, cy = (w - 1) / 2, h - ry - th / 2 - 1
        items: list[tuple[float, int, tuple]] = []  # (depth, kind, data), drawn back to front
        n = int(2 * math.pi * rx / (th * 0.45))
        for i in range(n):  # fir: overlapping tufts, darker at the back
            a = 2 * math.pi * i / n + rnd.uniform(-0.05, 0.05)
            x, y = cx + rx * math.cos(a), cy - ry * math.sin(a)
            items.append((y, 0, (x, y, 0.75 - 0.25 * math.sin(a))))
        for k, deg in enumerate((200, 110, 20, 290)):  # candles in lighting order, clockwise from above
            a = math.radians(deg)
            items.append((cy - ry * math.sin(a) + 0.5, 1, (k, round(cx + rx * math.cos(a) - (cw - 1) / 2), cy - ry * math.sin(a))))
        for deg in (155, 65, 335, 245):  # ribbons around the ring between the candles
            a = math.radians(deg)
            items.append((cy - ry * math.sin(a) + 1, 2, (cx + rx * math.cos(a), cy - ry * math.sin(a), math.sin(a) < 0)))
        tops: list[tuple[int, int, int]] = [(0, 0, 0)] * 4
        body, side = rgba(self.candle_color), _shade(self.candle_color, 0.6)
        ribbon, ribbon_dark = rgba(self.ribbon_color), _shade(self.ribbon_color, 0.6)
        for _, kind, data in sorted(items, key=lambda i: i[0]):
            if kind == 0:
                x, y, f = data
                r = th / 2
                d.ellipse((x - r, y - r * 0.8, x + r, y + r * 0.8), fill=_shade(self.fir_color, f))
                for _ in range(2):  # lighter needles
                    d.point((x + rnd.uniform(-r, r), y + rnd.uniform(-r * 0.8, r * 0.4)),
                            fill=_shade(self.fir_color, f * rnd.choice((1.5, 1.9))))
            elif kind == 1:
                k, x, base = data
                top = round(base) - ch
                d.rectangle((x, top, x + cw - 1, round(base)), fill=body)
                if cw > 2:
                    d.line((x + cw - 1, top, x + cw - 1, round(base)), fill=side)  # shaded right edge
                d.point((x + cw // 2, top - 1), fill=(70, 50, 40, 255))  # wick
                tops[k] = (x + cw // 2, top - 1, cw)
            else:
                x, y, front = data
                r = th / 2
                d.line((x - 1, y - r * 0.8, x + 1, y + r * 0.8), fill=ribbon_dark, width=2)
                if front:  # a bow on the front ribbons
                    d.polygon([(x - r - 1, y - 2), (x, y), (x - r - 1, y + 1)], fill=ribbon)
                    d.polygon([(x + r + 1, y - 2), (x, y), (x + r + 1, y + 1)], fill=ribbon)
                    d.point((x, y), fill=ribbon_dark)
        return img, tops

    def draw(self, img, draw, ctx):
        w, h = self.w or img.width - self.x, self.h or img.height - self.y
        if w < 8 or h < 8:
            return
        key = (w, h, self.candle_color, self.fir_color, self.ribbon_color)
        if not self._base or self._base[0] != key:
            self._base = (key, *self._wreath(w, h))
            r = max(3, w // 10)  # warm halo around a flame, faded a bit per frame
            glow = Image.new("L", (4 * r, 4 * r))
            ImageDraw.Draw(glow).ellipse((r, r, 3 * r - 1, 3 * r - 1), fill=90)
            self._glow = glow.filter(ImageFilter.GaussianBlur(r / 2))
        _, base, tops = self._base
        img.alpha_composite(base, (self.x, self.y))
        rnd = self._rnd
        halo = Image.new("RGBA", self._glow.size, (255, 150, 40, 0))
        for x, y, cw in tops[: self._lit]:
            x, y = self.x + x, self.y + y
            f = rnd.uniform(0.7, 1.0)  # the halo breathes a little
            halo.putalpha(self._glow.point([int(v * f) for v in range(256)]))
            img.alpha_composite(halo, (x - halo.width // 2, y - halo.height // 2 - 1))
            tall = 2 + (cw > 2) + (rnd.random() < 0.6)  # flame height in pixels
            lean = rnd.choice((-1, 0, 0, 1)) if tall > 2 else 0
            draw.line((x, y - 1, x, y - tall + 1), fill=(255, 245, 200))  # bright core above the wick
            draw.point((x + lean, y - tall), fill=(255, 170, 40))  # tip sways
            if cw > 2:  # wider candles: a fuller flame
                draw.point((x - 1, y - 2), fill=(255, 120, 30))
                draw.point((x + 1, y - 2), fill=(255, 120, 30))


def setup(api) -> None:
    api.register_node("advent_wreath")(AdventWreath)
