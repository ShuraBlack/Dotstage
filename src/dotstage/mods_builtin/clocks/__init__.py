"""Clock faces: word clock, analog clock, binary clock, Nixie tubes, countdown/timer and a Pomodoro
timer (controlled from the mod page /ext/clocks/, routes under /api/ext/clocks/pomodoro/).

Every element draws its whole picture into a cached image and redraws only when what it shows
changes: once a minute for the word clock, once a second for faces with seconds.

Timer via the variables webhook (sets {var.timer_end} to the Unix time 25 minutes from now):
    curl -X POST "http://dotstage.local/api/vars?token=<notify_token>" \
         -H 'Content-Type: application/json' -d '{"timer_end": "+25m"}'
"""

from __future__ import annotations

import asyncio
import datetime as dt
import functools
import math
import re
import time
from typing import Any

from fastapi import HTTPException
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from pydantic import Field, PrivateAttr

from dotstage.i18n import Lang, strftime
from dotstage.nodes.base import Context, Node, bind
from dotstage.nodes.decor import gradient, paint, rgba, scale_mask
from dotstage.nodes.primitives import color as resolve

# ---- word clock: the classic 11x10 letter grids --------------------------------------------
GRIDS = {
    "en": ["ITLISASAMPM", "ACQUARTERDC", "TWENTYFIVEX", "HALFSTENFTO", "PASTERUNINE",
           "ONESIXTHREE", "FOURFIVETWO", "EIGHTELEVEN", "SEVENTWELVE", "TENSEOCLOCK"],
    "de": ["ESKISTAFÜNF", "ZEHNZWANZIG", "DREIVIERTEL", "VORFUNKNACH", "HALBAELFÜNF",
           "EINSXAMZWEI", "DREIPMJVIER", "SECHSNLACHT", "SIEBENZWÖLF", "ZEHNEUNKUHR"],
}
# word -> (row, column, length); "_M" marks the minute word where the hour has the same word
WORDS = {
    "en": {"IT": (0, 0, 2), "IS": (0, 3, 2), "A": (1, 0, 1), "QUARTER": (1, 2, 7), "TWENTY": (2, 0, 6),
           "FIVE_M": (2, 6, 4), "HALF": (3, 0, 4), "TEN_M": (3, 5, 3), "TO": (3, 9, 2), "PAST": (4, 0, 4),
           "NINE": (4, 7, 4), "ONE": (5, 0, 3), "SIX": (5, 3, 3), "THREE": (5, 6, 5), "FOUR": (6, 0, 4),
           "FIVE": (6, 4, 4), "TWO": (6, 8, 3), "EIGHT": (7, 0, 5), "ELEVEN": (7, 5, 6),
           "SEVEN": (8, 0, 5), "TWELVE": (8, 5, 6), "TEN": (9, 0, 3), "OCLOCK": (9, 5, 6)},
    "de": {"ES": (0, 0, 2), "IST": (0, 3, 3), "FÜNF_M": (0, 7, 4), "ZEHN_M": (1, 0, 4),
           "ZWANZIG": (1, 4, 7), "VIERTEL": (2, 4, 7), "VOR": (3, 0, 3), "NACH": (3, 7, 4),
           "HALB": (4, 0, 4), "ELF": (4, 5, 3), "FÜNF": (4, 7, 4), "EIN": (5, 0, 3), "EINS": (5, 0, 4),
           "ZWEI": (5, 7, 4), "DREI": (6, 0, 4), "VIER": (6, 7, 4), "SECHS": (7, 0, 5), "ACHT": (7, 7, 4),
           "SIEBEN": (8, 0, 6), "ZWÖLF": (8, 6, 5), "ZEHN": (9, 0, 4), "NEUN": (9, 3, 4), "UHR": (9, 8, 3)},
}
HOURS = {
    "en": ["TWELVE", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "ELEVEN"],
    "de": ["ZWÖLF", "EINS", "ZWEI", "DREI", "VIER", "FÜNF", "SECHS", "SIEBEN", "ACHT", "NEUN", "ZEHN", "ELF"],
}
STEPS = {  # words between "it is" and the hour, per 5 minutes
    "en": [[], ["FIVE_M", "PAST"], ["TEN_M", "PAST"], ["A", "QUARTER", "PAST"], ["TWENTY", "PAST"],
           ["TWENTY", "FIVE_M", "PAST"], ["HALF", "PAST"], ["TWENTY", "FIVE_M", "TO"], ["TWENTY", "TO"],
           ["A", "QUARTER", "TO"], ["TEN_M", "TO"], ["FIVE_M", "TO"]],
    "de": [[], ["FÜNF_M", "NACH"], ["ZEHN_M", "NACH"], ["VIERTEL", "NACH"], ["ZWANZIG", "NACH"],
           ["FÜNF_M", "VOR", "HALB"], ["HALB"], ["FÜNF_M", "NACH", "HALB"], ["ZWANZIG", "VOR"],
           ["VIERTEL", "VOR"], ["ZEHN_M", "VOR"], ["FÜNF_M", "VOR"]],
}


def time_words(lang: str, hour: int, minute: int) -> list[str]:
    """Lit words in 5-minute steps: 14:32 -> IT IS HALF PAST TWO / ES IST HALB DREI."""
    lang = lang if lang in GRIDS else "en"
    step = minute // 5
    h = (hour + (step >= (5 if lang == "de" else 7))) % 12  # "half three" in German is 2:30
    words = ["IT", "IS"] if lang == "en" else ["ES", "IST"]
    full = step == 0
    hour_word = "EIN" if lang == "de" and full and h == 1 else HOURS[lang][h]  # "ein Uhr"
    return words + STEPS[lang][step] + [hour_word] + ([{"en": "OCLOCK", "de": "UHR"}[lang]] if full else [])


def _label(word: str) -> str:
    return {"OCLOCK": "O'CLOCK"}.get(word, word.removesuffix("_M"))


# ---- countdown ------------------------------------------------------------------------------
_YEARLY = re.compile(r"^(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?$")


def target_time(text: str, now: float) -> float | None:
    """Unix time of a countdown target: Unix seconds, ISO "2026-12-24 18:00" (local time unless it
    has an offset) or yearly "12-24" / "12-24 18:00". A yearly date stays "done" for a day,
    then the countdown moves on to next year. None = not a time (e.g. timer not set)."""
    text = str(text).strip()
    try:
        return float(text)
    except ValueError:
        pass
    m = _YEARLY.match(text)
    try:
        if m:
            month, day, hh, mm = (int(g or 0) for g in m.groups())
            year = dt.date.fromtimestamp(now).year
            t = dt.datetime(year, month, day, hh, mm).timestamp()
            return t if now < t + 86400 else dt.datetime(year + 1, month, day, hh, mm).timestamp()
        return dt.datetime.fromisoformat(text).timestamp()  # naive = local time
    except ValueError:  # bad date, or Feb 29 in a year without one
        return None


