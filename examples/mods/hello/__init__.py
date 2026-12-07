"""Example mod: a widget and a service. Copy this folder to start your own mod.

Try it without hardware:
    python -m dotstage --data data run --backend preview --mods examples/mods/hello
then add a "dice" service with id "dice" and create a scene from template "hello/bounce".
"""

from __future__ import annotations

import random
from typing import ClassVar

from pydantic import Field, PrivateAttr

from dotstage.nodes.primitives import Text


def setup(api) -> None:
    # A service: fetch() runs every `interval` seconds in the asyncio loop.
    # Returned keys become data keys "<service id>.<key>", e.g. {dice.value}.
    @api.register_service("dice")
    class Dice(api.Service):
        """Rolls a die."""

        help: ClassVar = {
            "en": 'Example service from the [hello '
              'mod](https://github.com/ShuraBlack/Dotstage/tree/main/examples/mods/hello): rolls a die '
              'every `interval` seconds, shown with `{dice.value}`.',
            "de": 'Beispiel-Service aus dem '
              '[hello-Mod](https://github.com/ShuraBlack/Dotstage/tree/main/examples/mods/hello): '
              'würfelt alle `interval` Sekunden, anzeigen mit `{dice.value}`.',
        }

        sides: int = Field(6, ge=2, le=100)
        interval: float = Field(5, ge=1)

        async def fetch(self):
            return {"value": random.randint(1, self.sides)}

    # A widget: build() returns primitives once; update() moves them at update_hz.
    # Every pydantic field shows up as a form field in the scene editor automatically.
    @api.register_node("bouncing_text")
    class BouncingText(api.Widget):
        """Text bouncing around its area (DVD-logo style)."""

        text: str = "Hello!"
        font: str = ""
        color: str = "#ffffff"
        speed: float = Field(12, gt=0, description="pixels per second")
        update_hz: float = Field(30, ge=0)

        _pos: list = PrivateAttr(default_factory=lambda: [0.0, 0.0, 1, 1])  # x, y, dx, dy
        _size: tuple = PrivateAttr((0, 0))
        _last: float | None = PrivateAttr(None)

        def build(self, ctx, size):
            self._size = size
            return [Text(text=self.text, font=self.font, color=self.color, update_hz=1)]

        def update(self, now, ctx):
            text = self._parts[0]
            _, _, tw, th = ctx.font(self.font).getbbox(api.bind(self.text, ctx.data))
            dt = 0 if self._last is None else now - self._last
            self._last = now
            x, y, dx, dy = self._pos
            x, y = x + dx * self.speed * dt, y + dy * self.speed * dt
            if x < 0 or x + tw > self._size[0]:
                dx, x = -dx, min(max(x, 0), max(0, self._size[0] - tw))
            if y < 0 or y + th > self._size[1]:
                dy, y = -dy, min(max(y, 0), max(0, self._size[1] - th))
            self._pos = [x, y, dx, dy]
            if (text.x, text.y) != (int(x), int(y)):
                text.x, text.y = int(x), int(y)
