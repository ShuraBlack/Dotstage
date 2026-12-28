"""Notifications: pushed via webhook (POST /api/notify), the UI or a mod.

Each one updates the data keys notify.count / notify.last_title / notify.last_text /
notify.last_color / notify.last_time and notify._list (newest first) and can pop up as an overlay.
The overlay is the saved scene with id "notification" if it exists, else a built-in one,
so its look is editable in the scene editor. Several at once take turns (SceneManager.queue_overlay);
notify.last_* then belong to the one on screen.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from .nodes import from_dict

if TYPE_CHECKING:
    from .app import App

MAX_KEPT = 20

def overlay_template(size: tuple[int, int]) -> dict:
    """Built-in look of a notification; a scene with id "notification" replaces it."""
    w, h = size
    tall = h >= w * 0.75
    frame = [
        {"type": "gradient", "colors": ["{notify.last_color}", "#000000", "#000000"], "direction": "diagonal"},
        {"type": "gradient", "colors": ["#000000a0", "#000000a0"]},
        {"type": "rect", "outline": "{notify.last_color}", "w": 0, "h": 0, "radius": 2},
    ]
    if tall:
        body = [
            {"type": "icon", "icon": "bell", "scale": 2, "x": w // 2 - 8, "y": 6, "color": "{notify.last_color}",
             "motion": [{"type": "ring"}]},
            {"type": "scrolling_text", "text": "{notify.last_title}", "font": "6x10", "x": 3, "y": 26, "w": w - 6,
             "h": 10, "speed": 22},
            {"type": "scrolling_text", "text": "{notify.last_text}", "font": "5x7", "x": 3, "y": 39, "w": w - 6,
             "h": 7, "speed": 22, "color": "#c8ccd4"},
            {"type": "label", "text": "{notify.last_time}", "font": "4x6", "y": h - 10, "h": 6, "color": "#7a7f88"},
        ]
    else:
        body = [
            {"type": "icon", "icon": "bell", "x": 3, "y": 3, "color": "{notify.last_color}",
             "motion": [{"type": "ring"}]},
            {"type": "scrolling_text", "text": "{notify.last_title}", "font": "5x7", "x": 13, "y": 3, "w": w - 16,
             "h": 8, "speed": 22},
            {"type": "scrolling_text", "text": "{notify.last_text}", "font": "5x7", "x": 3, "y": 14, "w": w - 6,
             "h": 8, "speed": 22, "color": "#c8ccd4"},
            {"type": "text", "text": "{notify.last_time}", "font": "4x6", "x": w - 3, "y": h - 8, "align": "right",
             "color": "#7a7f88"},
        ]
    return {"type": "scene", "name": "Notification", "children": frame + body}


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
        show_now = True
        if note.duration:
            scenes = self.app.scenes
            custom = scenes.scenes.get("notification")
            # always a fresh object: the engine then restarts it even if an overlay is showing
            size = (self.app.display.width, self.app.display.height)
            overlay = from_dict(custom.model_dump() if custom else overlay_template(size))
            show_now = scenes.queue_overlay(overlay, note.duration, time.monotonic(), lambda: self._publish_last(item))
        self._publish(last=show_now)

    def clear(self) -> None:
        self.items = []
        self.app.scenes.clear_waiting()
        self._publish()

    def _publish(self, last: bool = True) -> None:
        self.app.ctx.data.update({"notify.count": len(self.items), "notify._list": self.items})
        if last:
            self._publish_last(self.items[0] if self.items else {})

    def _publish_last(self, last: dict) -> None:
        self.app.ctx.data.update({
            "notify.last_title": last.get("title", ""),
            "notify.last_text": last.get("text", ""),
            "notify.last_color": last.get("color", "#ffaa00"),
            "notify.last_time": last.get("time", ""),
        })