UNITS = {"en": ("DAY", "DAYS", "HRS", "MIN", "SEC"), "de": ("TAG", "TAGE", "STD", "MIN", "SEK")}
DONE = {"en": "Done!", "de": "Fertig!"}


def segments(secs: int, lang: str = "en") -> list[tuple[str, str]]:
    """Up to three (number, unit) pairs starting at the largest unit that isn't zero."""
    day, days, hrs, mins, sec = UNITS.get(lang, UNITS["en"])
    d, rest = divmod(max(0, secs), 86400)
    h, rest = divmod(rest, 3600)
    m, s = divmod(rest, 60)
    if d:
        return [(str(d), day if d == 1 else days), (f"{h:02d}", hrs), (f"{m:02d}", mins)]
    if h:
        return [(str(h), hrs), (f"{m:02d}", mins), (f"{s:02d}", sec)]
    return [(f"{m:02d}", mins), (f"{s:02d}", sec)]


# ---- drawing helpers ------------------------------------------------------------------------
def _dim(value: str, f: float) -> str:
    """Color at f times its brightness."""
    r, g, b, a = rgba(value)
    return f"#{round(r * f):02x}{round(g * f):02x}{round(b * f):02x}{a:02x}"


def _text(ctx: Context, font: str, text: str, scale: int = 1, rows: str | None = None) -> Image.Image:
    """1-bit text mask cropped to its ink. rows: crop height to the ink of these characters
    instead, so lines of one font share a baseline (e.g. digits that differ in height).
    Cached: callers must not change the returned image."""
    return _mask(ctx.font(font), text, scale, rows)


@functools.lru_cache(maxsize=512)
def _mask(f: Any, text: str, scale: int, rows: str | None) -> Image.Image:
    m = Image.new("L", (max(1, int(f.getlength(text or " "))), max(1, f.getbbox("Ag")[3])))
    d = ImageDraw.Draw(m)
    d.fontmode = "1"
    d.text((0, 0), text, fill=255, font=f)
    box = m.getbbox() or (0, 0, 1, 1)
    if rows:
        ref = _mask(f, rows, 1, None)
        box = (box[0], ref.info["top"], box[2], ref.info["top"] + ref.height)
    out = scale_mask(m.crop(box), scale)
    out.info["top"] = box[1]
    return out


def _fit(ctx: Context, options: list[tuple[str, int]], texts: list[str], w: int, h: int,
         rows: str | None = None) -> tuple[str, int, list[Image.Image]] | None:
    """First (font, scale) whose masks of all texts fit into w x h (each)."""
    for font, scale in options:
        masks = [_text(ctx, font, t, scale, rows) for t in texts]
        if all(m.width <= w and m.height <= h for m in masks):
            return font, scale, masks
    return None


BIG = [("5x7", 2), ("9x18", 1), ("7x13", 1), ("6x10", 1), ("5x7", 1), ("4x6", 1)]


class Face(Node):
    """Element that renders its whole picture into a cached image. w/h of 0 = to the parent's edge."""

    w: int = Field(0, ge=0)
    h: int = Field(0, ge=0)

    _state: Any = PrivateAttr(None)
    _cache: tuple = PrivateAttr(())

    def __setattr__(self, key: str, value: Any) -> None:
        super().__setattr__(key, value)
        if not key.startswith("_"):
            self._cache = ()  # a changed field changes the picture

    def state(self, now: float, ctx: Context) -> Any:
        """What is shown right now; the picture is only redrawn when this changes."""
        return None

    def render(self, size: tuple[int, int], ctx: Context) -> Image.Image:
        return Image.new("RGBA", size)

    def update(self, now: float, ctx: Context) -> None:
        state = self.state(time.time(), ctx)  # wall clock; `now` is the engine's clock
        if state != self._state:
            self._state = state
            self.mark_dirty()

    def bounds(self, ctx, parent):
        return (self.x, self.y, self.w or parent[0] - self.x, self.h or parent[1] - self.y)

    def draw(self, img, draw, ctx):
        size = (self.w or img.width - self.x, self.h or img.height - self.y)
        if size[0] <= 0 or size[1] <= 0:
            return
        if not self._cache or self._cache[0] != (size, self._state):
            self._cache = ((size, self._state), self.render(size, ctx))
        img.alpha_composite(self._cache[1], (self.x, self.y))


