"""Notifications: pushed via webhook (POST /api/notify), the UI or a mod.

Each one updates the data keys notify.count / notify.last_title / notify.last_text /
notify.last_color / notify.last_time and notify._list (newest first) and can pop up as an overlay.
The overlay is the saved scene with id "notification" if it exists, else a built-in one,
so its look is editable in the scene editor.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from .nodes import from_dict

if TYPE_CHECKING:
    from .app import App

MAX_KEPT = 20

DEFAULT_OVERLAY = {
    "type": "scene",
    "name": "Benachrichtigung",
    "background": "#000000",
    "children": [
        {"type": "rect", "w": 0, "h": 0, "outline": "{notify.last_color}", "fill": None},
        {"type": "label", "text": "{notify.last_title}", "h": 14, "color": "#ffffff", "padding": 2},
        {"type": "scrolling_text", "text": "{notify.last_text}", "x": 1, "y": 15, "h": 15, "speed": 25,
         "color": "#ffdd66"},
    ],
}


class Notification(BaseModel):
    title: str = Field(max_length=200)
    text: str = Field("", max_length=1000)
    color: str = Field("#ffaa00", pattern=r"^#[0-9a-fA-F]{3,8}$")
    duration: float = Field(10, ge=0, le=600, description="overlay seconds, 0 = no overlay")


class NotificationCenter:
    def __init__(self, app: App):
        self.app = app
        self.items: list[dict] = []
        self.count = 0
        self._publish()

    def push(self, note: Notification) -> None:
        self.count += 1
        item = {**note.model_dump(), "time": time.strftime("%H:%M"), "id": self.count}
        self.items = [item, *self.items][:MAX_KEPT]
        self._publish()
        if note.duration:
            scenes = self.app.scenes
            custom = scenes.scenes.get("notification")
            # always a fresh object: the engine then restarts it even if an overlay is showing
            overlay = from_dict(custom.model_dump() if custom else DEFAULT_OVERLAY)
            scenes.show_overlay(overlay, note.duration, time.monotonic())

    def clear(self) -> None:
        self.items = []
        self._publish()

    def _publish(self) -> None:
        last = self.items[0] if self.items else {}
        self.app.ctx.data.update({
            "notify.count": len(self.items),
            "notify.last_title": last.get("title", ""),
            "notify.last_text": last.get("text", ""),
            "notify.last_color": last.get("color", "#ffaa00"),
            "notify.last_time": last.get("time", ""),
            "notify._list": self.items,
        })

