"""Render loop in its own thread. Only this thread ticks and draws nodes."""

from __future__ import annotations

import logging
import threading
import time

from PIL import Image

from .nodes import Context, Scene
from .scenes import SceneManager

log = logging.getLogger(__name__)


class Engine:
    def __init__(self, display, scenes: SceneManager, ctx: Context, fps: int = 60):
        self.display = display
        self.scenes = scenes
        self.ctx = ctx
        self.period = 1 / max(1, fps)
        self.size = (display.width, display.height)
        self.frame = Image.new("RGB", self.size)  # last frame shown, read by the web preview
        self.frame_id = 0
        self._scene: Scene | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="pyxel-engine", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def step(self, now: float) -> bool:
        """One tick. True if a new frame went to the display."""
        scene = self.scenes.current(now)
        if scene is None:
            return False
        if scene is not self._scene:
            scene.reset()  # fresh timers and a full redraw for the incoming scene
            self._scene = scene
        if not scene.tick(now, self.ctx, self.size):
            return False
        frame = scene._layer.convert("RGB")
        self.display.show(frame)
        self.frame = frame
        self.frame_id += 1
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            start = time.monotonic()
            try:
                self.step(start)
            except Exception:
                log.exception("engine step failed")
                self._stop.wait(1)  # don't spin on a persistent error
            self._stop.wait(max(0.0, self.period - (time.monotonic() - start)))
