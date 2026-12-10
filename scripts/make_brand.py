"""Render the brand assets from the hand-written SVG sources in docs/brand/.

    python scripts/make_brand.py

Edit the SVGs, then run this. Sources:
  docs/brand/dotstage-wordmark.svg   DOTSTAGE in glowing dots (README header, login page logo)
  docs/brand/dotstage-icon.svg       3x3 dot grid (sidebar logo, app icons)
  docs/brand/dotstage-favicon.svg    the grid for 16-32 px: no glow, dot edges on whole pixels
  docs/brand/dotstage-boot.svg       64x32 LED map of the boot animation: DOT over STAGE, the grid below
Writes:
  docs/brand/dotstage-wordmark.png / -dark.png    1216x256, transparent / dark background
  docs/brand/dotstage-wordmark.gif                728x152, the login animation (light up, hold, fade out)
  docs/brand/dotstage-icon.png / -dark.png        660x660
  web/public/favicon.svg (copy of the favicon), icon-512.png, icon-192.png, apple-touch-icon.png (180)
  src/dotstage/assets_builtin/images/dotstage-boot.gif  64x32 for the matrix: letters light up, grid blinks
  src/dotstage/assets_builtin/images/dotstage-logo.png  14x14 grid for the matrix (the bouncing logo)
A real browser renders the SVGs, so the PNGs look exactly like them. Needs Playwright with Edge or
Chromium (only on the dev machine), like scripts/build_icons.py.
"""

from __future__ import annotations

import io
import math
import re
import shutil
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "docs" / "brand"
PUBLIC = ROOT / "web" / "public"
BOOT = ROOT / "src" / "dotstage" / "assets_builtin" / "images" / "dotstage-boot.gif"
LOGO = BOOT.with_name("dotstage-logo.png")
BG = (10, 11, 13)  # web UI background
FADE = 0.6  # seconds one dot takes to light up (same as the login page CSS)

# center of every element matching a selector, in screen pixels
POS_JS = """(sel) => [...document.querySelectorAll(sel)].map((e) => {
  const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2] })"""
# set each element's fill between the fill of `from` (level 0) and its own SVG fill (level 1)
ANIM_JS = """([sel, from, levels]) => {
  const rgb = (s) => s.match(/\\d+/g).slice(0, 3).map(Number)
  const a = rgb(getComputedStyle(document.querySelector(from)).fill)
  document.querySelectorAll(sel).forEach((e, i) => {
    e._to ??= rgb(getComputedStyle(e).fill)
    e.style.fill = `rgb(${a.map((v, k) => Math.round(v + (e._to[k] - v) * levels[i]))})`
  })
}"""


# ---- timing (same as the CSS animations) ------------------------------------------------------
def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def light_up(delay: float, t: float) -> float:
    return smooth((t - delay) / FADE)


def blink(i: int, t: float) -> float:
    """Sidebar: opacity 1 -> 0.25 -> 1 every 2.6 s, delay (i*137) % 900 ms."""
    phase = ((t - (i * 137 % 900) / 1000) % 2.6) / 2.6
    return 1 - 0.75 * (0.5 - 0.5 * math.cos(phase * 2 * math.pi))


