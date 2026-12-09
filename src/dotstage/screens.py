"""Built-in screens you can redesign: a scene with the id "boot", "notification", "update",
"wifi-setup", "ip-address" or "idle" replaces the built-in look (boot logo, notification overlay,
"Updating" screen, setup hotspot QR code, new IP address, "Welcome" while no scene can play). They
never play in the normal rotation (see scenes.SCREENS)."""

from __future__ import annotations

import logging
import threading
import time

from .nodes import REGISTRY, from_dict
from .notifications import overlay_template

log = logging.getLogger(__name__)


def idle_template(size: tuple[int, int]) -> dict:
    """Shown while no scene can play (none yet, nothing in its time window): "Welcome" typed out,
    or a clock if the textfx mod is off, so the scene always loads."""
    if "animated_text" not in REGISTRY:
        return {"type": "scene", "name": "Idle",
                "children": [{"type": "clock", "format": "%H:%M:%S", "color": "#ffaa00"}]}
    return {"type": "scene", "name": "Idle", "children": [{
        "type": "animated_text", "text": "Welcome", "font": "6x10", "align": "center",
        "x": size[0] // 2, "y": (size[1] - 10) // 2, "accent": "#ffb224", "animation": "typewriter", "hold": 5,
    }]}


def template(screen: str, size: tuple[int, int]) -> dict:
    """The built-in look as a scene, starting point for your own."""
    w, h = size
    if screen == "idle":
        return idle_template(size)
    if screen == "notification":
        return {**overlay_template(size), "name": "Notification"}
    if screen in ("wifi-setup", "ip-address"):
        from .wifi import hotspot_scene, ip_scene  # wifi imports the scene machinery too

        if screen == "wifi-setup":
            return hotspot_scene(size, "{wifi.hotspot_ssid}", "{wifi.hotspot_password}")
        return ip_scene(size, "{wifi.network}", "{wifi.ip}")
    logo = {"type": "gif", "asset": "dotstage-boot", "fit": "contain"}
    if screen == "boot":
        return {"type": "scene", "name": "Boot", "duration": 4, "children": [logo]}
    font = "6x10" if h >= 64 else "5x7"
    line = 12 if h >= 64 else 9
    text = ({"type": "animated_text", "text": "Updating", "font": font, "align": "center", "x": w // 2,
             "y": h - line, "color": "#ffb224", "accent": "#6b4a10", "animation": "decode", "hold": 3}
            if "animated_text" in REGISTRY else
            {"type": "text", "text": "Updating", "font": font, "align": "center", "x": w // 2, "y": h - line,
             "color": "#ffb224"})
    return {"type": "scene", "name": "Update", "children": [{**logo, "h": h - line - 1}, text]}


class SceneScreen:
    """Plays a scene straight to the display in its own thread, while the engine is not running
    (boot) or holds the display (update). Same interface as BootScreen."""

    def __init__(self, display, scene, ctx, fps: int = 30):
        self.display, self.ctx, self.period = display, ctx, 1 / fps
        self.scene = from_dict(scene.model_dump())  # own copy: the engine may tick the original
        self.size = (display.width, display.height)
        self._started = time.monotonic()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="dotstage-screen", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        self.scene.reset()
        while not self._stop.is_set():
            try:
                if self.scene.tick(time.monotonic(), self.ctx, self.size):
                    self.display.show(self.scene._layer.convert("RGB"))
            except Exception:
                log.exception("screen %r failed", self.scene.name)
                return
            self._stop.wait(self.period)

    def finish(self, max_wait: float = 6.0) -> None:
        """Show it for its duration (at most max_wait seconds in all), then hand the display over."""
        remaining = min(self.scene.duration, max_wait) - (time.monotonic() - self._started)
        if remaining > 0:
            time.sleep(remaining)
        self._stop.set()
        self._thread.join(timeout=2)
