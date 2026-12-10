"""English promo video: the real web UI on the left, the live panel next to it, captions on top.

    python scripts/make_video.py            -> out/dotstage-promo.mp4 (1920x1080, 30 fps, no audio)
    python scripts/make_video.py --music track.mp3 --bpm 110 --drop 17.46 --volume -6.5

With --music, the intro sits on the build-up and the first chapter starts on the drop (seconds into
the track); every cut is snapped to the beat grid either way. The track is not in the repository:
stock music licenses (e.g. Pixabay) allow it in a video, not redistributing the file itself.

Same requirements as make_media.py (built web UI, `pip install -e .[docs]`, Chromium or Edge) plus ffmpeg.
Records in real time: one thread samples the panel at 30 fps while Playwright screenshots the UI.
Then every video frame is composed from the newest UI shot and panel frame at that moment, with
staggered entrances, overlapping slide transitions and a camera that zooms in on the cursor.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import gen_docs
import make_media as mm  # sets up sys.path for gen_docs and dotstage
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from dotstage.app import App
from dotstage.i18n import localize_template

OUT = mm.ROOT / "out" / "dotstage-promo.mp4"
W, H, FPS = 1920, 1080, 30
TRANS = 0.45  # seconds two segments overlap while one slides out and the next comes in
ACCENT = (255, 178, 36)  # brand amber, docs/brand/dotstage-icon.svg
EXTRA = {"fire": "effects/fire", "aquarium": "effects/aquarium"}  # scenes only the video pins
UI_SIZE = (1152, 720)  # 1440x900 screenshots at 0.8
PHONE_SIZE = (360, 780)
TOP = 280  # y of the UI card


def font(size: int, weight: str = "") -> ImageFont.FreeTypeFont:
    try:  # shortcut: Windows Segoe UI, falls back to PIL's default font elsewhere
        return ImageFont.truetype(f"C:/Windows/Fonts/segoeui{weight}.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


class Recorder:
    def __init__(self, page, app: App):
        self.page, self.app = page, app
        self.t0 = time.monotonic()
        self.panel: list[tuple[float, Image.Image]] = []
        self.shots: list[tuple[float, bytes]] = []
        self.mouse: list[tuple[float, tuple[float, float]]] = []
        self.clicks: list[tuple[float, float, float]] = []
        self.pins: list[float] = []
        self.segments: list[dict] = []
        self.running = True
        threading.Thread(target=self._sample, daemon=True).start()

    def now(self) -> float:
        return time.monotonic() - self.t0

    def _sample(self) -> None:
        while self.running:
            if self.app.frame is not None:
                self.panel.append((self.now(), self.app.frame))  # show() stores a fresh copy each frame
            time.sleep(1 / FPS)

    def cut(self) -> None:
        """End the current segment here: navigation and setup in between are not part of the video."""
        if self.segments and "end" not in self.segments[-1]:
            self.segments[-1]["end"] = self.now()

    def begin(self, kind: str, title: str, sub: str = "", **extra) -> None:
        self.cut()
        self.segments.append({"kind": kind, "title": title, "sub": sub, "start": self.now(), "speed": 1.0, **extra})
        if kind != "title":
            self.snap()

    def snap(self) -> None:
        t = self.now()
        png = self.page.screenshot()
        self.shots.append(((t + self.now()) / 2, png))

    def hold(self, seconds: float) -> None:
        end = self.now() + seconds
        while self.now() < end:
            if self.segments[-1]["kind"] == "title":
                time.sleep(0.05)
            else:
                self.snap()

    def move(self, x: float, y: float) -> None:
        self.page.mouse.move(x, y)
        self.mouse.append((self.now(), (x, y)))

    def click(self, x: float, y: float) -> None:
        self.page.mouse.click(x, y)
        self.clicks.append((self.now(), x, y))

    def pin(self, scene: str, request=None) -> None:
        (request or self.page.request).post(f"/api/scenes/{scene}/pin")
        self.pins.append(self.now())

    def finish(self) -> None:
        self.cut()
        self.running = False


def editor(rec: Recorder) -> None:
    """make_media.hero's flow at video speed: add a weather icon, size it, drag it into place."""
    page = rec.page
    mouse = [700.0, 800.0]

    def glide(x: float, y: float, steps: int = 10) -> None:
        x0, y0 = mouse
        for i in range(1, steps + 1):
            e = 0.5 - math.cos(math.pi * i / steps) / 2  # ease in-out, like a hand
            mouse[:] = [x0 + (x - x0) * e, y0 + (y - y0) * e]
            rec.move(*mouse)
            page.wait_for_timeout(18)
        rec.snap()

    def center(locator) -> tuple[float, float]:
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    rec.move(*mouse)
    rec.hold(0.5)
    glide(*center(page.get_by_role("button", name="Element")))
    rec.click(*mouse)
    rec.hold(0.4)
    glide(*center(page.locator(".ptile", has_text="Weather icon")))
    rec.click(*mouse)
    rec.hold(0.6)
    glide(*center(mm.field(page, "Size")))
    rec.click(*mouse)
    page.keyboard.press("Control+A")
    for ch in "20":
        page.keyboard.type(ch)
        rec.hold(0.15)
    page.keyboard.press("Enter")
    rec.hold(0.5)
    canvas = page.locator(".stagewrap canvas").first.bounding_box()
    px = canvas["width"] / 64
    glide(canvas["x"] + 10 * px, canvas["y"] + 10 * px)
    page.mouse.down()
    rec.clicks.append((rec.now(), *mouse))
    x0, y0, x1, y1 = canvas["x"] + 10 * px, canvas["y"] + 10 * px, canvas["x"] + 32 * px, canvas["y"] + 52 * px
    for i in range(1, 17):  # screenshot during the drag, so the icon visibly travels
        e = 0.5 - math.cos(math.pi * i / 16) / 2
        mouse[:] = [x0 + (x1 - x0) * e, y0 + (y1 - y0) * e]
        rec.move(*mouse)
        rec.snap()
    page.mouse.up()
    rec.hold(1.6)


