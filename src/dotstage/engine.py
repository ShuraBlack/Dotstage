"""Render loop in its own thread. Only this thread ticks and draws nodes."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from PIL import Image

from .nodes import Context, Scene
from .scenes import SceneManager
from .transitions import TRANSITIONS, ease

log = logging.getLogger(__name__)
HANG = 30  # seconds one round of the loop may take before the thread counts as stuck


class Engine:
    def __init__(self, display, scenes: SceneManager, ctx: Context, fps: int = 60,
                 transition: Callable[[], tuple[str, float]] = lambda: ("none", 0.0)):
        self.display = display
        self.scenes = scenes
        self.ctx = ctx
        self.period = 1 / max(1, fps)
        self.size = (display.width, display.height)
        self.frame = Image.new("RGB", self.size)  # last frame shown, read by the web preview
        self.frame_id = 0
        self._scene: Scene | None = None
        self._brightness: int | None = None  # of the last frame shown
        self.transition = transition  # () -> (default name, seconds), read live from the settings
        self._trans: tuple | None = None  # (function, frozen old frame, start, seconds)
        self.hold = False  # True while the update screen owns the display
        # live edit: the editor's unsaved scene replaces the playlist while live_ok() (editor open)
        self.live: Scene | None = None
        self.live_ok: Callable[[], bool] = lambda: True
        self._was_live = False
        self.paused = False  # display off: no ticks at all
        self._beat = 0.0  # monotonic time of the last round of the loop
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="dotstage-engine", daemon=True)

    def redraw(self) -> None:
        """Draw the current scene from scratch on the next tick (e.g. a global color changed)."""
        self._scene = None

    def alive(self) -> bool:
        """False if the render thread died or is stuck (the matrix would keep its last frame forever)."""
        return self._thread.is_alive() and time.monotonic() - self._beat < HANG

    def start(self) -> None:
        self._beat = time.monotonic()
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def step(self, now: float) -> bool:
        """One tick. True if a new frame went to the display."""
        if self.live is not None and not self.live_ok():
            self.live = None  # editor closed without switching live edit off
        live = self.live
        scene = live or self.scenes.current(now)
        if scene is None:
            return False
        if scene is not self._scene:
            scene.reset()  # fresh timers and a full redraw for the incoming scene
            if self._scene is not None and not (live and self._was_live):  # edits swap without one
                self._start_transition(scene, now)
            self._scene = scene
        self._was_live = live is not None
        changed = scene.tick(now, self.ctx, self.size)
        if self._trans:
            fn, old, start, seconds = self._trans
            t = (now - start) / seconds
            if t < 1:
                try:
                    self._show(fn(old, scene._layer.convert("RGB"), ease(t)))
                    return True
                except Exception:
                    log.exception("transition failed")
            self._trans = None
            changed = True  # end on the clean frame of the new scene
        if self.display.brightness != self._brightness:
            changed = True  # the panel only applies it to newly drawn pixels
        if not changed:
            return False
        self._show(scene._layer.convert("RGB"))
        return True

    def _start_transition(self, scene: Scene, now: float) -> None:
        default, seconds = self.transition()
        name = scene.transition or default
        if scene.transition_time is not None:
            seconds = scene.transition_time
        fn = TRANSITIONS.get(name)
        self._trans = (fn, self.frame.copy(), now, seconds) if fn and seconds > 0 else None

    def _show(self, frame: Image.Image) -> None:
        self._brightness = self.display.brightness
        if not self.hold:
            self.display.show(frame)
        self.frame = frame
        self.frame_id += 1

    def _run(self) -> None:
        dark = False
        while not self._stop.is_set():
            self._beat = time.monotonic()
            if self.paused:
                if not dark:  # the panel keeps its last frame: brightness only applies to new pixels
                    self._show(Image.new("RGB", self.size))
                    dark = True
                self._scene = None  # full redraw without a transition once it resumes
                self._stop.wait(0.5)
                continue
            dark = False
            start = time.monotonic()
            try:
                self.step(start)
            except Exception:
                log.exception("engine step failed")
                self._stop.wait(1)  # don't spin on a persistent error
            self._stop.wait(max(0.0, self.period - (time.monotonic() - start)))
