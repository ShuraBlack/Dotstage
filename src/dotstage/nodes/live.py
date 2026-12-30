"""Bases for animated pictures of a service's data (map, sky, energy flow ...); mods build on them."""

from __future__ import annotations

import math
from functools import cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from .base import Node
from .decor import to_rgb


class LiveNode(Node):
    """Subclasses set a default `service` and draw one frame in render(size, now, data) -> RGBA image;
    data holds the service's values without the service prefix."""

    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    service: str
    update_hz: float = Field(10, ge=0)

    _now: float = PrivateAttr(0.0)

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def update(self, now, ctx):
        self._now = now
        self.mark_dirty()

    def draw(self, img, draw, ctx):
        w, h = self.w or img.width - self.x, self.h or img.height - self.y
        if w < 8 or h < 8 or self.x + w <= 0 or self.y + h <= 0:
            return
        prefix = f"{self.service}."
        data = {k[len(prefix):]: v for k, v in ctx.data.items() if k.startswith(prefix)}
        out = self.render((w, h), self._now, data)
        img.alpha_composite(out, (max(0, self.x), max(0, self.y)), (max(0, -self.x), max(0, -self.y)))

    def render(self, size: tuple[int, int], now: float, data: dict[str, Any]) -> Image.Image:
        raise NotImplementedError


NORTH, SOUTH = 84, -60  # the map leaves out the ice: 64x26 px show the world undistorted


@cache
def _land() -> Image.Image:
    """Land = 255, one pixel per degree. Made from Natural Earth 1:110m land (public domain)."""
    with Image.open(Path(__file__).parent.parent / "assets_builtin" / "land.png") as img:
        return img.convert("L")


class WorldMap(LiveNode):
    """World map with day and night and your place; subclasses draw on top in overlay()."""

    land_color: str = "#2f7d4a"
    ocean_color: str = "#0a2348"
    home_color: str = "#3ddc97"

    _map: tuple = PrivateAttr((None, None))  # (key, picture)

    @staticmethod
    def spot(size: tuple[int, int], lat: float, lon: float) -> tuple[int, int]:
        """Pixel of a place; what lies beyond the map's edge sits on the edge."""
        w, h = size
        y = int((NORTH - lat) / (NORTH - SOUTH) * h)
        return int((lon + 180) % 360 / 360 * w), max(0, min(h - 1, y))

    def _world(self, size: tuple[int, int], sun: Any) -> Image.Image:
        sun = tuple(round(v) for v in sun) if sun else None  # the sun moves a degree in 4 minutes
        key = (size, sun, self.land_color, self.ocean_color)
        if self._map[0] != key:
            w, h = size
            land = _land().resize(size, Image.Resampling.BOX).point(lambda v: min(255, v * 3 // 2))
            img = Image.composite(Image.new("RGB", size, to_rgb(self.land_color)),
                                  Image.new("RGB", size, to_rgb(self.ocean_color)), land)
            if sun:
                dec, shade = math.radians(sun[0]), []
                for y in range(h):
                    lat = math.radians(NORTH - (y + 0.5) / h * (NORTH - SOUTH))
                    a, b = math.sin(lat) * math.sin(dec), math.cos(lat) * math.cos(dec)
                    for x in range(w):  # height of the sun: twilight is a soft edge
                        up = a + b * math.cos(math.radians((x + 0.5) / w * 360 - 180 - sun[1]))
                        shade.append(round(255 * max(0.0, min(1.0, 0.5 + 4 * up))))
                mask = Image.new("L", size)
                mask.putdata(shade)
                img = Image.composite(img, img.point(lambda v: v * 3 // 10), mask)
            self._map = (key, img.convert("RGBA"))
        return self._map[1].copy()

    def render(self, size, now, data):
        img = self._world(size, data.get("_sun"))
        top = Image.new("RGBA", size)
        draw = ImageDraw.Draw(top)
        if home := data.get("_home"):
            x, y = self.spot(size, *home)
            pulse(draw, x, y, now / 2, 4, to_rgb(self.home_color))
            draw.point((x, y), fill=(*to_rgb(self.home_color), 255))
        self.overlay(draw, size, now, data)
        img.alpha_composite(top)
        return img

    def overlay(self, draw: ImageDraw.ImageDraw, size: tuple[int, int], now: float, data: dict[str, Any]) -> None:
        raise NotImplementedError


def pulse(draw: ImageDraw.ImageDraw, x: float, y: float, phase: float, radius: float, color: tuple[int, int, int]) -> None:
    """Ring that grows to `radius` and fades out, once per whole number of `phase`."""
    k = phase % 1
    r = 1 + k * (radius - 1)
    draw.ellipse((x - r, y - r, x + r, y + r), outline=(*color, round(220 * (1 - k))))


def sprite(draw: ImageDraw.ImageDraw, rows: tuple[str, ...], x: float, y: float, colors: dict[str, str]) -> None:
    """Pixel art: one letter per pixel, `colors` gives the letters their color; others stay free."""
    fill = {ch: (*to_rgb(c), 255) for ch, c in colors.items()}
    for dy, row in enumerate(rows):
        for dx, ch in enumerate(row):
            if ch in fill:
                draw.point((round(x) + dx, round(y) + dy), fill=fill[ch])


def skyline(draw: ImageDraw.ImageDraw, w: int, ground: int) -> None:
    """Dim houses with a few lit windows as a backdrop, the same ones every time."""
    for i in range(w // 7 + 1):
        x, top = i * 7, ground - round(ground * (0.25 + (i * 37 % 11) / 25))
        draw.rectangle((x, top, x + 5, ground), fill=(26, 31, 48, 255))
        for n, y in enumerate(range(top + 2, ground - 2, 3)):
            if (i * 5 + n * 3) % 4 == 0:
                draw.point((x + 1 + (i + n) % 2 * 2, y), fill=(120, 100, 50, 255))
