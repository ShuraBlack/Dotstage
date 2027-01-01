"""The promo spot: Dotstage in under a minute, drawn frame by frame as a 3D stage in the browser.

    python scripts/make_video.py                     -> out/dotstage-promo.mp4 (1920x1080, 60 fps, no audio)
    python scripts/make_video.py --music track.mp3 --bpm 150 --drop 64.02 --repeat 19.2 --volume -6.5
    python scripts/make_video.py --reuse --stills 3 12.5   -> only these seconds as PNG in out/promo/

Two steps. capture(): the panel pictures come from the real renderer (the templates with sample data), the
editor and the phone from the real web UI. render(): scripts/video/spot.html draws the picture for any time t,
so several browsers render parts of the spot at once and every run looks the same. The storyboard (texts,
scenes, length of each in beats) is at the top of spot.html; try changes there with --reuse, which skips
step one.

With --music, the intro sits on the build-up and the logo appears on the drop (seconds into the track); all
cuts are on the beat either way. --repeat makes a short track last: that many seconds after the drop it
plays from the drop again. The track is not in the repository: stock music licenses (e.g. Pixabay)
allow it in a video, not redistributing the file itself.

Same requirements as make_media.py (built web UI, `pip install -e .[docs]`, Chromium or Edge) plus ffmpeg.
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import http.server
import io
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import gen_docs
import make_media as mm  # sets up sys.path for gen_docs and dotstage
from PIL import Image

from dotstage.app import App
from dotstage.nodes import from_dict
from dotstage.notifications import Notification, overlay_template
from dotstage.playback import position

OUT = mm.ROOT / "out" / "dotstage-promo.mp4"
WORK = mm.ROOT / "out" / "promo"  # captured pictures, stills and the parts of the video
W, H, FPS = 1920, 1080, 60
CLIP_FPS, COLS = 30, 30  # panel clips; pictures per row in their sheets

# clip: (template, seconds, time of day on its clock)
CLIPS = {
    "clock": ("dotstage/clock-date", 6, "20:15"), "weather": ("dotstage/weather", 3, "20:30"),
    "departures": ("transit/departures", 5, "07:12"), "music": ("spotify/now-playing", 5, "18:30"),
    "calendar": ("google_calendar/agenda", 2, "14:25"), "flights": ("flights/plane", 2, "14:25"),
    "match": ("bundesliga/match", 2, "14:25"), "solar": ("solar/solar-now", 2, "14:25"),
    "fire": ("effects/fireplace", 3, "20:15"), "forecast": ("dotstage/forecast", 3, "12:40"),
    "night": ("dotstage/night-clock", 3, "23:04"), "plasma": ("effects/plasma-clock", 9, "20:15"),
}


# ---- step one: pictures ----------------------------------------------------------------------------

def at(clock: str) -> float:
    h, m = map(int, clock.split(":"))
    return dt.datetime(2026, 6, 13, h, m, tzinfo=dt.UTC).timestamp()


def play(template: dict, ctx, seconds: float, clock: str, fps: int = CLIP_FPS) -> list[Image.Image]:
    """A scene running for a while, after the second and a half that effects need to get going."""
    for c in template["children"]:
        if c.get("type") in ("image", "gif") and not c.get("asset"):
            c["asset"] = "demo"
        if c.get("type") == "slideshow":
            c["assets"] = ["demo"]
    random.seed(0)
    scene, frames, t0 = from_dict(template), [], at(clock)
    lead = round(1.5 * fps)
    for f in range(lead + round(seconds * fps)):
        gen_docs.CLOCK[0] = t0 + f / fps
        scene.tick(gen_docs.CLOCK[0], ctx, mm.SIZE)
        if f >= lead:
            frames.append(scene._layer.convert("RGB"))
    return frames


def sheet(frames: list[Image.Image], path: Path, cols: int = COLS) -> int:
    w, h = mm.SIZE
    out = Image.new("RGB", (w * cols, h * math.ceil(len(frames) / cols)))
    for i, f in enumerate(frames):
        out.paste(f, (i % cols * w, i // cols * h))
    out.save(path)
    return len(frames)


def capture_panel() -> dict:
    """Every clip, all templates for the wall, and the notification."""
    app = App(Path(tempfile.mkdtemp()), backend="preview")
    info: dict = {"clips": {}}
    with gen_docs.frozen_clock():
        ctx = gen_docs.demo_data(app)
        templates = app.templates_for(mm.SIZE, "en")
        for name, (template, seconds, clock) in CLIPS.items():
            if name == "music":  # a song that plays, unlike in the docs
                gen_docs.CLOCK[0] = at(clock)
                song = {"is_playing": True, "progress_ms": 60000, "duration_ms": 180000}
                ctx.data.update({f"spotify.{k}": v for k, v in (song | position(song)).items()})
            frames = play(templates[template], ctx, seconds, clock)
            info["clips"][name] = sheet(frames, WORK / f"{name}.png")
            if name == "clock":  # the spot starts inside this picture, on a single LED
                info["first"] = list(max((f.tobytes() for f in frames), key=sum))  # with the colon lit
        gen_docs.CLOCK[0] = at("18:30")
        app.notifications.push(Notification(title="Doorbell", text="Front door", color="#ffb224", duration=0))
        info["clips"]["notify"] = sheet(play(overlay_template(mm.SIZE), ctx, 5, "18:30"), WORK / "notify.png")
        wall = [n for n in sorted(templates) if not n.endswith("/video")]  # needs a real video file
        random.Random(7).shuffle(wall)  # else all effects sit next to each other
        frames = [f for n in wall for f in play(templates[n], ctx, 4, "14:25", fps=10)]
        sheet(frames, WORK / "wall.png", cols=40)
        info |= {"wall": len(wall), "templates": len(templates), "mods": len(app.mods.mods)}
    return info


class Recorder:
    """The editor at work: screenshots, mouse and panel on a clock of its own (the spot sets the pace)."""

    def __init__(self, page, app: App):
        self.page, self.app, self.t = page, app, 0.0
        self.mouse, self.shots, self.clicks, self.panel = [[0.0, 700.0, 800.0]], [], [], []

    def snap(self, seconds: float = 0, wait: int = 120) -> None:
        self.page.wait_for_timeout(wait)
        self.page.screenshot(path=WORK / f"ui{len(self.shots)}.png")
        self.shots.append(self.t)
        self.panel.append(self.app.frame)
        self.t += seconds

    def glide(self, x: float, y: float, seconds: float = 0.5) -> None:
        self.mouse.append([self.t, *self.mouse[-1][1:]])
        self.page.mouse.move(x, y, steps=5)
        self.t += seconds
        self.mouse.append([self.t, x, y])
        self.snap(0.12)

    def click(self) -> None:
        self.page.mouse.click(*self.mouse[-1][1:])
        self.clicks.append([self.t, *self.mouse[-1][1:]])

    def center(self, locator) -> tuple[float, float]:
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def editor(page, app: App) -> dict:
    """Add a weather icon, size it, drag it into place."""
    page.goto("/#/scenes/desk")
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="Live edit").click()  # the panel shows the scene being edited
    page.wait_for_timeout(800)
    rec = Recorder(page, app)
    rec.snap(0.3)
    rec.glide(*rec.center(page.get_by_role("button", name="Element")))
    rec.click()
    rec.snap(0.3, 300)
    rec.glide(*rec.center(page.locator(".ptile", has_text="Weather icon")))
    rec.click()
    rec.snap(0.4, 500)
    rec.glide(*rec.center(mm.field(page, "Size")))
    rec.click()
    page.keyboard.press("Control+A")
    for ch in "20":
        page.keyboard.type(ch)
        rec.snap(0.15)
    page.keyboard.press("Enter")
    rec.snap(0.3, 400)
    canvas = page.locator(".stagewrap canvas").first.bounding_box()
    px = canvas["width"] / mm.SIZE[0]
    x0, y0, x1, y1 = (canvas[k] + n * px for k, n in (("x", 10), ("y", 10), ("x", 32), ("y", 52)))
    rec.glide(x0, y0)
    page.mouse.down()
    rec.clicks.append([rec.t, x0, y0])
    for i in range(1, 25):
        e = 0.5 - math.cos(math.pi * i / 24) / 2
        x, y = x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
        page.mouse.move(x, y)
        rec.t += 0.045
        rec.mouse.append([rec.t, x, y])
        rec.snap(0, 70)
    page.mouse.up()
    rec.snap(0, 400)
    page.get_by_role("button", name="Live edit").click()
    sheet(rec.panel, WORK / "edit.png")
    return {"shots": rec.shots, "mouse": rec.mouse, "clicks": rec.clicks, "length": rec.t}


def capture_ui() -> dict:
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, sync_playwright() as p:
        port = mm.free_port()
        mm.seed(Path(tmp), port)
        app = mm.start(Path(tmp), port)
        b = mm.browser(p)
        common = {"base_url": f"http://127.0.0.1:{port}", "locale": "en-US", "device_scale_factor": 2}
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, **common)
        ctx.add_init_script("localStorage.setItem('dotstage.lang', 'en')")
        page = ctx.new_page()
        page.request.post("/api/setup", data={"password": mm.PASSWORD})
        info = editor(page, app)
        page.request.delete("/api/notifications")
        page.request.post("/api/scenes/music/pin")
        phone = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                              storage_state=ctx.storage_state(), **common)
        phone.add_init_script("localStorage.setItem('dotstage.lang', 'en')")
        page = phone.new_page()
        page.goto("/#/")
        page.wait_for_timeout(1500)
        page.screenshot(path=WORK / "phone0.png")
        page.request.post("/api/notify", data={"title": "Doorbell", "text": "Front door",
                                               "color": "#ffb224", "duration": 8})
        page.wait_for_timeout(1500)
        page.screenshot(path=WORK / "phone1.png")
        b.close()
    return info


def capture() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    info = capture_panel()
    print(f"panel: {len(info['clips'])} clips, {info['wall']} templates")
    info["ui"] = capture_ui()
    print(f"web UI: {len(info['ui']['shots'])} pictures")
    info["wordmark"] = (mm.ROOT / "docs" / "brand" / "dotstage-wordmark.svg").read_text(encoding="utf-8")
    (WORK / "data.json").write_text(json.dumps(info), encoding="utf-8")


# ---- step two: the spot ----------------------------------------------------------------------------

def serve() -> int:
    """The repository on a local port: the stage loads its pictures and the UI's fonts from it."""
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

    class Server(http.server.ThreadingHTTPServer):
        request_queue_size = 256  # the default of 5 refuses some of the stage's pictures on a busy machine

    server = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=mm.ROOT))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


