"""Animated text: one element with an animation (how the text moves or appears) and a color effect,
freely combined, e.g. a wave in rainbow colors or a typewriter in neon flicker.

Every glyph is a cached 1-bit mask; a frame pastes them onto a small layer with per-glyph offset
and color, then whole-layer Pillow operations add shine, glitch slices, shadow and fading.
"""

from __future__ import annotations

import colorsys
import math
import random
from typing import Literal

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter
from pydantic import Field, PrivateAttr

from dotstage.nodes.base import Node, bind
from dotstage.nodes.decor import scale_mask
from dotstage.nodes.primitives import color

SCRAMBLE = "ABCDEFGHKMNPRSTUVWXYZ0123456789#$%&*+=?<>"
TYPE_RATE = 12  # characters per second
STAGGER = {"decode": 0.06, "drop": 0.08}  # seconds between two characters
SETTLE = {"decode": 0.35, "drop": 0.5}  # seconds one character needs


def _rgb(value: str | None) -> tuple[int, int, int]:
    try:
        return ImageColor.getrgb(value or "#ffffff")[:3]
    except ValueError:
        return (255, 0, 255)


def _bounce(p: float) -> float:
    """Ease-out bounce, 0 -> 1."""
    if p < 1 / 2.75:
        return 7.5625 * p * p
    if p < 2 / 2.75:
        p -= 1.5 / 2.75
        return 7.5625 * p * p + 0.75
    if p < 2.5 / 2.75:
        p -= 2.25 / 2.75
        return 7.5625 * p * p + 0.9375
    p -= 2.625 / 2.75
    return 7.5625 * p * p + 0.984375


