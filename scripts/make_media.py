"""Regenerate every README/docs image from the running software, so they can't drift from the UI.

    python scripts/make_media.py

Writes:
  docs/reference/elements-and-services.md, docs/img/scenes/*.png   (via gen_docs.py)
  docs/img/ui/*.png          web UI screenshots (1440x900, phone 390x844)
  docs/img/hero.gif          editor + panel, the core loop
  docs/img/social-preview.png  1280x640 for the GitHub repository settings

Needs the built web UI (cd web && npm ci && npm run build), `pip install -e .[docs]` and a browser
for Playwright: `playwright install chromium`, or Microsoft Edge, which is used when Chromium is missing.
Starts Dotstage in-process with the preview backend on a temporary data folder: services never
fetch, their values come from the same sample data as the scene previews.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import gen_docs

from dotstage import config
from dotstage.app import App
from dotstage.i18n import localize_template

IMG = ROOT / "docs" / "img"
UI = IMG / "ui"
PASSWORD = "dotstage-docs"
SIZE = (64, 64)  # the panel the project is tested on
VIEW = {"width": 1440, "height": 900}

# scene id -> template; the order is the playlist order
SCENES = {
    "clock": "dotstage/clock-date", "weather": "dotstage/weather", "forecast": "dotstage/forecast",
    "dashboard": "dotstage/dashboard", "calendar": "google_calendar/agenda", "music": "spotify/now-playing",
    "word-clock": "clocks/word-clock", "departures": "transit/departures", "plasma-clock": "effects/plasma-clock",
    "system": "dotstage/system", "sun-moon": "dotstage/sun-moon", "air": "air/air",
}
SERVICES = [
    {"type": "weather", "id": "weather", "interval": 900},
    {"type": "system", "id": "system", "interval": 10},
    {"type": "google_calendar", "id": "calendar", "interval": 300},
    {"type": "spotify", "id": "spotify", "interval": 5},
    {"type": "transit", "id": "transit", "interval": 120, "station": "de-DELFI_de:11000:900100003"},
    {"type": "air", "id": "air", "interval": 1800},
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def seed(data: Path, port: int) -> None:
    """A lived-in install: scenes from templates, a playlist with rules, services, an image."""
    settings = config.load(data)
    settings.web_host, settings.web_port = "127.0.0.1", port
    settings.matrix.rows, settings.matrix.cols = SIZE[1], SIZE[0]
    settings.latitude, settings.longitude = 52.52, 13.41
    settings.boot_animation = ""
    config.save(data, settings)
    probe = App(Path(tempfile.mkdtemp()), backend="preview")  # only to read the templates
    templates = probe.templates_for(SIZE, "en")
    (data / "scenes").mkdir(exist_ok=True)
    for sid, name in SCENES.items():
        (data / "scenes" / f"{sid}.json").write_text(json.dumps(localize_template(templates[name], "en")))
    desk = localize_template(templates["dotstage/clock-date"], "en")  # the hero's scene: room at the bottom
    desk["name"] = "Desk"
    desk["children"] = [c for c in desk["children"] if c.get("format") not in ("%B %d", "%Y")]
    (data / "scenes" / "desk.json").write_text(json.dumps(desk))
    items = [{"scene": sid, "duration": 10} for sid in SCENES]
    items[3]["window"] = {"start": "06:00", "end": "09:00", "days": [0, 1, 2, 3, 4]}
    items[5]["when"] = {"key": "spotify.is_playing", "op": "set"}
    items[7]["window"] = {"start": "07:00", "end": "08:30", "days": [0, 1, 2, 3, 4]}
    (data / "playlists").mkdir(exist_ok=True)
    (data / "playlists" / "default.json").write_text(json.dumps({"name": "Living room", "items": items}))
    (data / "playlists" / "active").write_text("default")
    (data / "services.json").write_text(json.dumps(SERVICES))
    (data / "assets" / "images").mkdir(parents=True, exist_ok=True)
    gen_docs_demo_image().save(data / "assets" / "images" / "sunset.png")


def gen_docs_demo_image() -> Image.Image:
    app = App(Path(tempfile.mkdtemp()), backend="preview")
    gen_docs.demo_data(app)
    return app.assets.image("demo")


def start(data: Path, port: int) -> App:
    app = App(data, backend="preview")
    app.services._start = lambda svc: None  # no network: values come from the sample data
    gen_docs.demo_data(app)
    app.ctx.data["spotify.is_playing"] = True
    for svc in app.services.services.values():  # looks like a running install: fetched, signed in
        app.ctx.data[f"{svc.id}._updated"] = time.time() - 40
        if svc.oauth:
            app.secrets.set(f"oauth:{svc.id}", {"access_token": "demo", "expires_at": time.time() + 3600})
    app.frame = None
    app.display.show = lambda frame: setattr(app, "frame", frame.copy())  # what the panel would show
    threading.Thread(target=lambda: asyncio.run(app.run()), daemon=True).start()
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=1)
            return app
        except OSError:
            time.sleep(0.2)
    raise SystemExit("Dotstage did not start")


def browser(p):
    from playwright.sync_api import Error

    try:
        return p.chromium.launch()
    except Error:  # no bundled Chromium: use the installed Edge
        return p.chromium.launch(channel="msedge")


def palette_png(img: Image.Image, path: Path) -> None:
    img.convert("RGB").quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, optimize=True)
    print("wrote", path.relative_to(ROOT), f"{path.stat().st_size // 1024} KB")


def shoot(page, path: Path) -> None:
    page.wait_for_timeout(1500)  # thumbnails and the live preview arrive over the network
    palette_png(Image.open(io.BytesIO(page.screenshot())), path)


def label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int = 15) -> None:
    draw.text(xy, text, fill=(150, 156, 166), font=ImageFont.load_default(size))


POINTER = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]  # mouse arrow, tip at 0,0


def field(page, name: str):
    """The input of the inspector field labelled exactly `name`."""
    return page.locator(".field").filter(has=page.locator(".flabel", has_text=re.compile(rf"^\s*{name}\s*$"))).locator("input").first


def hero(page, app: App) -> None:
    """The core loop: add an element, size it, drag it into place; the panel follows (Live edit).
    Headless screenshots have no mouse pointer, so one is drawn where the mouse really is."""
    page.set_viewport_size({"width": 1280, "height": 720})
    page.goto("/#/scenes/desk")
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="Live edit").click()
    page.wait_for_timeout(600)
    a, b = page.locator(".layers").bounding_box(), page.locator(".inspector").bounding_box()
    top = page.locator("input.title").bounding_box()["y"] - 12  # from the title row: "Data from" appears later
    clip = {"x": a["x"] - 8, "y": top, "width": b["x"] + b["width"] - a["x"] + 16, "height": 720 - top}
    frames: list[Image.Image] = []
    mouse = [clip["x"] + clip["width"] / 2, clip["y"] + clip["height"] - 40]

    def snap(n: int = 1, wait: int = 110) -> None:
        for _ in range(n):
            page.wait_for_timeout(wait)
            ui = Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("RGB")
            x, y = mouse[0] - clip["x"], mouse[1] - clip["y"]
            ImageDraw.Draw(ui).polygon([(x + dx * 1.3, y + dy * 1.3) for dx, dy in POINTER],
                                       fill=(255, 255, 255), outline=(0, 0, 0), width=2)
            panel = gen_docs.panel(app.frame, scale=4)
            k = 0.7  # the editor smaller, so the panel can be large
            ui = ui.resize((round(ui.width * k), round(ui.height * k)), Image.LANCZOS)
            out = Image.new("RGB", (ui.width + panel.width + 72, max(ui.height, panel.height) + 64), (10, 11, 13))
            out.paste(ui, (24, 44))
            out.paste(panel, (ui.width + 48, 44 + (ui.height - panel.height) // 2), panel)
            d = ImageDraw.Draw(out)
            label(d, (24, 16), "Scene editor in the browser")
            label(d, (ui.width + 48, 16), "Panel (rendered preview)")
            frames.append(out)

    def glide(x: float, y: float, steps: int = 6, down: bool = False) -> None:
        x0, y0 = mouse
        for i in range(1, steps + 1):
            mouse[:] = [x0 + (x - x0) * i / steps, y0 + (y - y0) * i / steps]
            page.mouse.move(*mouse)
            snap(1, 60 if down else 30)

    def center(locator) -> tuple[float, float]:
        locator.scroll_into_view_if_needed()  # the element palette is longer than the window
        page.wait_for_timeout(250)
        box = locator.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    snap(5)
    glide(*center(page.get_by_role("button", name="Element")), steps=5)  # + Element
    page.mouse.click(*mouse)
    snap(3)
    glide(*center(page.locator(".ptile", has_text="Weather icon")), steps=5)
    page.mouse.click(*mouse)
    snap(4)  # added at the top left, as large as the scene
    glide(*center(field(page, "Size")), steps=5)
    page.mouse.click(*mouse)
    page.keyboard.press("Control+A")
    for ch in "20":
        page.keyboard.type(ch)
        snap(1, 60)
    page.keyboard.press("Enter")
    snap(4)
    canvas = page.locator(".stagewrap canvas").first.bounding_box()
    px = canvas["width"] / 64  # screen pixels per LED
    glide(canvas["x"] + 10 * px, canvas["y"] + 10 * px, steps=5)  # middle of the 20x20 icon at 0,0
    page.mouse.down()
    glide(canvas["x"] + 32 * px, canvas["y"] + 52 * px, steps=10, down=True)  # to x 22, y 42
    page.mouse.up()
    snap(8)
    page.get_by_role("button", name="Live edit").click()  # back to the playlist

    # one palette for all frames, from frames spread over the animation, so every color that appears is in it
    sample = frames[:: max(1, len(frames) // 6)] + frames[-1:]
    pal = Image.new("RGB", (frames[0].width, frames[0].height * len(sample)))
    for i, f in enumerate(sample):
        pal.paste(f, (0, i * f.height))
    pal = pal.quantize(256, method=Image.Quantize.FASTOCTREE)
    gif = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    path = IMG / "hero.gif"
    gif[0].save(path, save_all=True, append_images=gif[1:], duration=[110] * (len(gif) - 1) + [2500], loop=0, optimize=True)
    print("wrote", path.relative_to(ROOT), f"{len(gif)} frames, {path.stat().st_size // 1024} KB")


def social(app: App) -> None:
    """1280x640 repository preview: wordmark, three panels, one line."""
    out = Image.new("RGB", (1280, 640), (24, 26, 31))  # lighter than the panel frames
    mark = Image.open(ROOT / "docs" / "brand" / "dotstage-wordmark.png").convert("RGBA")
    mark.thumbnail((620, 140))
    out.paste(mark, ((1280 - mark.width) // 2, 36), mark)
    ctx = gen_docs.demo_data(app)
    x = 64
    for name in ("dotstage/weather@64x64", "clocks/word-clock@64x64", "spotify/now-playing"):
        img = gen_docs.panel(gen_docs.render_template(app.templates[name], ctx, (64, 64)), scale=5)
        out.paste(img, (x, 252), img)
        x += img.width + 48
    d = ImageDraw.Draw(out)
    text = "Raspberry Pi + HUB75 LED panel, designed in your browser"
    font = ImageFont.load_default(30)
    d.text(((1280 - d.textlength(text, font=font)) / 2, 182), text, fill=(200, 204, 210), font=font)
    palette_png(out, IMG / "social-preview.png")


def capture(base: str, app: App) -> None:
    from playwright.sync_api import sync_playwright

    UI.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = browser(p)
        ctx = b.new_context(viewport=VIEW, base_url=base, locale="en-US")
        ctx.add_init_script("localStorage.setItem('pyxel.lang', 'en')")
        page = ctx.new_page()
        page.request.post("/api/setup", data={"password": PASSWORD})
        # Assets is left out: its storage bar would show this computer's disk, not an SD card
        for route, name, top in (("/", "overview", None), ("/scenes", "scenes", None), ("/scenes/weather", "editor", None),
                                 ("/playlist", "playlist", None), ("/services", "services", None),
                                 ("/mods", "mods", "input.search, input[placeholder^='Search']"),
                                 ("/settings", "system", None)):
            page.goto(f"/#{route}")
            if top:  # skip panels that only have content on a Pi (RAM)
                page.wait_for_timeout(800)
                page.locator(top).first.evaluate("e => { e.scrollIntoView({block: 'start'}); scrollBy(0, -90) }")
            shoot(page, UI / f"{name}.png")
        hero(page, app)
        phone = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                              has_touch=True, base_url=base, locale="en-US", storage_state=ctx.storage_state())
        phone.add_init_script("localStorage.setItem('pyxel.lang', 'en')")
        page = phone.new_page()
        page.goto("/#/")
        shoot(page, UI / "phone.png")
        b.close()


def main() -> None:
    gen_docs.main()
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        port = free_port()
        seed(data, port)
        app = start(data, port)
        capture(f"http://127.0.0.1:{port}", app)
        social(app)


if __name__ == "__main__":
    main()