def stage(p, bpm: float):
    page = mm.browser(p).new_page(viewport={"width": W, "height": H})
    page.on("pageerror", lambda e: print("spot.html:", e))
    page.goto(f"http://127.0.0.1:{serve()}/scripts/video/spot.html?bpm={bpm}")
    page.wait_for_function("window.ready", timeout=60000)
    return page


def part(k: int, first: int, last: int, bpm: float) -> Path:
    """Frames first..last as a video of its own; runs in its own process."""
    from playwright.sync_api import sync_playwright

    path = WORK / f"part{k}.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-color_range", "tv", "-vf", "scale=out_range=tv", str(path)], stdin=subprocess.PIPE)
    with sync_playwright() as p:
        page = stage(p, bpm)
        for i in range(first, last):
            page.evaluate("t => draw(t)", i / FPS)
            ff.stdin.write(page.screenshot(type="jpeg", quality=97))
        page.context.browser.close()
    ff.stdin.close()
    if ff.wait():
        raise SystemExit("ffmpeg failed")
    return path


def render(bpm: float, music: Path | None, drop: float, repeat: float, volume: float) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        page = stage(p, bpm)
        total, logo = page.evaluate("[TOTAL, DROP]")
        page.context.browser.close()
    if music and drop < logo:
        raise SystemExit(f"--drop must be at least {logo:.2f} s: the intro plays before it")
    n, t0 = round(total * FPS), time.monotonic()
    jobs = max(1, min(6, (os.cpu_count() or 2) // 2))
    edges = [round(n * k / jobs) for k in range(jobs + 1)]
    with ProcessPoolExecutor(jobs) as pool:
        parts = list(pool.map(part, range(jobs), edges, edges[1:], [bpm] * jobs))
    (WORK / "parts.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(WORK / "parts.txt")]
    if music:
        fades = f"volume={volume}dB,afade=t=in:d=0.4,afade=t=out:st={total - 2:.3f}:d=2[a]"
        if repeat:  # 10 ms of crossfade: no click where the two meet
            cmd += ["-ss", f"{drop - logo:.3f}", "-t", f"{logo + repeat:.3f}", "-i", str(music),
                    "-ss", f"{drop - 0.01:.3f}", "-i", str(music)]
            fades = f"[1:a][2:a]acrossfade=d=0.01,{fades}"
        else:
            cmd += ["-ss", f"{drop - logo:.3f}", "-i", str(music)]
            fades = f"[1:a]{fades}"
        cmd += ["-filter_complex", fades, "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    subprocess.run([*cmd, "-c:v", "copy", "-movflags", "+faststart", str(OUT)], check=True)
    print("wrote", OUT.relative_to(mm.ROOT), f"{OUT.stat().st_size / 1e6:.1f} MB, {total:.1f} s,",
          f"rendered in {time.monotonic() - t0:.0f} s")


def stills(bpm: float, seconds: list[float]) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        page = stage(p, bpm)
        for t in seconds:
            page.evaluate("t => draw(t)", t)
            Image.open(io.BytesIO(page.screenshot())).save(WORK / f"still-{t:05.2f}.png")
        page.context.browser.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--music", type=Path, help="audio track under the video")
    ap.add_argument("--bpm", type=float, default=150, help="tempo of the track: all cuts are on its beat")
    ap.add_argument("--drop", type=float, default=0, help="second in the track where the logo appears")
    ap.add_argument("--repeat", type=float, default=0, help="seconds after the drop until the track starts again there")
    ap.add_argument("--volume", type=float, default=0, help="music gain in dB, e.g. -6 for quieter")
    ap.add_argument("--reuse", action="store_true", help="keep the captured pictures of the last run")
    ap.add_argument("--stills", type=float, nargs="+", metavar="SECOND", help="only PNGs of these moments")
    args = ap.parse_args()
    if args.music and not args.music.is_file():
        raise SystemExit(f"no such file: {args.music}")
    if not (args.reuse and (WORK / "data.json").is_file()):
        capture()
    if args.stills:
        stills(args.bpm, args.stills)
    else:
        render(args.bpm, args.music, args.drop, args.repeat, args.volume)


if __name__ == "__main__":
    main()