def record(base: str, app: App) -> Recorder:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = mm.browser(p)
        ctx = b.new_context(viewport=mm.VIEW, base_url=base, locale="en-US")
        ctx.add_init_script("localStorage.setItem('dotstage.lang', 'en')")
        page = ctx.new_page()
        page.request.post("/api/setup", data={"password": mm.PASSWORD})
        rec = Recorder(page, app)

        def go(route: str, scene: str | None = None) -> None:
            rec.cut()
            page.goto(f"/#{route}")
            if scene:
                rec.pin(scene)
            page.wait_for_timeout(1300)

        rec.pin("plasma-clock")
        page.wait_for_timeout(500)
        rec.begin("title", "Dotstage", "Your LED matrix, designed in the browser.")
        rec.hold(3.2)

        go("/", "dashboard")
        rec.begin("ui", "Your wall, at a glance", "Weather, calendar, departures and music on a HUB75 LED panel.")
        rec.hold(3.4)

        go("/scenes/desk")
        page.get_by_role("button", name="Live edit").click()  # the panel now shows the scene being edited
        page.wait_for_timeout(800)
        rec.begin("ui", "Design scenes visually", "Drag, drop and resize. The panel follows live.",
                  cursor=True, speed=1.4)
        editor(rec)
        page.get_by_role("button", name="Live edit").click()

        go("/scenes", "word-clock")
        rec.begin("ui", "Start from templates", "Clocks, dashboards, effects and more, ready to tweak.")
        for scene in ("sun-moon", "plasma-clock", "forecast", "air"):
            rec.hold(0.75)
            rec.pin(scene)
        rec.hold(0.9)

        go("/playlist", "departures")
        rec.begin("ui", "Playlists with rules", "Departures on weekday mornings, music only while it plays.")
        rec.hold(3.2)

        go("/services", "music")
        rec.begin("ui", "Connect your services", "Spotify, Google Calendar, Home Assistant, weather, transit and more.")
        rec.hold(1.6)
        rec.pin("calendar")
        rec.hold(1.7)

        go("/mods", "fire")
        # past the storage/RAM cards: they show this computer, not a Pi (as make_media does)
        page.locator("input.search, input[placeholder^='Search']").first.evaluate(
            "e => { e.scrollIntoView({block: 'start'}); scrollBy(0, -90) }")
        rec.begin("ui", "Extend it with mods", "Install new scenes, effects and services in one click.")
        rec.hold(1.6)
        rec.pin("aquarium")
        rec.hold(1.7)

        rec.cut()
        phone = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                              has_touch=True, base_url=base, locale="en-US", storage_state=ctx.storage_state())
        phone.add_init_script("localStorage.setItem('dotstage.lang', 'en')")
        rec.page = phone.new_page()
        rec.page.goto("/#/")
        rec.pin("clock", page.request)
        rec.page.wait_for_timeout(1300)
        rec.begin("phone", "Control it from any device", "No app to install. Push notifications with one HTTP call.")
        rec.hold(1.0)
        page.request.post("/api/notify", data={"title": "Washer done", "text": "Laundry is ready",
                                               "color": "#3ddc84", "duration": 3})
        rec.pins.append(rec.now())  # the overlay pops in like a scene change
        rec.hold(3.0)

        rec.cut()
        rec.pin("plasma-clock", page.request)
        rec.begin("title", "Dotstage", "Open source · MIT · Raspberry Pi + HUB75", url="github.com/ShuraBlack/Dotstage")
        rec.hold(3.8)
        rec.finish()
        b.close()
    return rec