class AnimatedText(Node):
    """Text with an animation and a color effect. Intro animations (typewriter, decode, drop, fade)
    repeat after `hold` seconds; 0 = they play once each time the scene comes on."""

    text: str = "Dotstage"
    font: str = ""
    scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
    align: Literal["left", "center", "right"] = "left"  # relative to x
    color: str = "#ffffff"
    accent: str = Field("#ffb224", description="cursor, scrambled characters and shine")
    shadow: str | None = Field(None, description="1px shadow color, keeps text readable on images")
    animation: Literal["none", "typewriter", "decode", "drop", "fade", "wave", "glitch"] = "typewriter"
    color_fx: Literal["solid", "rainbow", "pulse", "flicker", "shine"] = "solid"
    speed: float = Field(1, gt=0, le=5, description="1 = normal")
    hold: float = Field(4, ge=0, description="seconds the finished text stays before the intro repeats")
    update_hz: float = Field(25, ge=0)

    _t0: float | None = PrivateAttr(None)
    _t: float = PrivateAttr(0.0)
    _glyphs: dict = PrivateAttr(default_factory=dict)
    _rnd: random.Random = PrivateAttr(default_factory=random.Random)
    _shown: tuple | None = PrivateAttr(None)  # what a still picture shows; None while it moves

    def reset(self) -> None:
        super().reset()
        self._t0 = None  # intros start over whenever the scene comes on

    def update(self, now, ctx):
        if self._t0 is None:
            self._t0 = now
        self._t = (now - self._t0) * self.speed
        shown = self._still(bind(self.text, ctx.data))
        if shown is None or shown != self._shown:  # finished text in a solid color: no redraw 25 times a second
            self._shown = shown
            self.mark_dirty()

    def _still(self, text: str) -> tuple | None:
        """What the picture depends on while nothing moves (text, cursor), None while it moves."""
        a = self.animation
        if self.color_fx != "solid" or a in ("wave", "glitch"):
            return None
        intro = self._intro(len(text))
        cycle = intro + self.hold + (0.6 if a == "fade" and self.hold else 0.0)
        t = self._t % cycle if self.hold and cycle > 0 else self._t
        if t < intro or (self.hold and t >= intro + self.hold):  # intro, or fading out
            return None
        return text, int(t * 2) % 2 if a == "typewriter" else 0  # the cursor blinks

    def _glyph(self, ch: str, ctx) -> Image.Image:
        key = (ch, self.font, self.scale)
        if key not in self._glyphs:
            if len(self._glyphs) > 512:
                self._glyphs.clear()
            font = ctx.font(self.font)
            m = Image.new("L", (max(1, int(font.getlength(ch)) + 2), font.getbbox("Ag")[3] + 2))
            d = ImageDraw.Draw(m)
            d.fontmode = "1"
            d.text((0, 0), ch, fill=255, font=font)
            self._glyphs[key] = scale_mask(m, self.scale)
        return self._glyphs[key]

    def _intro(self, n: int) -> float:
        """Seconds until the text is complete."""
        a = self.animation
        if a == "typewriter":
            return n / TYPE_RATE
        if a in STAGGER:
            return max(0, n - 1) * STAGGER[a] + SETTLE[a]
        return 0.6 if a == "fade" else 0.0

    def _metrics(self, text: str, ctx) -> tuple[list[int], int, int]:
        font = ctx.font(self.font)
        xs = [int(font.getlength(text[:i])) * self.scale for i in range(len(text) + 1)]
        return xs, xs[-1], font.getbbox("Ag")[3] * self.scale

    def draw(self, img, draw, ctx):
        text = bind(self.text, ctx.data)
        if not text:
            return
        n, rnd, a = len(text), self._rnd, self.animation
        xs, width, h = self._metrics(text, ctx)
        intro = self._intro(n)
        fade_out = 0.6 if a == "fade" and self.hold else 0.0
        cycle = intro + self.hold + fade_out
        t = self._t % cycle if self.hold and cycle > 0 else self._t
        base, accent = _rgb(color(self.color, ctx)), _rgb(color(self.accent, ctx))
        margin, cursor = h, max(2, h // 2)  # margin: room for waves and falling letters
        lay = Image.new("RGBA", (width + cursor + 1, h + 2 * margin))
        shown = n if a != "typewriter" else min(n, int(t * TYPE_RATE))
        for i, ch in enumerate(text[:shown]):
            dy, rgb = 0, base
            if a == "wave":
                dy = round(max(1, h // 5) * math.sin(t * 6 - i * 0.7))
            elif a in STAGGER:
                p = (t - i * STAGGER[a]) / SETTLE[a]
                if p <= 0:
                    if a == "drop":
                        continue
                    ch, rgb = rnd.choice(SCRAMBLE), accent  # decode: not resolved yet
                elif p < 1:
                    if a == "drop":
                        dy = round(-(h + margin) * (1 - _bounce(p)))
                    else:
                        ch, rgb = rnd.choice(SCRAMBLE), accent
            if self.color_fx == "rainbow":
                rgb = tuple(int(v * 255) for v in colorsys.hsv_to_rgb((t * 0.3 + i * 0.08) % 1, 0.85, 1))
            if ch != " ":
                lay.paste((*rgb, 255), (xs[i], margin + dy), self._glyph(ch, ctx))
        if a == "typewriter" and (shown < n or int(t * 2) % 2 == 0):
            lay.paste((*accent, 255), (xs[shown], margin + h - max(1, self.scale), xs[shown] + cursor, margin + h))
        lay = self._effects(lay, t, intro, cycle, margin, h, accent)
        x = self.x - {"left": 0, "center": width // 2, "right": width}[self.align]
        alpha = lay.getchannel("A")
        if self.shadow:
            img.paste(_rgb(color(self.shadow, ctx)), (x + 1, self.y - margin + 1), alpha)
        img.paste(lay, (x, self.y - margin), alpha)

    def _effects(self, lay, t, intro, cycle, margin, h, accent):
        w = lay.width
        if self.animation == "glitch" and self._rnd.random() < 0.18:
            rnd = self._rnd
            for _ in range(rnd.randint(1, 3)):  # shift a few horizontal slices
                y0 = margin + rnd.randrange(max(1, h))
                y1 = min(margin + h, y0 + rnd.randint(1, max(1, h // 3)))
                band = lay.crop((0, y0, w, y1))
                lay.paste((0, 0, 0, 0), (0, y0, w, y1))
                lay.paste(band, (rnd.choice((-1, 1)) * rnd.randint(1, 3), y0))
            r, g, b, al = lay.split()  # color fringe: red one pixel to the side
            lay = Image.merge("RGBA", (ImageChops.offset(r, rnd.choice((-1, 1)), 0), g, b, al))
        k = 1.0
        if self.color_fx == "pulse":
            k = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 3))
        elif self.color_fx == "flicker":  # neon sign: mostly on, short random dips
            k = 1.0 if self._rnd.random() > 0.1 else self._rnd.uniform(0.15, 0.6)
        if self.animation == "fade":
            k *= min(1.0, t / 0.6) if t < intro else min(1.0, max(0.0, (cycle - t) / 0.6)) if self.hold else 1.0
        if self.color_fx == "shine":
            band = Image.new("L", lay.size)
            pos = (t * 0.7 % 1.8 - 0.4) * w  # a slanted highlight sweeps across, then a pause
            ImageDraw.Draw(band).polygon(
                [(pos, margin), (pos + h * 0.6, margin), (pos + h * 0.2, margin + h), (pos - h * 0.4, margin + h)],
                fill=230)
            band = band.filter(ImageFilter.GaussianBlur(max(0.6, h / 10)))
            shine = Image.new("RGBA", lay.size, (*accent, 255))
            shine.putalpha(ImageChops.multiply(band, lay.getchannel("A")))
            lay = Image.alpha_composite(lay, shine)
        if k < 1:  # dim through alpha: on a background the text fades instead of turning dark
            lay.putalpha(lay.getchannel("A").point(lambda v: int(v * k)))
        return lay

    def bounds(self, ctx, parent):
        text = bind(self.text, ctx.data) or " "
        _, width, h = self._metrics(text, ctx)
        x = self.x - {"left": 0, "center": width // 2, "right": width}[self.align]
        return (x, self.y, max(1, width), max(1, h))


def setup(api) -> None:
    api.register_node("animated_text")(AnimatedText)
