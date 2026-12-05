"""Boot animation on the matrix while Pyxel starts, until the engine takes over.

The display is ready long before mods, scenes and services are loaded (a few seconds on a Pi 3),
so a thread plays a GIF in the meantime. Setting `boot_animation`: "pyxel" (built-in), the name of
an image/GIF in the assets, or "" for off.
"""

from __future__ import annotations

import logging
import threading
import time
from importlib.resources import files
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

from .nodes.primitives import fit_image

log = logging.getLogger(__name__)
BUILTIN = Path(str(files("pyxel") / "assets_builtin" / "images" / "pyxel-boot.gif"))
SUFFIXES = (".gif", ".webp", ".png", ".jpg", ".jpeg")


def find(name: str, assets_dir: Path) -> Path | None:
    if name == "pyxel":
        return BUILTIN
    for root in (assets_dir / "images", BUILTIN.parent):
        for suffix in SUFFIXES:
            if (root / f"{name}{suffix}").is_file():
                return root / f"{name}{suffix}"
    return None


def load_frames(path: Path, size: tuple[int, int], caption: str = "",
                font=None) -> list[tuple[Image.Image, float]]:
    """Frames fitted into size (centered, pixel art enlarged in whole pixels) with their durations,
    optionally with a caption line below the animation."""
    box = size
    if caption:
        left, top, right, bottom = font.getbbox(caption)
        box = (size[0], size[1] - (bottom - top) - 3)
        text_xy = ((size[0] - (right - left)) // 2 - left, box[1] + 1 - top)
    out = []
    with Image.open(path) as img:
        for frame in ImageSequence.Iterator(img):
            seconds = max(0.02, frame.info.get("duration", 100) / 1000)
            fitted = fit_image(frame.convert("RGBA"), box, "contain")
            canvas = Image.new("RGB", size)
            canvas.paste(fitted, (0, 0), fitted)
            if caption:
                ImageDraw.Draw(canvas).text(text_xy, caption, fill="#ffb224", font=font)
            out.append((canvas, seconds))
    return out


class BootScreen:
    def __init__(self, display, frames: list[tuple[Image.Image, float]]):
        self.display = display
        self.frames = frames
        self.loop_time = sum(s for _, s in frames)
        self._stop = threading.Event()
        self._started = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="pyxel-boot", daemon=True)

    @classmethod
    def start(cls, display, name: str, assets_dir: Path, caption: str = "",
              font=None) -> BootScreen | None:
        path = find(name, assets_dir) if name else None
        if path is None:
            if name:
                log.warning("boot animation %r not found", name)
            return None
        try:
            frames = load_frames(path, (display.width, display.height), caption, font)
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
