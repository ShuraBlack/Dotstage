"""Scene editor support: render scenes that are not on the matrix.

- EditorPreview: the scene currently open in the web editor, ticked in its own thread and
  streamed like the live preview. Runs only while a browser watches (stops when idle).
- render_png(): one still frame of any scene JSON (thumbnails, template gallery).
- element_bounds(): where each element of the scene tree sits, for click-to-select and dragging.
"""

from __future__ import annotations

import io
import threading
import time
from dataclasses import replace
from typing import Any

from PIL import Image

from .nodes import Context, Group, Scene

FPS = 20
IDLE_STOP = 5.0


class EditorPreview:
    def __init__(self, ctx: Context, size: tuple[int, int]):
        self.ctx = ctx
        self.size = size
        self.scene: Scene | None = None
        self.frame = Image.new("RGB", size)
        self.frame_id = 0
        self._watched = 0.0
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def set_scene(self, scene: Scene) -> None:
        self.scene = scene  # new object -> the thread resets it on the next tick

    def watch(self) -> None:
        """Called by the websocket loop; keeps the render thread alive."""
        self._watched = time.monotonic()
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="dotstage-editor", daemon=True)
                self._thread.start()

    def alive(self) -> bool:
        """A browser still has the editor open (its preview stream calls watch())."""
        return time.monotonic() - self._watched < IDLE_STOP

    def _run(self) -> None:
        current = None
        while time.monotonic() - self._watched < IDLE_STOP:
            start = time.monotonic()
            scene = self.scene
            if scene is not None:
                if scene is not current:
                    scene.reset()
                    current = scene
                if scene.tick(start, self.ctx, self.size):
                    self.frame = scene._layer.convert("RGB")
                    self.frame_id += 1
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - start)))


def render_png(scene: Scene, ctx: Context, size: tuple[int, int]) -> bytes:
    """Still frame: a few ticks so widgets that fill in on their second frame (clock) show up."""
    now = time.monotonic()
    ctx = replace(ctx, still=True)  # its first frame wouldn't arrive in time anyway
    for i in range(3):
        scene.tick(now + i * 0.1, ctx, size)
    buf = io.BytesIO()
    scene._layer.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def element_bounds(scene: Scene, ctx: Context, size: tuple[int, int]) -> list[dict[str, Any]]:
    """Absolute boxes of all elements in the scene tree (not widget internals)."""
    out: list[dict[str, Any]] = []

    def walk(group: Group, path: list[int], ox: int, oy: int, area: tuple[int, int]) -> None:
        for i, child in enumerate(group.children):
            try:
                box = child.bounds(ctx, area)
            except Exception:  # noqa: BLE001 - a broken mod element just isn't selectable
                box = None
            if box:
                x, y, w, h = box
                out.append({"path": [*path, i], "x": ox + x, "y": oy + y, "w": w, "h": h})
            if isinstance(child, Group):
                walk(child, [*path, i], ox + child.x, oy + child.y, child.layer_size(area))

    walk(scene, [], 0, 0, size)
    return out
