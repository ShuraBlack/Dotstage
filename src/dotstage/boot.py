"""Boot animation on the matrix while Dotstage starts, until the engine takes over.

The display is ready long before mods, scenes and services are loaded (a few seconds on a Pi 3),
so a thread plays the Dotstage logo GIF in the meantime (your own "boot" scene replaces it, see
screens.py).
"""

from __future__ import annotations

import logging
import threading
import time
from importlib.resources import files
from pathlib import Path

from PIL import Image, ImageSequence

from .nodes.primitives import fit_image

log = logging.getLogger(__name__)
BUILTIN = Path(str(files("dotstage") / "assets_builtin" / "images" / "dotstage-boot.gif"))
SUFFIXES = (".gif", ".webp", ".png", ".jpg", ".jpeg")


def find(name: str, assets_dir: Path) -> Path | None:
    if name in ("dotstage", "pyxel"):  # "pyxel": saved by versions before the rename
        return BUILTIN
    for root in (assets_dir / "images", BUILTIN.parent):
        for suffix in SUFFIXES:
            if (root / f"{name}{suffix}").is_file():
                return root / f"{name}{suffix}"
    return None


def load_frames(path: Path, size: tuple[int, int]) -> list[tuple[Image.Image, float]]:
    """Frames fitted into size (centered, pixel art enlarged in whole pixels) with their durations."""
    out = []
    with Image.open(path) as img:
        for frame in ImageSequence.Iterator(img):
            seconds = max(0.02, frame.info.get("duration", 100) / 1000)
            fitted = fit_image(frame.convert("RGBA"), size, "contain")
            canvas = Image.new("RGB", size)
            canvas.paste(fitted, (0, 0), fitted)
            out.append((canvas, seconds))
    return out


class BootScreen:
    def __init__(self, display, frames: list[tuple[Image.Image, float]]):
        self.display = display
        self.frames = frames
        self.loop_time = sum(s for _, s in frames)
        self._stop = threading.Event()
        self._started = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="dotstage-boot", daemon=True)

    @classmethod
    def start(cls, display, name: str, assets_dir: Path) -> BootScreen | None:
        path = find(name, assets_dir) if name else None
        if path is None:
            if name:
                log.warning("boot animation %r not found", name)
            return None
        try:
            frames = load_frames(path, (display.width, display.height))
        except OSError:
            log.exception("cannot load boot animation %s", path)
            return None
        boot = cls(display, frames)
        boot._thread.start()
        return boot

    def _run(self) -> None:
        while not self._stop.is_set():
            for frame, seconds in self.frames:
                if self._stop.is_set():
                    return
                self.display.show(frame)
                self._stop.wait(seconds)

    def finish(self, max_wait: float = 6.0) -> None:
        """Let one full loop play (so it doesn't just flash), then hand the display over."""
        remaining = min(self.loop_time, max_wait) - (time.monotonic() - self._started)
        if remaining > 0:
            time.sleep(remaining)
        self._stop.set()
        self._thread.join(timeout=2)
