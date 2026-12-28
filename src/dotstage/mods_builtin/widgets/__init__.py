"""Generic elements: QR code, ring gauge, rolling odometer digits, spritesheet animation and a camera
snapshot (service camera_snapshot + element camera).

The camera service keeps only a downscaled copy of the latest snapshot in RAM, as the memory asset
"<id>_image"; the camera element draws it, a plain image element can use it too.
"""

from __future__ import annotations

import asyncio
import base64
import io
import math
from typing import Any, ClassVar, Literal

import segno
from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr, SecretStr

from dotstage.nodes.base import Node, bind
from dotstage.nodes.decor import Progress, rgba, scale_mask
from dotstage.nodes.primitives import Fit, fit_image

# ---- qr_code ---------------------------------------------------------------------------------


def qr_mask(text: str, border: int) -> Image.Image | None:
    """One pixel per module, dark modules 255. Error level L gives the smallest code; segno raises
    the level where that costs no size. None if the text is too long for any QR code."""
    try:
        qr = segno.make(text, error="l", micro=False)  # many phone scanners can't read micro QR
    except ValueError:  # DataOverflowError
        return None
    rows = list(qr.matrix_iter(border=border))
    return Image.frombytes("L", (len(rows[0]), len(rows)), bytes(255 if v else 0 for row in rows for v in row))


class QrCode(Node):
    """QR code of a text with placeholders (URL, "WIFI:T:WPA;S:<name>;P:<password>;;" …), one LED
    per module, centered in w x h (0 = to the parent's edge). A red X shows when it doesn't fit."""

    text: str = "https://example.com"
    color: str = "#000000"
    background: str = "#ffffff"
    quiet_zone: int = Field(1, ge=0, le=4, description="light border in modules; the standard asks for 4, 1-2 usually scan")
    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    update_hz: float = Field(0.2, ge=0)

    _shown: str = PrivateAttr("")
    _mask: tuple = PrivateAttr((None, None))  # (key, mask or None)

    def update(self, now, ctx):
        shown = bind(self.text, ctx.data)
        if shown != self._shown:
            self._shown = shown
            self.mark_dirty()

    def mask(self, text: str) -> Image.Image | None:
        key = (text, self.quiet_zone)
        if self._mask[0] != key:
            self._mask = (key, qr_mask(text, self.quiet_zone) if text else None)
        return self._mask[1]

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def draw(self, img, draw, ctx):
        text = bind(self.text, ctx.data)
        if not text:
            return
        w, h = self.w or img.width - self.x, self.h or img.height - self.y
        m = self.mask(text)
        if m is None or m.width > w or m.height > h:
            cx, cy = self.x + w // 2, self.y + h // 2
            draw.line((cx - 2, cy - 2, cx + 2, cy + 2), fill="#ff3030")
            draw.line((cx - 2, cy + 2, cx + 2, cy - 2), fill="#ff3030")
            return
        x, y = self.x + (w - m.width) // 2, self.y + (h - m.height) // 2
        draw.rectangle((x, y, x + m.width - 1, y + m.height - 1), fill=self.background)
        img.paste(rgba(self.color), (x, y), m)


# ---- gauge -----------------------------------------------------------------------------------


def gauge_angle(ratio: float, start: float, end: float) -> float:
    """Angle of the value end; degrees with 0 = top, clockwise."""
    return start + (end - start) * ratio


def threshold_color(value: float, base: str, thresholds: list[float], colors: list[str]) -> str:
    """colors[i] from thresholds[i] on, base below the first one."""
    out = base
    for limit, c in zip(thresholds, colors, strict=False):
        if value >= limit:
            out = c
    return out


def _mix(a: str, b: str, t: float) -> tuple[int, ...]:
    return tuple(round(x + (y - x) * t) for x, y in zip(rgba(a), rgba(b), strict=True))


