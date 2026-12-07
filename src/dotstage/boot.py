"""Boot animation on the matrix while Dotstage starts, until the engine takes over.

The display is ready long before mods, scenes and services are loaded (a few seconds on a Pi 3),
so a thread plays a GIF in the meantime. Setting `boot_animation`: "dotstage" (built-in), the name of
an image/GIF in the assets, or "" for off. A caption (e.g. "Updating") decodes itself in a loop:
random glyphs settle into the text from left to right.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from importlib.resources import files
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

from .nodes.primitives import fit_image

log = logging.getLogger(__name__)
BUILTIN = Path(str(files("dotstage") / "assets_builtin" / "images" / "dotstage-boot.gif"))
SUFFIXES = (".gif", ".webp", ".png", ".jpg", ".jpeg")
GLYPHS = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789#%&*+?"
AMBER, DIM = "#ffb224", "#6b4a10"  # settled / still scrambling
DECODE_START, DECODE_STEP, HOLD = 0.4, 0.08, 3.0  # seconds: all scrambled, per letter, text stays
TICK = 1 / 20  # caption redraws per second while scrambling


def decode_text(text: str, t: float, rng: random.Random) -> list[tuple[str, bool]]:
    """Each letter as (shown char, settled) t seconds into the loop."""
    t %= DECODE_START + DECODE_STEP * len(text) + HOLD
    return [(c, True) if c == " " or t >= DECODE_START + i * DECODE_STEP else (rng.choice(GLYPHS), False)
            for i, c in enumerate(text)]


def find(name: str, assets_dir: Path) -> Path | None:
    if name in ("dotstage", "pyxel"):  # "pyxel": saved by versions before the rename
        return BUILTIN
    for root in (assets_dir / "images", BUILTIN.parent):
        for suffix in SUFFIXES:
            if (root / f"{name}{suffix}").is_file():
                return root / f"{name}{suffix}"
    return None


def load_frames(path: Path, size: tuple[int, int], caption: str = "",
                font=None) -> tuple[list[tuple[Image.Image, float]], tuple[int, int]]:
    """Frames fitted into size (centered, pixel art enlarged in whole pixels) with their durations,
    leaving room for a caption line below; and where the caption goes."""
    box, text_xy = size, (0, 0)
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
            out.append((canvas, seconds))
    return out, text_xy


class BootScreen:
    def __init__(self, display, frames: list[tuple[Image.Image, float]], caption: str = "",
                 font=None, text_xy: tuple[int, int] = (0, 0)):
        self.display = display
        self.frames = frames
        self.caption, self.font, self.text_xy = caption, font, text_xy
        # fixed letter positions, so scrambled glyphs of other widths don't shake the line
        self._xs = [text_xy[0] + round(font.getlength(caption[:i])) for i in range(len(caption))] if caption else []
        self.loop_time = sum(s for _, s in frames)
        self._stop = threading.Event()
        self._started = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="dotstage-boot", daemon=True)

    @classmethod
    def start(cls, display, name: str, assets_dir: Path, caption: str = "",
              font=None) -> BootScreen | None:
        path = find(name, assets_dir) if name else None
        if path is None:
            if name:
                log.warning("boot animation %r not found", name)
            return None
        try:
            frames, text_xy = load_frames(path, (display.width, display.height), caption, font)
        except OSError:
            log.exception("cannot load boot animation %s", path)
            return None
        boot = cls(display, frames, caption, font, text_xy)
        boot._thread.start()
        return boot

    def _frame_at(self, t: float) -> Image.Image:
        for frame, seconds in self.frames:
            if t < seconds:
                return frame
            t -= seconds
        return self.frames[-1][0]

    def captioned(self, frame: Image.Image, t: float, rng: random.Random) -> Image.Image:
        frame = frame.copy()
        draw = ImageDraw.Draw(frame)
        for x, (char, settled) in zip(self._xs, decode_text(self.caption, t, rng), strict=True):
            draw.text((x, self.text_xy[1]), char, fill=AMBER if settled else DIM, font=self.font)
        return frame

    def _run(self) -> None:
        if self.caption:  # time-based: the GIF keeps its own pace, the caption ticks faster
            start, rng = time.monotonic(), random.Random()
            while not self._stop.is_set():
                t = time.monotonic() - start
                self.display.show(self.captioned(self._frame_at(t % self.loop_time), t, rng))
                self._stop.wait(TICK)
            return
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
