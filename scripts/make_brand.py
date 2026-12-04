"""Generate the Pyxel logos from the same dot patterns and timing as the web UI.

    python scripts/make_brand.py

docs/brand/:
  pyxel-wordmark.svg / .png / -dark.png    "PYXEL" in glowing dots (login page logo)
  pyxel-icon.svg / .png / -dark.png        3x3 dot grid (sidebar logo)
  pyxel-wordmark.gif                       the login animation (dots light up, hold, fade out)
src/pyxel/assets_builtin/images/pyxel-boot.gif
  boot animation in LED resolution (64x32): one LED per logo dot, the 3x3 grid blinks below
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "brand"
BOOT = ROOT / "src" / "pyxel" / "assets_builtin" / "images" / "pyxel-boot.gif"

AMBER = (255, 178, 36)
UNLIT = (28, 31, 36)
BG = (10, 11, 13)

# 5x5 dot font of the login page (web/src/pages/Login.svelte)
LETTERS = {
    "P": ["11110", "10001", "11110", "10000", "10000"],
    "Y": ["10001", "01010", "00100", "00100", "00100"],
    "X": ["10001", "01010", "00100", "01010", "10001"],
    "E": ["11111", "10000", "11110", "10000", "11111"],
    "L": ["10000", "10000", "10000", "10000", "11111"],
}
COLS, ROWS = 29, 5
WORD = [(li * 6 + x, y, row[x] == "1") for li, ch in enumerate("PYXEL")
        for y, row in enumerate(LETTERS[ch]) for x in range(5)]
ICON = [(i % 3, i // 3) for i in range(9)]


# ---- timing (same as the CSS animations) ------------------------------------------------------
def smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def light_up(x: int, y: int, t: float) -> float:
    """Login: each dot fades in over 0.6 s after a delay of x*40 + y*25 ms."""
    return smooth((t - (x * 0.040 + y * 0.025)) / 0.6)


SWEEP = 28 * 0.040 + 4 * 0.025 + 0.6  # last dot fully lit


def blink(i: int, t: float) -> float:
    """Sidebar: opacity 1 -> 0.25 -> 1 every 2.6 s, delay (i*137) % 900 ms."""
    phase = ((t - (i * 137 % 900) / 1000) % 2.6) / 2.6
    return 1 - 0.75 * (0.5 - 0.5 * math.cos(phase * 2 * math.pi))


def mix(a, b, f: float) -> tuple[int, ...]:
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b, strict=True))


# ---- smooth large renders (4x supersampled) -----------------------------------------------------
def render(dots: list[tuple[int, int, float, bool]], cols: int, rows: int, pitch: int, size: float,
           glow: float, bg: tuple | None) -> Image.Image:
    """dots: (x, y, brightness 0..1, part of the logo). Unlit dots stay dark grey."""
    ss = 4
    pad = int(pitch * 1.2)
    w, h = (cols - 1) * pitch + 2 * pad, (rows - 1) * pitch + 2 * pad
    big = (w * ss, h * ss)
    r = size * ss / 2
    centers = [((pad + x * pitch) * ss, (pad + y * pitch) * ss, b, on) for x, y, b, on in dots]
    halo = Image.new("RGBA", big, (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for cx, cy, b, on in centers:
        if on and b > 0:
            g = r * 1.9
            hd.ellipse((cx - g, cy - g, cx + g, cy + g), fill=(*AMBER, round(glow * 255 * b)))
    # background, then the blurred glow, then the dots on top
    out = Image.alpha_composite(Image.new("RGBA", big, (*bg, 255) if bg else (0, 0, 0, 0)),
                                halo.filter(ImageFilter.GaussianBlur(r * 1.1)))
    dd = ImageDraw.Draw(out)
    for cx, cy, b, on in centers:
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*(mix(UNLIT, AMBER, b) if on else UNLIT), 255))
    return out.resize((w, h), Image.Resampling.LANCZOS)


def svg(dots: list[tuple[int, int, bool]], cols: int, rows: int, pitch: int, size: float) -> str:
    pad = pitch * 1.2
    w, h = (cols - 1) * pitch + 2 * pad, (rows - 1) * pitch + 2 * pad
    hexa = "#{:02x}{:02x}{:02x}"
    lit = "".join(f'<circle cx="{pad + x * pitch:g}" cy="{pad + y * pitch:g}" r="{size / 2:g}"/>'
                  for x, y, on in dots if on)
    unlit = "".join(f'<circle cx="{pad + x * pitch:g}" cy="{pad + y * pitch:g}" r="{size / 2:g}"/>'
                    for x, y, on in dots if not on)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" width="{w:g}" height="{h:g}">'
            f'<title>Pyxel</title><defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%">'
            f'<feGaussianBlur stdDeviation="{size * 0.45:g}" result="b"/>'
            f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
            f'<g fill="{hexa.format(*UNLIT)}">{unlit}</g>'
            f'<g fill="{hexa.format(*AMBER)}" filter="url(#glow)">{lit}</g></svg>\n')


def save_gif(frames: list[Image.Image], path: Path, ms: int) -> None:
    pal = [f.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=ms, loop=0, optimize=True, disposal=1)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    # static logos
    word = [(x, y, 1.0, on) for x, y, on in WORD]
    icon = [(x, y, 1.0, True) for x, y in ICON]
    render(word, COLS, ROWS, 40, 29, 0.55, None).save(OUT / "pyxel-wordmark.png")
    render(word, COLS, ROWS, 40, 29, 0.55, BG).save(OUT / "pyxel-wordmark-dark.png")
    render(icon, 3, 3, 150, 105, 0.55, None).save(OUT / "pyxel-icon.png")
    render(icon, 3, 3, 150, 105, 0.55, BG).save(OUT / "pyxel-icon-dark.png")
    (OUT / "pyxel-wordmark.svg").write_text(svg(WORD, COLS, ROWS, 15, 11), encoding="utf-8")
    (OUT / "pyxel-icon.svg").write_text(svg([(x, y, True) for x, y in ICON], 3, 3, 10, 7), encoding="utf-8")

    # login animation: sweep in, hold, sweep out (reverse order), short dark pause
    fps, hold, pause = 20, 1.6, 0.4
    total = SWEEP + hold + SWEEP + pause
    frames = []
    for i in range(round(total * fps)):
        t = i / fps
        if t < SWEEP + hold:
            dots = [(x, y, light_up(x, y, t), on) for x, y, on in WORD]
        else:
            back = t - SWEEP - hold
            dots = [(x, y, 1 - light_up(x, y, back), on) for x, y, on in WORD]
        frames.append(render(dots, COLS, ROWS, 24, 17.6, 0.55, BG))
    save_gif(frames, OUT / "pyxel-wordmark.gif", 1000 // fps)

    # LED boot animation, 64x32: logo dots at pitch 2 (one LED each), 3x3 grid blinking below
    fps, loop = 25, SWEEP + 2.6
    led = []
    for i in range(round(loop * fps)):
        t = i / fps
        img = Image.new("RGB", (64, 32))
        px = img.load()
        for x, y, on in WORD:
            dim = (22, 16, 6)  # unlit dots: barely visible warm grid
            px[3 + x * 2, 9 + y * 2] = mix(dim, AMBER, light_up(x, y, t)) if on else dim
        for n, (x, y) in enumerate(ICON):
            px[30 + x * 2, 23 + y * 2] = mix((0, 0, 0), AMBER, blink(n, t) * smooth(t / 0.6))
        led.append(img)
    BOOT.parent.mkdir(parents=True, exist_ok=True)
    led[0].save(BOOT, save_all=True, append_images=led[1:], duration=1000 // fps, loop=0)
    print("wrote", ", ".join(p.name for p in sorted(OUT.iterdir())), "and", BOOT.name)


if __name__ == "__main__":
    main()