# ---- rendering ----------------------------------------------------------------------------------
def show(page: Page, svg: str, w: int, h: int, bg: tuple | None) -> float:
    """Put the SVG centered on a w x h page, scaled to fit. Returns the scale."""
    vw, vh = (float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
    s = min(w / vw, h / vh)
    back = "transparent" if bg is None else "#{:02x}{:02x}{:02x}".format(*bg)
    page.set_viewport_size({"width": w, "height": h})
    page.set_content(f'<body style="margin:0;height:{h}px;overflow:hidden;display:grid;place-items:center;'
                     f'background:{back}"><style>svg{{width:{vw * s}px;height:{vh * s}px;overflow:visible}}</style>{svg}</body>')
    return s


def shot(page: Page, transparent: bool) -> Image.Image:
    return Image.open(io.BytesIO(page.screenshot(omit_background=transparent))).convert("RGBA")


def delays(page: Page, sel: str, pitch: float, col_ms: int, row_ms: int) -> list[float]:
    """Sweep from the top left: each dot starts col*col_ms + row*row_ms after the first."""
    pts = page.evaluate(POS_JS, sel)
    x0, y0 = min(x for x, _ in pts), min(y for _, y in pts)
    return [(round((x - x0) / pitch) * col_ms + round((y - y0) / pitch) * row_ms) / 1000 for x, y in pts]


def save_gif(frames: list[Image.Image], path: Path, ms: int) -> None:
    pal = [f.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=ms, loop=0, optimize=True, disposal=1)


def main() -> None:
    word, icon, boot = ((BRAND / f"dotstage-{n}.svg").read_text("utf-8") for n in ("wordmark", "icon", "boot"))
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:  # noqa: BLE001 - no Edge: Playwright's own Chromium
            browser = p.chromium.launch()
        page = browser.new_page(device_scale_factor=1)

        def still(svg: str, w: int, h: int, bg: tuple | None, path: Path, mode: str = "RGBA") -> None:
            show(page, svg, w, h, bg)
            shot(page, bg is None).convert(mode).save(path, optimize=True)

        # static logos, same sizes as before so nothing that shows them shifts
        still(word, 1216, 256, None, BRAND / "dotstage-wordmark.png")
        still(word, 1216, 256, BG, BRAND / "dotstage-wordmark-dark.png")
        still(icon, 660, 660, None, BRAND / "dotstage-icon.png")
        still(icon, 660, 660, BG, BRAND / "dotstage-icon-dark.png")
        for name, size in (("icon-512.png", 512), ("icon-192.png", 192), ("apple-touch-icon.png", 180)):
            still(icon, size, size, BG, PUBLIC / name, "RGB")
        shutil.copyfile(BRAND / "dotstage-favicon.svg", PUBLIC / "favicon.svg")

        # login animation: sweep in, hold, sweep out, short dark pause. 25 ms per column keeps the
        # sweep as long as the old 5-letter one (40 ms per column)
        s = show(page, word, 728, 152, BG)
        delay = delays(page, ".on use", 10 * s, 25, 25)
        sweep, fps, hold, pause = max(delay) + FADE, 20, 1.6, 0.4
        frames = []
        for i in range(round((2 * sweep + hold + pause) * fps)):
            t = i / fps
            back = t - sweep - hold
            levels = [light_up(d, t) if back < 0 else 1 - light_up(d, back) for d in delay]
            page.evaluate(ANIM_JS, [".on use", ".off", levels])
            frames.append(shot(page, False))
        save_gif(frames, BRAND / "dotstage-wordmark.gif", 1000 // fps)

        # LED boot animation, 64x32 (one SVG unit = one LED): letters light up, the grid blinks
        show(page, boot, 64, 32, None)
        delay = delays(page, ".on use", 2, 40, 25)
        fps, loop = 25, max(delay) + FADE + 2.6
        led = []
        for i in range(round(loop * fps)):
            t = i / fps
            page.evaluate(ANIM_JS, [".on use", ".off", [light_up(d, t) for d in delay]])
            page.evaluate(ANIM_JS, [".grid use", ".bg", [blink(n, t) * smooth(t / FADE) for n in range(9)]])
            led.append(shot(page, False).convert("RGB"))
        assert led[0].size == (64, 32), led[0].size  # one SVG unit must stay one LED
        led[0].save(BOOT, save_all=True, append_images=led[1:], duration=1000 // fps, loop=0)
        browser.close()
    led_logo()
    print("wrote", ", ".join(p.name for p in sorted(BRAND.glob("dotstage-*"))), "web/public icons,", BOOT.name,
          "and", LOGO.name)


def led_logo() -> None:
    """The icon's 3x3 grid for the matrix (the bouncing logo of the effects mod), 14x14: round dots of
    4x4 LEDs with 1 LED gaps, as in dotstage-favicon.svg (dot 4 : gap 1), amber on transparent."""
    logo = Image.new("RGBA", (14, 14))
    for col in range(3):
        for row in range(3):
            for x in range(4):
                for y in range(4):
                    if (x in (0, 3)) + (y in (0, 3)) < 2:  # no corners: round
                        logo.putpixel((5 * col + x, 5 * row + y), (255, 178, 36, 255))
    logo.save(LOGO, optimize=True)


if __name__ == "__main__":
    main()