class Gauge(Progress):
    """Ring/dial for a value between min and max (placeholder or time format like the progress bar),
    centered in w x h (0 = parent size). Angles: 0 = top, clockwise. thresholds + colors switch the
    color from a value on; color2 is a gradient along the ring."""

    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    start_angle: float = Field(-135, ge=-360, le=360, description="angle of min; 0 = top, clockwise")
    end_angle: float = Field(135, ge=-360, le=360, description="angle of max")
    thickness: int = Field(3, ge=1, le=32)
    thresholds: list[float] = Field([], description="from these values on the matching color of colors is used")
    colors: list[str] = []
    text: str = Field("", description="centered text with placeholders, e.g. {system.cpu:.0f}")
    font: str = ""
    text_color: str = "#ffffff"

    _shown: str = PrivateAttr("")
    _cache: tuple = PrivateAttr(("", None))  # (key, rendered RGBA)

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def update(self, now, ctx):
        super().update(now, ctx)
        shown = bind(self.text, ctx.data)
        if shown != self._shown:
            self._shown = shown
            self.mark_dirty()

    def draw(self, img, draw, ctx):
        size = (self.w or img.width - self.x, self.h or img.height - self.y)
        text = bind(self.text, ctx.data)
        key = f"{self.__dict__}{self._ratio}{text}{size}"  # fields hold the resolved colors while drawing
        if self._cache[0] != key:
            self._cache = (key, self._render(size, text, ctx))
        img.alpha_composite(self._cache[1], (self.x, self.y))

    def _render(self, size, text, ctx) -> Image.Image:
        out = Image.new("RGBA", size)
        d = ImageDraw.Draw(out)
        d.fontmode = "1"
        dia = min(size)
        ox, oy = (size[0] - dia) // 2, (size[1] - dia) // 2
        box = (ox, oy, ox + dia - 1, oy + dia - 1)

        def arc(a: float, b: float, fill) -> None:
            lo, hi = sorted((a, b))
            if hi - lo >= 1:
                d.arc(box, lo - 90, hi - 90, fill=fill, width=self.thickness)  # Pillow: 0 = 3 o'clock

        if self.track:
            arc(self.start_angle, self.end_angle, self.track)
        ratio = max(0.0, self._ratio)
        value = self.min + (self.max - self.min) * ratio
        tip = gauge_angle(ratio, self.start_angle, self.end_angle)
        if self.color2 and not self.thresholds:
            steps = max(1, round(abs(tip - self.start_angle) / 4))
            for i in range(steps):  # the color belongs to the angle, so a value always has the same color
                a, b = (gauge_angle(ratio * (i + k) / steps, self.start_angle, self.end_angle) for k in (0, 1))
                arc(a, b, _mix(self.color, self.color2, ratio * (i + 0.5) / steps))
        else:
            arc(self.start_angle, tip, threshold_color(value, self.color, self.thresholds, self.colors))
        if text:
            font = ctx.font(self.font)
            l, t, r, b = font.getbbox(text)
            d.text((ox + (dia - l - r) // 2, oy + (dia - t - b) // 2), text, fill=self.text_color, font=font)
        return out


# ---- odometer --------------------------------------------------------------------------------


def roll(old: str, new: str, progress: float) -> list[tuple[str, str, float]]:
    """Per character slot (right-aligned): (from, to, progress); unchanged slots are done."""
    n = max(len(old), len(new))
    return [(a, b, 1.0 if a == b else progress) for a, b in zip(old.rjust(n), new.rjust(n), strict=True)]


class Odometer(Node):
    """Text with placeholders whose changed characters roll up to the new ones, like a mechanical
    counter, e.g. "{system.cpu:.0f}"."""

    text: str = "{system.cpu:.0f}"
    font: str = ""
    color: str = "#ffffff"
    scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
    align: Literal["left", "center", "right"] = "left"  # relative to x
    roll_time: float = Field(0.5, ge=0, le=5, description="seconds a digit takes to roll")
    update_hz: float = Field(25, ge=0)

    _from: str = PrivateAttr("")
    _to: str | None = PrivateAttr(None)
    _rolled: float = PrivateAttr(0.0)  # when the last change came (_t0 is the time base of the motion)
    _p: float = PrivateAttr(1.0)
    _glyphs: dict = PrivateAttr(default_factory=dict)

    def reset(self) -> None:
        super().reset()
        self._to = None  # the scene comes back: show the value without rolling

    def update(self, now, ctx):
        shown = bind(self.text, ctx.data)
        if self._to is None:
            self._from = self._to = shown
            self.mark_dirty()
        elif shown != self._to:
            self._from, self._to, self._rolled = self._to, shown, now
            self.mark_dirty()
        p = min(1.0, (now - self._rolled) / self.roll_time) if self.roll_time else 1.0
        if p != self._p:
            self._p = p
            self.mark_dirty()

    def _glyph(self, ch: str, ctx) -> Image.Image:
        key = (ch, self.font, self.scale)
        if key not in self._glyphs:
            if len(self._glyphs) > 256:
                self._glyphs.clear()
            font = ctx.font(self.font)
            m = Image.new("L", (max(1, int(font.getlength(ch))), font.getbbox("Ag")[3]))
            d = ImageDraw.Draw(m)
            d.fontmode = "1"
            d.text((0, 0), ch, fill=255, font=font)
            self._glyphs[key] = scale_mask(m, self.scale)
        return self._glyphs[key]

    def _metrics(self, text: str, ctx) -> tuple[list[int], int]:
        font = ctx.font(self.font)
        return [int(font.getlength(text[:i])) * self.scale for i in range(len(text) + 1)], \
            font.getbbox("Ag")[3] * self.scale

    def draw(self, img, draw, ctx):
        if self._to is None:
            return
        p = 1 - (1 - self._p) ** 3  # ease out
        slots = roll(self._from, self._to, p)
        xs, h = self._metrics("".join(max(a, b, key=lambda c: c != " ") for a, b, _ in slots), ctx)
        layer = Image.new("L", (max(1, xs[-1]), h))  # clips the rolling glyphs to one line
        for i, (a, b, f) in enumerate(slots):
            if f < 1 and a != " ":
                layer.paste(self._glyph(a, ctx), (xs[i], round(-f * h)))
            if b != " ":
                layer.paste(self._glyph(b, ctx), (xs[i], round((1 - f) * h)))
        x = self.x - {"left": 0, "center": xs[-1] // 2, "right": xs[-1]}[self.align]
        img.paste(rgba(self.color), (x, self.y), layer)

    def bounds(self, ctx, parent):
        xs, h = self._metrics(bind(self.text, ctx.data) or " ", ctx)
        x = self.x - {"left": 0, "center": xs[-1] // 2, "right": xs[-1]}[self.align]
        return (x, self.y, max(1, xs[-1]), h)


# ---- sprite ----------------------------------------------------------------------------------


def frame_at(t: float, count: int, fps: float, mode: str) -> int:
    """Frame index after t seconds; ping-pong plays forward and back without doubling the ends."""
    if count <= 1:
        return 0
    k = int(t * fps)
    if mode == "loop":
        return k % count
    k %= 2 * (count - 1)
    return k if k < count else 2 * (count - 1) - k


class Sprite(Node):
    """Animation from a spritesheet image: frames of frame_w x frame_h, left to right, then the next
    row. 0 = the sheet's height (square frames in a strip)."""

    asset: str = ""
    frame_w: int = Field(0, ge=0, description="0 = the sheet's height")
    frame_h: int = Field(0, ge=0, description="0 = the sheet's height")
    frames: int = Field(0, ge=0, description="0 = all frames on the sheet")
    fps: float = Field(8, gt=0, le=60)
    mode: Literal["loop", "ping-pong"] = "loop"
    update_hz: float = Field(30, ge=0)

    _t0: float | None = PrivateAttr(None)
    _frame: int = PrivateAttr(0)
    _crops: dict = PrivateAttr(default_factory=dict)  # (id(src), box) -> (src, frame)

    def reset(self) -> None:
        super().reset()
        self._t0 = None

    def grid(self, src: Image.Image) -> tuple[int, int, int, int]:
        """(frame w, frame h, columns, frame count)."""
        fh = min(self.frame_h or src.height, src.height)
        fw = min(self.frame_w or fh, src.width)
        cols = src.width // fw
        total = cols * (src.height // fh)
        return fw, fh, cols, min(self.frames or total, total)

    def update(self, now, ctx):
        src = ctx.image(self.asset)
        if src is None:
            return
        if self._t0 is None:
            self._t0 = now
        frame = frame_at(now - self._t0, self.grid(src)[3], self.fps, self.mode)
        if frame != self._frame:
            self._frame = frame
            self.mark_dirty()

    def bounds(self, ctx, parent):
        src = ctx.image(self.asset)
        return (self.x, self.y, *self.grid(src)[:2]) if src is not None else None

    def draw(self, img, draw, ctx):
        src = ctx.image(self.asset)
        if src is None:
            return
        fw, fh, cols, count = self.grid(src)
        i = self._frame % count
        box = (i % cols * fw, i // cols * fh, i % cols * fw + fw, i // cols * fh + fh)
        hit = self._crops.get((id(src), box))
        if hit is None or hit[0] is not src:  # holding src keeps its id from being reused
            if len(self._crops) > 256:
                self._crops.clear()
            hit = self._crops[(id(src), box)] = (src, src.crop(box).convert("RGBA"))
        img.alpha_composite(hit[1], (self.x, self.y))


# ---- camera ----------------------------------------------------------------------------------


def shrink(data: bytes, size: tuple[int, int]) -> Image.Image:
    """Decode a snapshot just big enough to cover size (JPEG: scaled while decoding, so a big frame
    never sits in RAM at full size)."""
    img = Image.open(io.BytesIO(data))
    img.draft("RGB", size)
    k = max(size[0] / img.width, size[1] / img.height)
    img = img.convert("RGB")
    if k < 1:
        img = img.resize((max(1, math.ceil(img.width * k)), max(1, math.ceil(img.height * k))),
                         Image.Resampling.LANCZOS)
    return img


class Camera(Node):
    """The latest picture of a camera_snapshot service, scaled to w x h (0 = parent size).
    Coarser look: add the pixelate filter."""

    service: str = "camera"
    fit: Fit = "cover"
    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)
    update_hz: float = Field(1, ge=0)

    _src: Any = PrivateAttr(None)
    _fitted: tuple = PrivateAttr((None, None))  # (key, image)

    def update(self, now, ctx):
        src = ctx.image(f"{self.service}_image")
        if src is not self._src:
            self._src = src
            self.mark_dirty()

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0], self.h or parent[1])

    def draw(self, img, draw, ctx):
        src = self._src
        if src is None:
            return
        size = (self.w or img.width, self.h or img.height)
        key = (id(src), size, self.fit)
        if self._fitted[0] != key:  # only the latest picture: older ones are freed
            self._fitted = (key, fit_image(src, size, self.fit).convert("RGBA"))
        img.alpha_composite(self._fitted[1], (self.x, self.y))


def setup(api) -> None:
    for name, cls in (("qr_code", QrCode), ("gauge", Gauge), ("odometer", Odometer),
                      ("sprite", Sprite), ("camera", Camera)):
        api.register_node(name)(cls)

    @api.register_service("camera_snapshot")
    class CameraSnapshot(api.Service):
        """Latest picture of a camera (any snapshot URL that returns a JPEG/PNG), downscaled to the
        matrix size and kept in RAM only, as image <id>_image."""

        help: ClassVar = {
            "en": 'Fetches a still picture from a camera every few seconds; show it with the element '
              '**Camera**.\n\n- **URL:** the camera\'s snapshot address (JPEG or PNG), e.g. '
              '`http://192.168.1.50/snapshot.jpg`; see your camera\'s manual.\n- **Home Assistant:** '
              '`http://homeassistant.local:8123/api/camera_proxy/camera.front_door` with a long-lived '
              'access token (profile → **Security**) as **Token**.\n- **User/password:** for cameras with '
              'basic auth.\n\nPictures stay in RAM, downscaled to the matrix size; nothing is written to '
              'the SD card. While the display is off, nothing is fetched. With the ID `camera` the '
              'element works without changes; other IDs: set the element\'s **Service ID**.',
            "de": 'Holt alle paar Sekunden ein Standbild von einer Kamera; anzeigen kannst du es mit dem '
              'Element **Kamera**.\n\n- **URL:** die Snapshot-Adresse der Kamera (JPEG oder PNG), z. B. '
              '`http://192.168.1.50/snapshot.jpg`; sie steht im Handbuch der Kamera.\n- **Home '
              'Assistant:** `http://homeassistant.local:8123/api/camera_proxy/camera.front_door` mit '
              'einem langlebigen Zugangstoken (Profil → **Sicherheit**) als **Token**.\n- '
              '**Benutzer/Passwort:** für Kameras mit Basic Auth.\n\nDie Bilder bleiben verkleinert auf '
              'Matrixgröße im RAM; auf die SD-Karte wird nichts geschrieben. Ist das Display aus, wird '
              'nichts geholt. Mit der ID `camera` passt das Element ohne Änderung; bei anderen IDs '
              'die **Service-ID** im Element setzen.',
        }

        url: str = Field("http://192.168.1.50/snapshot.jpg", pattern=r"^https?://\S+$",
                         description="snapshot address (JPEG/PNG)")
        username: str = Field("", description="basic auth; empty = none")
        password: SecretStr = SecretStr("")
        token: SecretStr = Field(SecretStr(""), description="bearer token, e.g. Home Assistant's long-lived token")
        interval: float = Field(10, ge=3)

        async def fetch(self) -> dict[str, Any]:
            headers = {}
            if token := self.token.get_secret_value():
                headers["Authorization"] = f"Bearer {token}"
            elif self.username:
                pair = f"{self.username}:{self.password.get_secret_value()}".encode()
                headers["Authorization"] = f"Basic {base64.b64encode(pair).decode()}"
            data = await api.get_bytes(self.url, headers)
            img = await asyncio.to_thread(shrink, data, api.display_size)
            api.assets.put_memory(f"{self.id}_image", img)
            return {"image": f"{self.id}_image", "width": img.width, "height": img.height}
