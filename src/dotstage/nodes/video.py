"""Video playback via an ffmpeg subprocess that decodes and scales straight to matrix size.

ffmpeg paces itself (-re) and writes raw RGB frames; a reader thread keeps the newest one.
The process stops by itself when the node hasn't been ticked for a while (scene switched away).
Pi 3: keep sources small (<= 480p H.264); the matrix only needs a few thousand pixels anyway.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time

from PIL import Image
from pydantic import Field, PrivateAttr

from ..i18n import Lang, text
from .base import MAX_PX, Context, Node, register
from .primitives import Fit

log = logging.getLogger(__name__)

IDLE_STOP = 2.0  # seconds without ticks before ffmpeg is stopped


def ffmpeg_filter(fit: str, w: int, h: int, fps: float) -> str:
    scale = {
        "cover": f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
        "contain": f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                   f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
    }.get(fit, f"scale={w}:{h}")
    return f"fps={fps},{scale}"


@register("video")
class Video(Node):
    """Video from Assets -> Videos (mp4, webm, mkv, mov). Needs ffmpeg on the system."""

    asset: str = ""
    fit: Fit = "cover"
    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(0, ge=0, le=MAX_PX)
    fps: float = Field(25, gt=0, le=60)
    loop: bool = True
    lang: Lang = Field("en", description="language of the hint shown when the video is missing")
    update_hz: float = Field(60, ge=0)

    _size: tuple[int, int] = PrivateAttr((0, 0))
    _frame: Image.Image | None = PrivateAttr(None)
    _frame_no: int = PrivateAttr(0)
    _shown_no: int = PrivateAttr(-1)
    _alive: float = PrivateAttr(0.0)
    _thread: threading.Thread | None = PrivateAttr(None)
    _error: str = PrivateAttr("")  # i18n text key
    _ended: bool = PrivateAttr(False)
    _started_at: float = PrivateAttr(-1e9)

    def reset(self) -> None:
        super().reset()
        self._error, self._ended = "", False

    def tick(self, now: float, ctx: Context, size: tuple[int, int]) -> bool:
        self._size = (self.w or size[0], self.h or size[1])
        return super().tick(now, ctx, size)

    def update(self, now: float, ctx: Context) -> None:
        self._alive = time.monotonic()
        running = self._thread is not None and self._thread.is_alive()
        if not running and not ctx.still and not self._error and not self._ended and now - self._started_at > 3:
            self._started_at = now  # backoff: a broken file must not respawn ffmpeg every frame
            self._start(ctx)
        if self._frame_no != self._shown_no:
            self._shown_no = self._frame_no
            self.mark_dirty()

    def _start(self, ctx: Context) -> None:
        path = ctx.assets.path("videos", self.asset) if ctx.assets else None
        if not shutil.which("ffmpeg"):
            self._error = "no_ffmpeg"
            return
        if path is None:
            self._error = "no_video"
            return
        self._error = ""
        w, h = self._size
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-re"]
        if self.loop:
            cmd += ["-stream_loop", "-1"]
        cmd += ["-i", str(path), "-an", "-vf", ffmpeg_filter(self.fit, w, h, self.fps),
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self._thread = threading.Thread(target=self._read, args=(cmd, w, h), daemon=True,
                                        name=f"video-{self.asset}")
        self._thread.start()

    def _read(self, cmd: list[str], w: int, h: int) -> None:
        frame_bytes = w * h * 3
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            while time.monotonic() - self._alive < IDLE_STOP:
                data = proc.stdout.read(frame_bytes)
                if len(data) < frame_bytes:
                    self._ended = not self.loop  # else: ffmpeg died, the next update restarts it
                    break
                self._frame = Image.frombytes("RGB", (w, h), data).convert("RGBA")
                self._frame_no += 1
        finally:
            proc.kill()
            proc.wait()

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0], self.h or parent[1])

    def draw(self, img, draw, ctx):
        if self._frame is not None:
            img.alpha_composite(self._frame, (self.x, self.y))
        elif self._error:
            draw.text((self.x + 1, self.y + 1), text(self._error, self.lang), fill="#ff4444", font=ctx.font(""))
