"""Media nodes: slideshow (and video, see video.py)."""

from __future__ import annotations

import time
import weakref

from PIL import Image
from pydantic import Field, PrivateAttr

from .base import MAX_PX, Context, Node, register
from .primitives import Fit, fit_image


@register("slideshow")
class Slideshow(Node):
    """Images one after another with a cross-fade. Empty list = all uploaded images."""

    assets: list[str] = []
    interval: float = Field(8, gt=0, description="seconds per image")
    fade: float = Field(1, ge=0, description="cross-fade seconds")
    fit: Fit = "cover"
    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(0, ge=0, le=MAX_PX)
    update_hz: float = Field(20, ge=0)

    _t0: float | None = PrivateAttr(None)
    _state: tuple[int, float] = PrivateAttr((0, 1.0))  # (index, fade progress 0..1)
    _cache: dict = PrivateAttr(default_factory=dict)
    _listed: tuple[float, list[str]] = PrivateAttr((0.0, []))  # (until, names) of the image folder

    def reset(self) -> None:
        super().reset()
        self._t0 = None
        self._listed = (0.0, [])  # new uploads show when the scene comes on

    def names(self, ctx: Context) -> list[str]:
        if self.assets:
            return self.assets
        if not ctx.assets:
            return []
        if time.monotonic() >= self._listed[0]:  # read the folder every few seconds, not 20-40 times a second
            self._listed = (time.monotonic() + 5, ctx.assets.files("images"))
        return self._listed[1]

    def update(self, now: float, ctx: Context) -> None:
        count = len(self.names(ctx))
        if not count:
            return
        if self._t0 is None:
            self._t0 = now
        elapsed = now - self._t0
        index = int(elapsed // self.interval) % count
        into = elapsed % self.interval
        progress = min(1.0, into / self.fade) if self.fade and elapsed >= self.interval else 1.0
        state = (index, round(progress, 2))
        if state != self._state:
            self._state = state
            self.mark_dirty()

    def _image(self, ctx: Context, name: str, size: tuple[int, int]) -> Image.Image | None:
        src = ctx.image(name)
        if src is None:
            return None
        key = (name, size, self.fit)
        hit = self._cache.get(key)
        if hit is None or hit[0]() is not src:  # re-uploaded file -> new source object
            if len(self._cache) > 50:
                self._cache.clear()
            hit = self._cache[key] = (weakref.ref(src), fit_image(src, size, self.fit).convert("RGBA"))
        return hit[1]

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0], self.h or parent[1])

    def draw(self, img, draw, ctx):
        names = self.names(ctx)
        if not names:
            return
        size = (self.w or img.width, self.h or img.height)
        index, progress = self._state
        current = self._image(ctx, names[index % len(names)], size)
        if current is None:
            return
        if progress < 1.0:
            previous = self._image(ctx, names[(index - 1) % len(names)], size)
            if previous is not None and previous.size == current.size:
                current = Image.blend(previous, current, progress)
        img.alpha_composite(current, (self.x, self.y))