# ---- motion ---------------------------------------------------------------------------------------

def clamp(x: float) -> float:
    return min(1.0, max(0.0, x))


def ease(x: float) -> float:  # ease-out cubic
    return 1 - (1 - clamp(x)) ** 3


def back(x: float) -> float:  # ease-out with a little overshoot, for pops
    x, c = clamp(x), 1.9
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def latest(items: list, t: float, lo: float):
    """Newest item recorded in [lo, t]; the first one after lo if none yet."""
    best = None
    for ts, item in items:
        if ts < lo:
            continue
        if ts > t:
            return best if best is not None else item
        best = item
    return best


def faded(img: Image.Image, a: float) -> Image.Image:
    if a >= 1:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: round(v * a)))
    return out


def put(layer: Image.Image, img: Image.Image, xy: tuple[float, float], a: float = 1, s: float = 1) -> None:
    """Paste img scaled by s around its own centre, at alpha a."""
    if a <= 0.01:
        return
    x, y = xy
    if abs(s - 1) > 0.002:
        w, h = max(1, round(img.width * s)), max(1, round(img.height * s))
        x, y = x + (img.width - w) / 2, y + (img.height - h) / 2
        img = img.resize((w, h), Image.BILINEAR)
    x, y = round(x), round(y)
    if x < 0 or y < 0:  # alpha_composite wants a non-negative destination
        img = img.crop((max(0, -x), max(0, -y), img.width, img.height))
        x, y = max(0, x), max(0, y)
    layer.alpha_composite(faded(img, a), (x, y))


def text_img(text: str, f: ImageFont.FreeTypeFont, fill) -> Image.Image:
    box = f.getbbox(text)
    img = Image.new("RGBA", (box[2] + 4, box[3] + 12))
    ImageDraw.Draw(img).text((0, 0), text, font=f, fill=fill)
    return img


def background() -> Image.Image:
    """Larger than the video: the camera drifts over it."""
    bw, bh = W + 480, H + 320
    glow = Image.new("RGB", (bw, bh), (9, 10, 13))
    d = ImageDraw.Draw(glow)
    d.ellipse((bw * 0.55, -bh * 0.35, bw * 1.2, bh * 0.55), fill=(70, 46, 8))  # warm brand light
    d.ellipse((-bw * 0.2, bh * 0.45, bw * 0.4, bh * 1.3), fill=(14, 26, 48))
    d.ellipse((bw * 0.3, bh * 0.7, bw * 0.6, bh * 1.1), fill=(40, 16, 46))
    return glow.filter(ImageFilter.GaussianBlur(200))