# ---- elements ---------------------------------------------------------------------------------
class WordClock(Face):
    """Word clock: the words of the time light up in 5-minute steps ("IT IS HALF PAST TWO" /
    "ES IST HALB DREI"), dots in the corners count the minutes in between. From 55x59 pixels
    (e.g. 64x64) it shows the classic letter grid, smaller areas show the lit words only."""

    lang: Lang = "en"
    color: str = "#fff1d6"
    color2: str | None = Field("#ff9a3c", description="second color: gradient from top to bottom")
    dim_color: str = Field("#1c1814", description="unlit letters and dots")
    update_hz: float = Field(1, ge=0)

    def state(self, now, ctx):
        t = time.localtime(now)
        return (tuple(time_words(self.lang, t.tm_hour, t.tm_min)), t.tm_min % 5)

    def render(self, size, ctx):
        words, dots = self._state
        w, h = size
        out = Image.new("RGBA", size)
        lit, dim = Image.new("L", size), Image.new("L", size)
        c1, c2, off = resolve(self.color, ctx), resolve(self.color2, ctx), resolve(self.dim_color, ctx)
        if w >= 55 and h >= 59:
            self._grid(ctx, size, words, lit, dim)
        else:
            self._sentence(ctx, size, words, out, c1, c2)
        # minute dots, clockwise from the top left corner
        for i, (x, y) in enumerate(((0, 0), (w - 2, 0), (w - 2, h - 2), (0, h - 2))):
            ImageDraw.Draw(lit if i < dots else dim).rectangle((x, y, x + 1, y + 1), fill=255)
        paint(out, dim, 0, 0, off)
        paint(out, lit, 0, 0, c1, c2)
        return out

    def _grid(self, ctx, size, words, lit, dim):
        lang = self.lang if self.lang in GRIDS else "en"
        on = {(r, c + i) for word in words for r, c, n in [WORDS[lang][word]] for i in range(n)}
        font = ctx.font("4x6")  # 3x5 capitals: 11 columns x 10 rows = 53 x 59 pixels
        x0, y0 = (size[0] - 53) // 2, (size[1] - 59) // 2
        draws = {True: ImageDraw.Draw(lit), False: ImageDraw.Draw(dim)}
        for d in draws.values():
            d.fontmode = "1"
        for r, row in enumerate(GRIDS[lang]):
            for c, ch in enumerate(row):
                draws[(r, c) in on].text((x0 + 5 * c, y0 + 6 * r), ch, fill=255, font=font)

    def _sentence(self, ctx, size, words, out, c1, c2):
        """Small words above (and below) the hour word, which is set large."""
        w, h = size
        keys = words[2:]  # without "it is"
        i = next(i for i, k in enumerate(keys) if k in HOURS["en"] + HOURS["de"] + ["EIN"])
        before, hour = " ".join(map(_label, keys[:i])), _label(keys[i])
        after = " ".join(map(_label, keys[i + 1:]))
        caps = "HÄÖÜ'"
        for big, scale in BIG:
            for small in ("5x7", "4x6"):
                rows = [(_text(ctx, small, s, 1, caps), False) for s in _wrap(ctx, small, before, w - 4)]
                rows.append((_text(ctx, big, hour, scale, caps), True))
                rows += [(_text(ctx, small, after, 1, caps), False)] if after else []
                total = sum(m.height for m, _ in rows) + 3 * (len(rows) - 1)
                if total <= h - 4 and all(m.width <= w - 4 for m, _ in rows):
                    break
            else:
                continue
            break
        y = (h - total) // 2
        for m, is_hour in rows:
            paint(out, m, (w - m.width) // 2, y, *((c1, c2) if is_hour else (_dim(c1, 0.8),)))
            y += m.height + 3


def _wrap(ctx: Context, font: str, text: str, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and _text(ctx, font, f"{lines[-1]} {word}").width <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


class AnalogClock(Face):
    """Analog clock: dial with hour marks, smooth (anti-aliased) hands and a seconds dot running
    around the rim. Round in the largest square that fits, centered."""

    color: str = Field("#f4eee4", description="hands")
    mark_color: str = Field("#ffb224", description="hour marks")
    second_color: str = Field("#ff4d3d", description="seconds dot and center")
    dim_color: str = Field("#2b2622", description="minute marks")
    seconds: bool = True
    update_hz: float = Field(2, ge=0)

    def state(self, now, ctx):
        t = time.localtime(now)
        return (t.tm_hour % 12, t.tm_min, t.tm_sec if self.seconds else 0)

    def render(self, size, ctx):
        hour, minute, sec = self._state
        w, h = size
        s = min(w, h)
        cx, cy, r = (w - 1) / 2, (h - 1) / 2, (s - 1) / 2

        def at(frac: float, rad: float) -> tuple[float, float]:
            a = 2 * math.pi * frac
            return cx + rad * math.sin(a), cy - rad * math.cos(a)

        out = Image.new("RGBA", size)
        d = ImageDraw.Draw(out)
        if s >= 40:  # minute marks: there is room for 60 dots; the seconds light them up in turn
            trail = _dim(resolve(self.second_color, ctx), 0.4)
            for i in range(60):
                if i % 5:
                    x, y = at(i / 60, r - 0.5)
                    lit = self.seconds and i <= sec
                    d.point((round(x), round(y)), fill=trail if lit else resolve(self.dim_color, ctx))
        mark = resolve(self.mark_color, ctx)
        for i in range(12):  # hour marks between the quarters
            if i % 3:
                p1, p2 = at(i / 12, r - 0.5), at(i / 12, r - 0.5 - s / 20)
                d.line([tuple(map(round, p1)), tuple(map(round, p2))], fill=_dim(mark, 0.6))
        # 12, 3, 6, 9: bars, symmetric around the center (round() of x.5 would make them lopsided)
        n, t = round(s / 12), 2 if s >= 48 else 1
        x0, y0 = int(cx - t / 2 + 0.5), int(cy - t / 2 + 0.5)
        left, top, right, bottom = round(cx - r), round(cy - r), round(cx + r), round(cy + r)
        for box in ((x0, top, x0 + t - 1, top + n - 1), (x0, bottom - n + 1, x0 + t - 1, bottom),
                    (left, y0, left + n - 1, y0 + t - 1), (right - n + 1, y0, right, y0 + t - 1)):
            d.rectangle(box, fill=mark)

        k = 4  # hands: drawn 4x larger, then shrunk -> smooth edges
        m = Image.new("L", (w * k, h * k))
        md = ImageDraw.Draw(m)

        def hand(frac: float, length: float, width: float) -> None:
            x1, y1 = at(frac, length)
            pts = [((cx + 0.5) * k, (cy + 0.5) * k), ((x1 + 0.5) * k, (y1 + 0.5) * k)]
            md.line(pts, fill=255, width=round(width * k))
            for px, py in pts:  # round ends
                rr = width * k / 2
                md.ellipse((px - rr, py - rr, px + rr, py + rr), fill=255)

        big = s >= 48
        hand((hour + minute / 60) / 12, r * 0.5, 3.0 if big else 2.0)
        hand((minute + sec / 60) / 60, r * 0.78, 2.0 if big else 1.4)
        paint(out, m.reduce(k), 0, 0, resolve(self.color, ctx))

        dot = Image.new("L", (w * k, h * k))
        dd = ImageDraw.Draw(dot)
        rr = (1.0 if big else 0.8) * k
        if self.seconds and not big:  # small dial: one crisp pixel reads better than a blurred dot
            d.point(tuple(round(v) for v in at(sec / 60, r - s / 10)), fill=resolve(self.second_color, ctx))
        for x, y, rad in ((*at(sec / 60, r - s / 12), rr), (cx, cy, rr)):
            if (self.seconds and big) or (x, y) == (cx, cy):
                dd.ellipse(((x + .5) * k - rad, (y + .5) * k - rad, (x + .5) * k + rad, (y + .5) * k + rad),
                           fill=255)
        paint(out, dot.reduce(k), 0, 0, resolve(self.second_color, ctx))
        return out


class BinaryClock(Face):
    """Binary clock: one column per digit of HH MM SS, bits 8-4-2-1 from top to bottom."""

    color: str = "#ffb224"
    color2: str | None = Field("#ff4f6d", description="gradient from left to right")
    dim_color: str = Field("#1a1a20", description="bits that are off")
    seconds: bool = True
    digits: bool = Field(True, description="the digits under the columns")
    update_hz: float = Field(2, ge=0)

    def state(self, now, ctx):
        return time.strftime("%H%M%S" if self.seconds else "%H%M", time.localtime(now))

    def render(self, size, ctx):
        text, (w, h) = self._state, size
        n = len(text)
        font = "5x7" if h >= 48 else "4x6"
        text_h = _text(ctx, font, "0").height + 2 if self.digits else 0
        for d in range(14, 1, -1):  # biggest bit size that fits
            g = max(1, d // 4)
            pg = 2 * g + max(1, d // 2)  # wider gap between hours, minutes and seconds
            bw = n * d + (n // 2) * g + (n // 2 - 1) * pg
            bh = 4 * d + 3 * g + text_h
            if bw <= w and bh <= h:
                break
        x0, y0 = (w - bw) // 2, (h - bh) // 2
        on, off, shine = Image.new("L", size), Image.new("L", size), Image.new("L", size)
        lbl = Image.new("L", size)
        do, df, ds = ImageDraw.Draw(on), ImageDraw.Draw(off), ImageDraw.Draw(shine)
        x = x0
        for i, ch in enumerate(text):
            v = int(ch)
            for bit in range(4 if i % 2 else 2 if i == 0 else 3):  # tens of hours: 0-2, of minutes: 0-5
                y = y0 + (3 - bit) * (d + g)
                box = (x, y, x + d - 1, y + d - 1)
                (do if v >> bit & 1 else df).rounded_rectangle(box, radius=d // 3, fill=255)
                if v >> bit & 1 and d >= 5:
                    ds.point((x + 1 + d // 6, y + 1 + d // 6), fill=255)
            if self.digits:
                m = _text(ctx, font, ch)
                lbl.paste(m, (x + (d - m.width + 1) // 2, y0 + 4 * d + 3 * g + 2))
            x += d + (g if i % 2 == 0 else pg)
        c1 = resolve(self.color, ctx)
        c2 = resolve(self.color2, ctx) or c1
        out = Image.new("RGBA", size)
        paint(out, off, 0, 0, resolve(self.dim_color, ctx))
        for mask, f in ((on, 1.0), (lbl, 0.55)):
            fill = gradient(size, [_dim(c1, f), _dim(c2, f)], "horizontal")
            out.paste(fill, (0, 0), mask)
        paint(out, shine, 0, 0, "#ffffffa0")
        return out


class NixieClock(Face):
    """Nixie tubes: glowing digits in glass tubes with a mesh, ":" as neon dots. format is
    strftime, e.g. "%H:%M" or "%H:%M:%S" (each character gets a tube)."""

    format: str = "%H:%M"
    color: str = "#ffc46b"
    color2: str | None = Field("#ff5a00", description="second color: gradient from top to bottom")
    blink: bool = Field(True, description="colon blinks every second")
    update_hz: float = Field(2, ge=0)

    def state(self, now, ctx):
        t = time.localtime(now)
        return (strftime(self.format, "en", t), self.blink and int(now) % 2 == 1)

    _glass: tuple = PrivateAttr(())  # (layout, tubes without lit digits, positions)

    def _tubes(self, size: tuple[int, int], text: str, ctx: Context) -> tuple:
        """Glass, mesh and unlit cathodes; they only change with the size and the colons' places."""
        w, h = size
        n, colons = max(1, len(text) - text.count(":")), text.count(":")
        cw, gap = (max(3, w // 20) if colons else 0), 1
        tw = min((w - colons * cw - (n - 1) * gap) // n, h * 2 // 3)
        x = (w - (n * tw + colons * cw + (n - 1) * gap)) // 2
        dome, base = max(2, tw // 4), max(2, h // 12)
        font, scale, _ = _fit(ctx, [("6x10", 2), ("5x7", 2), ("7x13", 1), ("6x10", 1), ("5x7", 1)],
                              ["0"], tw - 4, h - dome - base - 4, "0123456789") or ("4x6", 1, None)
        ghost = _text(ctx, font, "8", scale, "0123456789")
        gy = dome + (h - dome - base - ghost.height) // 2
        img, mesh = Image.new("RGBA", size), Image.new("L", size)
        d, md = ImageDraw.Draw(img), ImageDraw.Draw(mesh)
        tubes, dots = [], Image.new("L", size)
        r = 1 if cw >= 4 else 0  # colons: neon dots between the tubes
        for ch in text:
            if ch == ":":
                left = x - gap + (cw + gap - r - 1) // 2
                for fy in (gy + ghost.height // 3, gy + ghost.height * 2 // 3):
                    ImageDraw.Draw(dots).rectangle((left, fy - r // 2, left + r, fy + r - r // 2), fill=255)
                x += cw
                continue
            # glass: dark body, rounded top, a socket at the bottom
            d.rounded_rectangle((x, 0, x + tw - 1, h - 1), radius=min(tw // 2, dome + 1), fill="#0a0604",
                                outline="#3a332e")
            d.rectangle((x, h - base, x + tw - 1, h - 1), fill="#1e1c1b")
            d.line((x + 1, h - base, x + tw - 2, h - base), fill="#4a4440")
            d.line((x + 1, dome + 1, x + 1, h - base - 3), fill="#1a1614")  # reflection
            for my in range(dome + 1, h - base - 1, 2):
                md.point([(mx, my) for mx in range(x + 2 + (my // 2) % 2, x + tw - 2, 2)], fill=255)
            paint(img, ghost, x + (tw - ghost.width + 1) // 2, gy, "#22160e")
            tubes.append(x + tw // 2)
            x += tw + gap
        paint(img, mesh, 0, 0, "#1d1410")
        return img, mesh, dots, tubes, font, scale, gy

    def render(self, size, ctx):
        text, blink_off = self._state
        layout = (size, tuple(i for i, c in enumerate(text) if c == ":"), len(text))
        if not self._glass or self._glass[0] != layout:
            self._glass = (layout, self._tubes(size, text, ctx))
        img, mesh, dots, tubes, font, scale, gy = self._glass[1]
        c1 = resolve(self.color, ctx)
        c2 = resolve(self.color2, ctx) or c1
        out = img.copy()
        core = Image.new("L", size)
        for cx, ch in zip(tubes, text.replace(":", ""), strict=True):
            if ch.strip():
                m = _text(ctx, font, ch, scale, "0123456789")
                core.paste(m, (cx - m.width // 2, gy), m)
        lit = core if blink_off else ImageChops.lighter(core, dots)
        halo = lit.filter(ImageFilter.GaussianBlur(1.5 if size[1] >= 48 else 1.0)).point(_TRIPLE)
        # the mesh around a glowing digit catches its light
        paint(out, ImageChops.multiply(mesh, halo.filter(ImageFilter.GaussianBlur(2))), 0, 0, _dim(c2, 0.55))
        paint(out, halo, 0, 0, _dim(c2, 0.35))
        if blink_off:
            paint(out, dots, 0, 0, "#3a1806")
        paint(out, lit, 0, 0, c1, c2)
        return out


_TRIPLE = [min(255, v * 3) for v in range(256)]
_TOTALS: dict[float, float] = {}  # target -> time left when first seen (length of the timer bar)


class Countdown(Face):
    """Days/hours/minutes/seconds until target: a date and time "2026-12-24 18:00", a yearly date
    "12-24" (next occurrence) or a placeholder with Unix time or ISO, e.g. "{var.timer_end}"
    (see the timer template). Shows done_text when the time is up (blinking for a minute)."""

    target: str = Field("12-24", description='"2026-12-24 18:00", yearly "12-24" or "{var.timer_end}"')
    title: str = Field("", description="shown above, e.g. Christmas")
    done_text: str = Field("", description="shown when the time is up; empty = 'Done!' in lang")
    lang: Lang = "en"
    color: str = "#ffe08a"
    color2: str | None = Field("#ff7a18", description="second color: gradient from top to bottom")
    title_color: str = "#8fb8ff"
    bar_color: str | None = Field(None, description="bar with the time left since the countdown was first shown")
    track: str = "#1c1308"
    update_hz: float = Field(2, ge=0)

    def state(self, now, ctx):
        label = bind(self.title, ctx.data)
        t = target_time(bind(self.target, ctx.data), now)
        if t is None:
            return (label, None, None)
        left = t - now
        if left <= 0:
            return (label, "done", left > -60 and int(now * 2) % 2 == 1)  # blinks for a minute
        if len(_TOTALS) > 100:
            _TOTALS.clear()
        total = _TOTALS.setdefault(t, left)
        return (label, math.ceil(left), round(left / total, 3) if self.bar_color else None)

    def render(self, size, ctx):
        label, value, extra = self._state
        w, h = size
        out = Image.new("RGBA", size)
        c1, c2 = resolve(self.color, ctx), resolve(self.color2, ctx)
        lc = resolve(self.title_color, ctx)
        bar = 3 if self.bar_color else 0
        avail = h - bar
        top = _fit(ctx, [("6x10", 1), ("5x7", 1), ("4x6", 1)] if h >= 48 else [("5x7", 1), ("4x6", 1)],
                   [label], w, avail // 3) if label else None
        lab = top[2][0] if top else None
        lab_h = lab.height + 3 if lab else 0
        room = avail - lab_h
        blocks: list[tuple[Image.Image, int, int, Any, Any]] = []  # mask, x, y, color, gradient color
        if value == "done":
            text = self.done_text or DONE.get(self.lang, DONE["en"])
            for font, scale in [("7x13", 1), ("6x10", 1), ("5x7", 1), ("4x6", 1)]:  # EPX garbles lowercase
                lines = [_text(ctx, font, t, scale) for t in _wrap(ctx, font, text, (w - 2) // scale)]
                body_h = sum(m.height + 2 for m in lines) - 2
                if body_h <= room and all(m.width <= w - 2 for m in lines):
                    break
            y = 0
            for m in lines if not extra else []:  # extra: blinking, currently off
                blocks.append((m, (w - m.width) // 2, y, c1, c2))
                y += m.height + 2
        else:
            units = UNITS.get(self.lang, UNITS["en"])
            segs = segments(value, self.lang) if isinstance(value, int) else [("--", units[3]), ("--", units[4])]
            days = isinstance(value, int) and value >= 86400  # no colon after the days, a wider gap
            for font, scale in [("6x10", 2), ("5x7", 2), ("6x10", 1), ("5x7", 1), ("4x6", 1)]:
                nums = [_text(ctx, font, t, scale, "0123456789") for t, _ in segs]
                sep = scale + 2
                row_w = sum(m.width for m in nums) + sep * (len(nums) - 1) + 3 * days
                with_units = nums[0].height + 7 <= room
                if row_w <= w - 2 and (with_units or nums[0].height <= room):
                    break
            body_h = nums[0].height + (7 if with_units else 0)
            x = (w - row_w) // 2
            main = (c1, c2) if isinstance(value, int) else (_dim(lc, 0.6), None)  # None: not set
            for j, (m, (_, unit)) in enumerate(zip(nums, segs, strict=True)):
                blocks.append((m, x, 0, *main))
                if with_units:
                    u = _text(ctx, "4x6", unit)
                    blocks.append((u, x + (m.width - u.width + 1) // 2, m.height + 2, _dim(lc, 0.75), None))
                if j < len(nums) - 1 and not (days and j == 0):  # colon between h:m:s
                    for fy in (m.height // 3, m.height * 2 // 3):
                        blocks.append((Image.new("L", (scale, scale), 255), x + m.width + (sep - scale) // 2,
                                       fy - scale // 2, _dim(main[1] or main[0], 0.8), None))
                x += m.width + sep + 3 * (days and j == 0)
        y0 = (room - body_h) // 2
        if lab:
            paint(out, lab, (w - lab.width) // 2, y0, lc)
        for m, x, y, fill, fill2 in blocks:
            paint(out, m, x, y0 + lab_h + y, fill, fill2)
        if self.bar_color:
            d = ImageDraw.Draw(out)
            d.rectangle((0, h - 1, w - 1, h - 1), fill=resolve(self.track, ctx))
            ratio = 0.0 if value == "done" else (extra or 0.0) if isinstance(value, int) else 0.0
            filled = round(w * ratio)
            if filled > 0:
                out.alpha_composite(gradient((filled, 1), [resolve(self.bar_color, ctx), c1], "horizontal"),
                                    (0, h - 1))
        return out


# ---- pong -----------------------------------------------------------------------------------
PONG_CROSSINGS = 40  # per minute: one every 1.5 s


def pong_sizes(w: int, h: int) -> tuple[int, int, int]:
    """Ball, paddle width and paddle height in pixels."""
    return (2 if min(w, h) >= 24 else 1), max(1, w // 32), max(3, h // 5)


def pong(now: float, w: int, h: int) -> tuple[float, float, float, float]:
    """Ball x, y and the tops of the left and right paddle at a wall-clock time. A pure function of
    the time, so the rallies line up with the minutes: the last crossing of a minute flies past the
    paddle opposite the side that scores (minutes on the right, hours on the left at full hours);
    the next minute starts with a serve from the middle."""
    t = time.localtime(now)
    ball, pw, ph = pong_sizes(w, h)
    near, far = 1 + pw, w - 1 - pw - ball  # ball x touching the left / right paddle
    start = "R" if t.tm_min == 0 else "L"  # who missed at the start of this minute
    end = "R" if t.tm_min == 59 else "L"  # who misses at its end
    n = PONG_CROSSINGS + (start != end)  # an odd number of crossings ends on the other side
    dur = 60 / n
    k, p = divmod((min(t.tm_sec, 59) + now % 1) / dur, 1)
    from_left = (start == "L") == (k % 2 == 0)
    a, b = (near, far) if from_left else (far, near)
    if k == 0:
        a = (near + far) / 2
    last = k == n - 1
    if last:
        b = w if from_left else -ball  # out of the court

    def ball_y(s: float) -> float:
        span = h - ball
        way = 0.45 * h * (s + 1.6 * math.sin(s * 0.5))  # vertical way so far: the speed varies, never reverses
        return span - abs(way % (2 * span) - span)

    def aim(s: float) -> float:  # paddle top that centers it on the ball
        return ball_y(s) + ball / 2 - ph / 2

    def dodge(s: float) -> float:  # how a missing paddle stays clear of the ball, towards the roomier side
        return (ph / 2 + ball / 2 + 2) * (-1 if ball_y(s) + ball / 2 > h / 2 else 1)

    mid = (h - ph) / 2
    toward = mid + (aim(now) - mid) * p  # the paddle the ball heads to closes in on it
    if last:
        toward += dodge(now + (1 - p) * dur) * p
    begin = now - p * dur
    away = aim(begin) + (dodge(begin) if k == 0 else 0)  # the other one returns to the middle
    away += (mid - away) * p
    left, right = (away, toward) if from_left else (toward, away)
    return a + (b - a) * p, ball_y(now), min(max(left, 0), h - ph), min(max(right, 0), h - ph)


class PongClock(Face):
    """Pong as a clock: two paddles play by themselves, the score shows the hours (left) and the
    minutes (right). When a number has to change, the other paddle misses the ball, so the score
    always equals the time."""

    color: str = Field("#f4f4f4", description="ball and paddles")
    score_color: str = "#5f8dff"
    net_color: str = "#33333d"
    update_hz: float = Field(30, ge=0)

    def state(self, now, ctx):
        return int(now * self.update_hz) if self.update_hz else int(now)

    def render(self, size, ctx):
        w, h = size
        now = self._state / (self.update_hz or 1)
        x, y, left, right = pong(now, w, h)
        ball, pw, ph = pong_sizes(w, h)
        out = Image.new("RGBA", size)
        d = ImageDraw.Draw(out)
        for ny in range(1, h, 4):  # dashed net
            d.line((w // 2, ny, w // 2, ny + 1), fill=resolve(self.net_color, ctx))
        fit = _fit(ctx, [("5x7", 2), ("6x10", 1), ("5x7", 1), ("4x6", 1)], ["88"], w // 2 - 2 * pw - 6, h // 3,
                   "0123456789")
        font, scale = fit[:2] if fit else ("4x6", 1)
        for text, cx in zip(time.strftime("%H %M", time.localtime(now)).split(), (w // 4, w * 3 // 4), strict=True):
            m = _text(ctx, font, text, scale, "0123456789")
            paint(out, m, cx - m.width // 2, 2, resolve(self.score_color, ctx))
        c = resolve(self.color, ctx)
        d.rectangle((1, round(left), pw, round(left) + ph - 1), fill=c)
        d.rectangle((w - 1 - pw, round(right), w - 2, round(right) + ph - 1), fill=c)
        d.rectangle((round(x), round(y), round(x) + ball - 1, round(y) + ball - 1), fill=c)
        return out


# ---- pomodoro -------------------------------------------------------------------------------
PHASE_LABELS = {"en": {"focus": "FOCUS", "short": "BREAK", "long": "LONG BREAK"},
                "de": {"focus": "FOKUS", "short": "PAUSE", "long": "LANGE PAUSE"}}
PHASE_NOTES = {"en": {"focus": "Back to focus", "short": "Time for a break", "long": "Time for a long break"},
               "de": {"focus": "Zurück zum Fokus", "short": "Zeit für eine Pause", "long": "Zeit für eine lange Pause"}}


class PomodoroTimer:
    """The one shared Pomodoro timer, controlled from the mod page (/ext/clocks/). Lives in memory:
    survives page reloads, not restarts. Times are Unix seconds; `cfg` is a pomodoro element
    (its minutes and rounds). A phase that runs out waits for Start; Skip keeps it running."""

    def __init__(self) -> None:
        self.handle: Any = None  # asyncio timer for the end of the running phase
        self.reset(0, None)

    def reset(self, now: float, cfg: Any) -> None:
        self.phase, self.round, self.running = "focus", 1, False
        self.ends_at, self.left, self.total = 0.0, None, None  # left/total None: the whole phase, from cfg

    def length(self, cfg: Any) -> float:
        return 60.0 * {"focus": cfg.focus, "short": cfg.short_break, "long": cfg.long_break}[self.phase]

    def remaining(self, now: float, cfg: Any) -> float:
        if self.running:
            return max(0.0, self.ends_at - now)
        return self.length(cfg) if self.left is None else self.left

    def start(self, now: float, cfg: Any) -> None:
        if not self.running:
            self.total = self.total or self.length(cfg)
            self.ends_at, self.running = now + self.remaining(now, cfg), True

    def pause(self, now: float, cfg: Any) -> None:
        if self.running:
            self.left, self.running = self.remaining(now, cfg), False

    def skip(self, now: float, cfg: Any) -> None:
        running = self.running
        if self.phase != "focus":
            self.phase, self.round = "focus", 1 if self.phase == "long" else self.round + 1
        else:
            self.phase = "long" if self.round >= cfg.rounds else "short"
        self.running, self.left, self.total = False, None, None
        if running:
            self.start(now, cfg)

    def due(self, now: float) -> bool:
        return self.running and now >= self.ends_at

    def state(self, now: float, cfg: Any) -> dict:
        left = self.remaining(now, cfg)
        return {"phase": self.phase, "round": self.round, "rounds": cfg.rounds, "running": self.running,
                "left": math.ceil(left), "total": round(self.total or self.length(cfg)), "lang": cfg.lang,
                "color": getattr(cfg, PHASE_FIELDS[self.phase])}


TIMER = PomodoroTimer()
PHASE_FIELDS = {"focus": "focus_color", "short": "break_color", "long": "long_color"}


class Pomodoro(Face):
    """Pomodoro timer: phase (focus / break / long break), time left and a progress ring (bar on
    flat areas) in the phase's color, dots for the rounds. Started, paused and skipped from the
    clocks mod page (/ext/clocks/ on Dotstage); the minutes here are used when a phase starts."""

    focus: int = Field(25, ge=1, le=180, description="focus minutes")
    short_break: int = Field(5, ge=1, le=60, description="break minutes")
    long_break: int = Field(15, ge=1, le=120, description="long break minutes")
    rounds: int = Field(4, ge=1, le=12, description="focus rounds until the long break")
    lang: Lang = "en"
    color: str = Field("#fff3e6", description="digits")
    focus_color: str = "#ff4d3d"
    break_color: str = "#3ee58e"
    long_color: str = "#4da3ff"
    update_hz: float = Field(2, ge=0)

    def state(self, now, ctx):
        s = TIMER.state(now, self)
        return (s["phase"], s["round"], s["running"], s["left"], round(s["left"] / max(1, s["total"]), 3))

    def render(self, size, ctx):
        phase, rnd, running, left, ratio = self._state
        w, h = size
        out = Image.new("RGBA", size)
        pc = resolve(getattr(self, PHASE_FIELDS[phase]), ctx)
        digits = resolve(self.color, ctx) if running else _dim(resolve(self.color, ctx), 0.45)  # dim = paused
        label = PHASE_LABELS.get(self.lang, PHASE_LABELS["en"])[phase]
        text = f"{left // 60:02d}:{left % 60:02d}"
        ring = w >= 48 and h >= 48
        if ring:  # round: ring of the time left, label above and dots below the time inside it
            s = min(w, h)
            box = ((w - s) // 2, (h - s) // 2, (w + s) // 2 - 1, (h + s) // 2 - 1)
            d = ImageDraw.Draw(out)
            d.ellipse(box, outline=_dim(pc, 0.2), width=3)
            if ratio > 0:
                d.arc(box, -90, -90 + 360 * ratio, fill=pc, width=3)
            inner = s - 14
            fit = _fit(ctx, BIG, [text], inner, inner // 3, "0123456789")
            lab = _fit(ctx, [("5x7", 1), ("4x6", 1)], [label], inner - 8, 7)
        else:  # flat: label and dots on top, time in the middle, bar at the bottom
            fit = _fit(ctx, BIG, [text], w - 2, h - 12, "0123456789")
            lab = _fit(ctx, [("5x7", 1), ("4x6", 1)], [label], w - 3 * rnd - 4, 7)
        num = fit[2][0] if fit else _text(ctx, "4x6", text)
        lab_m = lab[2][0] if lab else _text(ctx, "4x6", label)
        n = self.rounds
        dot = 3 if ring and n <= 8 else 2 if ring or w >= 3 * n + lab_m.width + 4 else 1
        dots_w = n * (dot + 1) - 1
        if ring:
            y = (h - num.height) // 2
            paint(out, lab_m, (w - lab_m.width) // 2, y - lab_m.height - 4, pc)
            dx, dy = (w - dots_w) // 2, y + num.height + 4
        else:
            y = 8 + (h - 11 - num.height) // 2
            paint(out, lab_m, 1, 1, pc)
            dx, dy = w - dots_w - 1, 1 + (lab_m.height - dot) // 2
            d = ImageDraw.Draw(out)
            d.rectangle((0, h - 2, w - 1, h - 1), fill=_dim(pc, 0.2))
            if ratio > 0:
                d.rectangle((0, h - 2, max(0, round(w * ratio) - 1), h - 1), fill=pc)
        paint(out, num, (w - num.width) // 2, y, digits)
        for i in range(n):  # finished focus rounds bright, the current one dim
            done = i < rnd - 1 or (i == rnd - 1 and phase != "focus")
            fill = pc if done else _dim(pc, 0.45 if i == rnd - 1 else 0.15)
            d.rectangle((dx + i * (dot + 1), dy, dx + i * (dot + 1) + dot - 1, dy + dot - 1), fill=fill)
        return out


# ---- sunrise alarm and year progress ----------------------------------------------------------
SKY = [(0.0, ["#02030c", "#050a1c", "#0b1430"]), (0.35, ["#0a0f2e", "#3a1f4f", "#a03c4a"]),
       (0.7, ["#284a8c", "#d0607a", "#ff9a48"]), (1.0, ["#5fa0e0", "#ffc08a", "#ffe6a8"])]


def _mix(a: str, b: str, f: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(rgba(a)[:3], rgba(b)[:3], strict=True))


def sunrise_progress(wake: str, now: float, duration: float, hold: float) -> float:
    """0 = night, 1 = sunrise done: rises over the `duration` minutes before the wake time "HH:MM",
    stays 1 for `hold` minutes after it. A wake time that isn't HH:MM gives 0."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", wake)
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return 0.0
    t = time.localtime(now)
    now_min = t.tm_hour * 60 + t.tm_min + t.tm_sec / 60
    wake_min = int(m[1]) * 60 + int(m[2])
    if (now_min - wake_min) % 1440 < hold:
        return 1.0
    until = (wake_min - now_min) % 1440
    return 1 - until / duration if until <= duration else 0.0


class Sunrise(Face):
    """Sunrise alarm sky: night until `duration` minutes before the wake time, then the sky slowly
    brightens and the sun rises; it stays light for `hold` minutes after. Only the picture changes:
    the LED brightness ramps up only with brightness windows under System → Schedule (e.g. 06:00-06:10
    at 20 %, 06:10-06:20 at 50 %, from 06:20 at 100 %)."""

    wake: str = Field("06:30", description='wake time "HH:MM" or a placeholder like {var.wake}')
    duration: float = Field(30, ge=1, le=180, description="minutes the sunrise takes")
    hold: float = Field(30, ge=0, le=720, description="minutes it stays light after the wake time")
    update_hz: float = Field(1, ge=0)

    def state(self, now, ctx):
        return round(sunrise_progress(bind(self.wake, ctx.data), now, self.duration, self.hold) * 100)

    def render(self, size, ctx):
        w, h = size
        p = self._state / 100
        k = next(i for i in range(1, len(SKY)) if p <= SKY[i][0])
        (p0, c0), (p1, c1) = SKY[k - 1], SKY[k]
        f = (p - p0) / (p1 - p0)
        out = gradient(size, [_mix(a, b, f) for a, b in zip(c0, c1, strict=True)])
        d = ImageDraw.Draw(out)
        horizon = round(h * 0.8)
        stars = max(0.0, 1 - p * 2.5)  # fade out at dawn
        for i in range(w * h // 45 if stars else 0):  # fixed spots, spread evenly (R2 sequence)
            x, y = int(i * 0.7548777 % 1 * w), int(i * 0.5698403 % 1 * horizon * 0.75)
            d.point((x, y), fill=(255, 255, 240, round(stars * (90 + 120 * (i % 3 == 0)))))
        r = max(3, w // 9)
        rise = max(0.0, (p - 0.35) / 0.65)
        sx, sy = w * 0.72, horizon + r - rise * 2.4 * r
        if rise > 0:
            glow = Image.new("L", size)
            ImageDraw.Draw(glow).ellipse((sx - 3 * r, sy - 2 * r, sx + 3 * r, sy + 2 * r), fill=round(150 * rise))
            halo = Image.new("RGBA", size, (255, 140, 60, 0))
            halo.putalpha(glow.filter(ImageFilter.GaussianBlur(r)))
            out.alpha_composite(halo)
            d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=_mix("#ff4a20", "#ffe070", rise))
        hill = _mix("#03030a", "#2a1a24", p)
        d.polygon([(0, horizon - 2), (w * 0.3, horizon - h * 0.08), (w * 0.55, horizon), (w * 0.8, horizon - h * 0.05),
                   (w, horizon - 1), (w, h), (0, h)], fill=hill)
        return out


YEAR_WORDS = {"en": ("Day", "W", "Q"), "de": ("Tag", "KW", "Q")}


class YearProgress(Face):
    """How much of the year is over: the percentage big, a bar with quarter marks, the day of the
    year ("Day 345/365"), the ISO week and the quarter."""

    lang: Lang = "en"
    color: str = "#ffe08a"
    color2: str | None = Field("#ff7a18", description="second color: gradient from top to bottom")
    label_color: str = "#8fb8ff"
    bar_color: str = "#3a7bd5"
    track: str = "#141a2a"
    update_hz: float = Field(0.1, ge=0)

    def state(self, now, ctx):
        d = dt.date.fromtimestamp(now)
        days = dt.date(d.year, 12, 31).timetuple().tm_yday  # 365 or 366
        return (d.year, d.timetuple().tm_yday, days, d.isocalendar().week, (d.month - 1) // 3 + 1)

    def render(self, size, ctx):
        year, day, days, week, quarter = self._state
        w, h = size
        out = Image.new("RGBA", size)
        word_day, word_week, word_q = YEAR_WORDS.get(self.lang, YEAR_WORDS["en"])
        small = "4x6" if h < 48 else "5x7"
        lc, c1, c2 = resolve(self.label_color, ctx), resolve(self.color, ctx), resolve(self.color2, ctx)
        top_l, top_r = _text(ctx, small, str(year)), _text(ctx, small, f"{word_week}{week} {word_q}{quarter}")
        bottom = _text(ctx, small, f"{word_day} {day}/{days}")
        bar_h = 3 if h < 48 else 5
        room = h - top_l.height - bottom.height - bar_h - 4
        pct = 100 * day / days
        texts = [f"{pct:.1f}%", f"{pct:.0f}%"]
        big = None
        for text in texts:  # one decimal when it fits big enough, else a whole number
            big = _fit(ctx, [("5x7", 3), ("6x10", 2), ("5x7", 2), ("9x18", 1), ("6x10", 1), ("5x7", 1)],
                       [text], w - 2, room, "0123456789%")
            if big and big[1] > 1:
                break
        paint(out, top_l, 1, 0, _dim(lc, 0.8))
        paint(out, top_r, w - top_r.width - 1, 0, lc)
        if big:
            m = big[2][0]
            paint(out, m, (w - m.width) // 2, top_l.height + 1 + (room - m.height) // 2, c1, c2)
        y = h - bottom.height - bar_h - 2
        d = ImageDraw.Draw(out)
        d.rectangle((0, y, w - 1, y + bar_h - 1), fill=resolve(self.track, ctx))
        filled = round(w * day / days)
        if filled > 0:
            out.alpha_composite(gradient((filled, bar_h), [resolve(self.bar_color, ctx), c1], "horizontal"), (0, y))
        for q in (1, 2, 3):  # quarter marks
            d.line((w * q // 4, y, w * q // 4, y + bar_h - 1), fill=(0, 0, 0, 160))
        paint(out, bottom, (w - bottom.width) // 2, h - bottom.height, _dim(lc, 0.9))
        return out


def _pomodoro_settings(scenes: Any) -> Pomodoro:
    """The pomodoro element of the scene on screen, else of any saved scene, else the defaults."""
    current = scenes.scenes.get(scenes.current_id() or "")
    for scene in (current, *scenes.scenes.values()):
        stack = list(getattr(scene, "children", []))
        while stack:
            node = stack.pop()
            if isinstance(node, Pomodoro):
                return node
            stack += getattr(node, "children", [])
    return Pomodoro()


def setup(api) -> None:
    for name, cls in (("word_clock", WordClock), ("analog_clock", AnalogClock),
                      ("binary_clock", BinaryClock), ("nixie_clock", NixieClock), ("countdown", Countdown),
                      ("pomodoro", Pomodoro), ("pong_clock", PongClock), ("sunrise", Sunrise),
                      ("year_progress", YearProgress)):
        api.register_node(name)(cls)

    def publish() -> None:  # for playlist conditions, e.g. pomodoro.running "set" pins the timer scene
        api.data["pomodoro.phase"] = TIMER.phase
        api.data["pomodoro.running"] = TIMER.running

    def finish() -> None:
        """End of the running phase: on to the next one (waiting for Start) and say so on the matrix."""
        cfg = _pomodoro_settings(api.scenes)
        if TIMER.due(time.time()):
            TIMER.running = False
            TIMER.skip(time.time(), cfg)
            lang = cfg.lang if cfg.lang in PHASE_NOTES else "en"
            api.notify(PHASE_NOTES[lang][TIMER.phase], color=getattr(cfg, PHASE_FIELDS[TIMER.phase]), duration=8)
        publish()

    @api.router.get("/pomodoro/state")
    async def pomodoro_state() -> dict:
        finish()
        return TIMER.state(time.time(), _pomodoro_settings(api.scenes))

    @api.router.post("/pomodoro/{action}")
    async def pomodoro_action(action: str) -> dict:
        if action not in ("start", "pause", "skip", "reset"):
            raise HTTPException(404, "unknown action")
        finish()  # a phase that ran out (the timer below fires a bit late at most)
        now, cfg = time.time(), _pomodoro_settings(api.scenes)
        getattr(TIMER, action)(now, cfg)
        if TIMER.handle:
            TIMER.handle.cancel()
        TIMER.handle = (asyncio.get_running_loop().call_later(TIMER.ends_at - now + 0.05, finish)
                        if TIMER.running else None)
        publish()
        return TIMER.state(now, cfg)