class Card:
    """A screenshot as a rounded window with a border and a soft shadow; masks cached per size."""

    def __init__(self) -> None:
        self.masks: dict[tuple, tuple[Image.Image, Image.Image, Image.Image]] = {}

    def __call__(self, shot: Image.Image, size: tuple[int, int]) -> tuple[Image.Image, Image.Image]:
        if size not in self.masks:
            r = 18
            mask = Image.new("L", size)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=r, fill=255)
            border = Image.new("RGBA", size)
            ImageDraw.Draw(border).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=r,
                                                     outline=(70, 74, 84), width=2)
            sh = Image.new("RGBA", (size[0] + 160, size[1] + 160))
            ImageDraw.Draw(sh).rounded_rectangle((80, 100, size[0] + 80, size[1] + 100), radius=r, fill=(0, 0, 0, 190))
            self.masks[size] = (mask, border, sh.filter(ImageFilter.GaussianBlur(34)))
        mask, border, sh = self.masks[size]
        out = Image.new("RGBA", size)
        out.paste(shot.convert("RGB").resize(size, Image.BILINEAR), mask=mask)
        out.alpha_composite(border)
        return out, sh


class Composer:
    def __init__(self, rec: Recorder, wordmark: Image.Image, bpm: float):
        self.rec, self.wordmark = rec, wordmark
        self.beat = 60 / bpm
        self.T = 0.0
        self.card = Card()
        self.decoded: dict[int, Image.Image] = {}
        self.panels: dict[tuple, Image.Image] = {}
        self.cams: dict[int, list[float]] = {}
        self.f_num, self.f_h1, self.f_sub, self.f_small = font(22, "b"), font(64, "b"), font(30, "l"), font(22)
        self.texts: dict[tuple, Image.Image] = {}
        segs = rec.segments
        unit = 2 * self.beat  # cuts land on every second beat
        out = 0.0
        for k, s in enumerate(segs):
            span = s["end"] - s["start"]
            shown = max(2, round(span / s["speed"] / unit)) * unit  # time until the next cut
            s["dur"] = shown + (TRANS if k < len(segs) - 1 else 0)
            s["speed"] = span / s["dur"]  # slightly faster or slower so the cut is on the beat
            s["at"] = out
            out += shown
        self.total = out
        self.drop = segs[1]["at"]  # the first chapter
        self.n_ui = sum(s["kind"] != "title" for s in segs)

    def text(self, text: str, f, fill) -> Image.Image:
        key = (text, id(f), fill)
        if key not in self.texts:
            self.texts[key] = text_img(text, f, fill)
        return self.texts[key]

    def shot(self, png: bytes) -> Image.Image:
        if id(png) not in self.decoded:
            if len(self.decoded) > 30:
                self.decoded.clear()
            self.decoded[id(png)] = Image.open(io.BytesIO(png)).convert("RGB")
        return self.decoded[id(png)]

    def panel(self, rt: float, lo: float, scale: int) -> Image.Image | None:
        raw = latest(self.rec.panel, rt, lo)
        if raw is None:
            return None
        key = (raw.tobytes(), scale)
        if key not in self.panels:
            if len(self.panels) > 300:
                self.panels.clear()
            self.panels[key] = gen_docs.panel(raw, scale=scale)
        return self.panels[key]

    def punch(self, rt: float) -> float:
        """A short scale bump right after the panel switches scenes, a softer one on every beat."""
        for pt in self.rec.pins:
            if 0 <= rt - pt < 0.3:
                return 1 + 0.06 * (1 - (rt - pt) / 0.3) ** 2
        if self.T >= self.drop:
            x = ((self.T - self.drop) % self.beat) / 0.2
            if x < 1:
                return 1 + 0.02 * (1 - x) ** 2
        return 1.0

    def camera(self, i: int, seg: dict, img: Image.Image, local: float, rt: float) -> Image.Image:
        """Crop of the screenshot: follows the cursor zoomed in (editor), slow push-in elsewhere."""
        w, h = img.size
        if seg.get("cursor"):
            pos = latest(self.rec.mouse, rt, seg["start"]) or (w / 2, h / 2)
            zoom = 1.0 if local < 0.35 or local > seg["dur"] - 1.0 else 1.7
            cam = self.cams.setdefault(i, [w / 2, h / 2, 1.0])
            k = 0.14  # per-frame smoothing: the camera lags the hand a little
            cam[0] += (pos[0] - cam[0]) * k
            cam[1] += (pos[1] - cam[1]) * k
            cam[2] += (zoom - cam[2]) * 0.09
            cx, cy, z = cam
        else:
            z = 1 + 0.06 * local / seg["dur"]
            cx, cy = w * 0.47, h * 0.42
        cw, ch = w / z, h / z
        x0 = min(max(cx - cw / 2, 0), w - cw)
        y0 = min(max(cy - ch / 2, 0), h - ch)
        return img.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch)))

    def cursor(self, img: Image.Image, seg: dict, rt: float) -> Image.Image:
        img = img.copy()
        d = ImageDraw.Draw(img)
        for ct, x, y in self.rec.clicks:
            p = (rt - ct) / 0.45
            if 0 <= p < 1:
                r = 8 + 34 * ease(p)
                d.ellipse((x - r, y - r, x + r, y + r), outline=ACCENT, width=max(1, round(5 * (1 - p))))
        pos = latest(self.rec.mouse, rt, seg["start"])
        if pos:
            x, y = pos
            d.polygon([(x + dx * 1.5, y + dy * 1.5) for dx, dy in mm.POINTER], fill=(255, 255, 255),
                      outline=(0, 0, 0), width=2)
        return img

    def dot(self, a: float) -> Image.Image:
        img = Image.new("RGBA", (14, 14))
        ImageDraw.Draw(img).ellipse((0, 0, 13, 13), fill=(255, 70, 70, round(255 * a)))
        return img

    def segment(self, i: int, seg: dict, local: float) -> Image.Image:
        rt = seg["start"] + local * seg["speed"]
        layer = Image.new("RGBA", (W, H))
        if seg["kind"] == "title":
            mark = self.wordmark
            e = ease(local / 0.7)
            put(layer, mark, ((W - mark.width) / 2, 120), e, 1.35 - 0.35 * e)
            sub = self.text(seg["sub"], self.f_sub, (214, 218, 224))
            es = ease((local - 0.25) / 0.5)
            put(layer, sub, ((W - sub.width) / 2, 330 + 30 * (1 - es)), es)
            panel = self.panel(rt, seg["start"], 8)
            if panel is not None:
                p = (local - 0.35) / 0.7
                bob = math.sin(local * 2.0) * 6
                put(layer, panel, ((W - panel.width) / 2, 410 + bob), clamp(p * 2), (0.6 + 0.4 * back(p)) * self.punch(rt))
            if seg.get("url"):
                url = self.text(seg["url"], self.f_small, ACCENT)
                put(layer, url, ((W - url.width) / 2, H - 80), ease((local - 0.7) / 0.5))
            return layer

        num = sum(s["kind"] != "title" for s in self.rec.segments[: i + 1])
        d = ImageDraw.Draw(layer)
        local -= 0.18  # captions wait until the previous segment has left
        bar = 64 * ease(local / 0.5)
        d.rounded_rectangle((96, 100, 96 + max(6, bar), 106), radius=3, fill=ACCENT)
        tag = self.text(f"{num:02d} / {self.n_ui:02d}", self.f_num, ACCENT)
        put(layer, tag, (96 + 84 - 20 * (1 - ease(local / 0.5)), 89), ease(local / 0.4))
        e1, e2 = ease((local - 0.05) / 0.5), ease((local - 0.15) / 0.5)
        put(layer, self.text(seg["title"], self.f_h1, (246, 247, 249)), (96 - 70 * (1 - e1), 120), e1)
        put(layer, self.text(seg["sub"], self.f_sub, (172, 178, 188)), (98 - 70 * (1 - e2), 204), e2)
        local += 0.18

        size = UI_SIZE if seg["kind"] == "ui" else PHONE_SIZE
        x = 96 if seg["kind"] == "ui" else 520
        png = latest(self.rec.shots, rt, seg["start"])
        if png is not None:
            img = self.shot(png)
            if seg.get("cursor"):
                img = self.cursor(img, seg, rt)
            card, sh = self.card(self.camera(i, seg, img, local, rt), size)
            ec = ease((local - 0.1) / 0.6)
            y = TOP + 90 * (1 - ec)
            put(layer, sh, (x - 80, y - 80), ec, 0.94 + 0.06 * ec)
            put(layer, card, (x, y), ec, 0.94 + 0.06 * ec)
        right = x + size[0]
        panel = self.panel(rt, seg["start"], 7)
        if panel is not None:
            p = (local - 0.25) / 0.7
            px = right + (W - 96 - right - panel.width) / 2 if seg["kind"] == "ui" else right + 140
            py = TOP + (UI_SIZE[1] - panel.height) / 2 + math.sin(local * 2.0 + i) * 7
            put(layer, panel, (px, py), clamp(p * 2), (0.6 + 0.4 * back(p)) * self.punch(rt))
            el = ease((local - 0.6) / 0.4)
            ly = py + panel.height + 28
            pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(local * 6))
            put(layer, self.dot(pulse), (px, ly + 6), el)
            put(layer, self.text("LIVE ON THE PANEL", self.f_small, (172, 178, 188)), (px + 22 + 20 * (1 - el), ly), el)
        return layer

    def frame(self, i: int, bg: Image.Image) -> Image.Image:
        T = self.T = i / FPS
        ox = 240 + math.sin(T * 0.35) * 220
        oy = 160 + math.cos(T * 0.27) * 140
        out = bg.crop((round(ox), round(oy), round(ox) + W, round(oy) + H)).convert("RGBA")
        segs = self.rec.segments
        for k, seg in enumerate(segs):
            local = T - seg["at"]
            if not 0 <= local < seg["dur"]:
                continue
            layer = self.segment(k, seg, local)
            p_out = (seg["dur"] - local) / TRANS
            if p_out < 1 and k < len(segs) - 1:  # slides out to the left while the next one comes in
                e = ease((p_out - 0.55) / 0.45)  # gone within 0.2 s, before the new captions arrive
                shifted = Image.new("RGBA", (W, H))
                put(shifted, layer, (-220 * (1 - e), 0), e)
                layer = shifted
            out.alpha_composite(layer)
        d = ImageDraw.Draw(out)
        d.rectangle((0, H - 4, round(W * T / self.total), H), fill=ACCENT)  # progress
        return out.convert("RGB")

    def render(self, music: Path | None, drop: float, volume: float = 0) -> None:
        cmd = [shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
        if music:
            start = drop - self.drop
            if start < 0:
                raise SystemExit(f"--drop must be at least {self.drop:.2f} s: the intro plays before it")
            fade = f"volume={volume}dB,afade=t=in:d=0.4,afade=t=out:st={self.total - 2:.3f}:d=2"
            cmd += ["-ss", f"{start:.3f}", "-i", str(music), "-map", "0:v", "-map", "1:a", "-af", fade,
                    "-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(OUT)]
        OUT.parent.mkdir(exist_ok=True)
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        bg = background()
        n = int(self.total * FPS)
        for i in range(n):
            ff.stdin.write(self.frame(i, bg).tobytes())
            if i % (FPS * 5) == 0:
                print(f"  {i}/{n} frames")
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg failed")
        print("wrote", OUT.relative_to(mm.ROOT), f"{OUT.stat().st_size // 1024} KB, {n / FPS:.1f} s")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--music", type=Path, help="audio track under the video")
    ap.add_argument("--bpm", type=float, default=90, help="tempo of the track: cuts snap to its beat")
    ap.add_argument("--drop", type=float, default=0, help="second in the track where the first chapter starts")
    ap.add_argument("--volume", type=float, default=0, help="music gain in dB, e.g. -6 for quieter")
    args = ap.parse_args()
    if args.music and not args.music.is_file():
        raise SystemExit(f"no such file: {args.music}")
    assert latest([(1, "a"), (2, "b")], 1.5, 0) == "a" and latest([(1, "a"), (2, "b")], 0.5, 1.5) == "b"
    assert abs(back(1) - 1) < 1e-9 and back(0.7) > 1  # the pop overshoots, then settles
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        port = mm.free_port()
        mm.seed(data, port)
        templates = App(Path(tempfile.mkdtemp()), backend="preview").templates_for(mm.SIZE, "en")
        for sid, name in EXTRA.items():
            (data / "scenes" / f"{sid}.json").write_text(json.dumps(localize_template(templates[name], "en")))
        app = mm.start(data, port)
        rec = record(f"http://127.0.0.1:{port}", app)
        print(f"recorded {len(rec.shots)} UI shots, {len(rec.panel)} panel frames, {rec.segments[-1]['end']:.1f} s")
        mark = Image.open(mm.ROOT / "docs" / "brand" / "dotstage-wordmark.png").convert("RGBA")
        mark.thumbnail((820, 190))
        Composer(rec, mark, args.bpm).render(args.music, args.drop, args.volume)


if __name__ == "__main__":
    main()
