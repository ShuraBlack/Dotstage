"""Generate docs/reference/elements-and-services.md (all node/service types incl. built-in mods)
and docs/img/scenes/*.png (LED-style previews of all scene templates) from the code, so the docs can't drift.

    python scripts/gen_docs.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import random
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from dotstage.app import App
from dotstage.config import MatrixConfig, Settings
from dotstage.i18n import localize_template
from dotstage.nodes import REGISTRY, Context, from_dict
from dotstage.notifications import Notification
from dotstage.playback import cover_colors, position
from dotstage.services import SERVICE_TYPES

SKIP = {"type", "type_name"}


def type_of(prop: dict, defs: dict) -> str:
    if "$ref" in prop:
        return prop["$ref"].split("/")[-1]
    if "anyOf" in prop:
        return " \\| ".join(type_of(p, defs) for p in prop["anyOf"])
    if "enum" in prop:
        return " \\| ".join(f"`{v}`" for v in prop["enum"])
    if prop.get("type") == "array":
        return f"list[{type_of(prop.get('items', {}), defs)}]"
    return {"integer": "int", "number": "float", "string": "str", "boolean": "bool",
            "object": "dict", "null": "None"}.get(prop.get("type", ""), prop.get("type", "any"))


def table(cls) -> str:
    schema = cls.model_json_schema()
    rows = ["| Field | Type | Default | Description |", "|---|---|---|---|"]
    for name, prop in schema.get("properties", {}).items():
        if name in SKIP or name == "children":
            continue
        default = prop.get("default", "")
        if isinstance(default, dict):
            default = ""  # nested settings get their own table
        default = f"`{default}`" if default not in ("", None) else ("`None`" if default is None else "")
        desc = (prop.get("description") or "").replace("|", "\\|")
        rows.append(f"| `{name}` | {type_of(prop, schema.get('$defs', {}))} | {default} | {desc} |")
    return "\n".join(rows)


def doc(cls) -> str:
    text = (cls.__doc__ or "").strip()
    return " ".join(line.strip() for line in text.splitlines())


def panel(img: Image.Image, scale: int = 8) -> Image.Image:
    """Render a frame like the real panel: round LEDs with a soft glow in a dark, rounded frame
    (transparent corners, so it reads as a panel on light and dark pages alike)."""
    rgb = img.convert("RGB")
    size = (rgb.width * scale, rgb.height * scale)
    tile = Image.new("L", (scale * 4, scale * 4))  # one LED, drawn 4x larger for smooth edges
    ImageDraw.Draw(tile).ellipse((scale * 0.5, scale * 0.5, scale * 3.5, scale * 3.5), fill=255)
    tile = tile.resize((scale, scale), Image.LANCZOS)
    mask = Image.new("L", size)
    for x in range(0, size[0], scale):
        for y in range(0, size[1], scale):
            mask.paste(tile, (x, y))
    unlit = ImageChops.lighter(rgb, Image.new("RGB", rgb.size, (22, 22, 26)))  # dark LEDs stay visible
    dots = Image.composite(unlit.resize(size, Image.NEAREST), Image.new("RGB", size, (6, 6, 8)), mask)
    glow = rgb.resize(size, Image.BILINEAR).filter(ImageFilter.GaussianBlur(scale * 0.9))
    lit = Image.composite(dots, ImageEnhance.Brightness(glow).enhance(0.6), mask)  # glow only between LEDs
    pad = scale * 2
    out = Image.new("RGBA", (size[0] + 2 * pad, size[1] + 2 * pad))
    frame = Image.new("L", out.size)
    ImageDraw.Draw(frame).rounded_rectangle((0, 0, out.width - 1, out.height - 1), radius=pad, fill=255)
    out.paste((14, 14, 17, 255), mask=frame)
    out.paste(lit, (pad, pad))
    return out


def save_png(img: Image.Image, path: Path) -> None:
    """Palette PNG: a fraction of the size, no visible loss on LED renders."""
    img.quantize(256, method=Image.Quantize.FASTOCTREE).save(path, optimize=True)


def demo_data(app: App) -> Context:
    """Sample data + assets so templates render like on a real Pi."""
    cover = Image.linear_gradient("L").resize((64, 64)).convert("RGB")
    cover = Image.merge("RGB", (cover.split()[0], cover.split()[0].rotate(90), Image.new("L", (64, 64), 120)))
    for name in ("spotify_cover", "media_cover"):
        app.assets.put_memory(name, cover)
    demo = Image.new("RGB", (64, 64))  # sunset over hills, stands in for a user photo
    dd = ImageDraw.Draw(demo)
    for i in range(64):
        dd.line((0, i, 63, i), fill=(40 + i * 3, 30 + i, 90 - i))
    dd.ellipse((34, 14, 54, 34), fill=(255, 190, 80))
    dd.polygon([(0, 40), (20, 30), (40, 42), (64, 34), (64, 64), (0, 64)], fill=(30, 20, 40))
    dd.polygon([(0, 52), (30, 44), (64, 54), (64, 64), (0, 64)], fill=(12, 8, 20))
    for name in ("demo", "picture_of_day_image"):
        app.assets.put_memory(name, demo)
    app.notifications.push(Notification(title="Doorbell", text="Someone rang the bell", color="#ff5555", duration=0))
    app.notifications.push(Notification(title="Laundry", color="#55ccff", duration=0))
    data = app.ctx.data
    data.update({
        "weather.temp": 21.3, "weather.code": 1, "weather.is_day": True, "weather.text": "sunny",
        "weather.today_min": 14, "weather.today_max": 23, "weather.sunrise_h": 6, "weather.sunset_h": 21,
        "weather.sunrise": "06:12", "weather.sunset": "20:48", "weather.humidity": 64, "weather.wind": 12.4,
        "weather.feels_like": 20.1,
        "weather._daily": [
            {"day": "Today", "date": "2026-06-13", "code": 2, "min": 14.2, "max": 23.1, "precip": 10},
            {"day": "Sun", "date": "2026-06-14", "code": 61, "min": 12.8, "max": 18.6, "precip": 70},
            {"day": "Mon", "date": "2026-06-15", "code": 3, "min": 11.5, "max": 17.9, "precip": 20},
            {"day": "Tue", "date": "2026-06-16", "code": 0, "min": 13.9, "max": 25.4, "precip": 0},
        ],
        "weather._hourly": [
            {"hour": f"{(14 + i) % 24:02d}", "temp": t, "code": 2 if i < 6 else 61 if 14 < i < 20 else 3,
             "precip": 60 if 14 < i < 20 else 5}
            for i, t in enumerate((21.3, 22.4, 23.0, 22.6, 21.5, 19.8, 18.1, 16.9, 16.0, 15.4, 15.0, 14.6,
                                   14.3, 14.1, 14.0, 14.2, 14.9, 15.8, 16.9, 17.8, 18.6, 19.1, 19.4, 19.3))
        ],
        "spotify.title": "Neon Nights", "spotify.artist": "Pixel Band", "spotify.track_id": "x",
        "spotify.progress_ms": 60000, "spotify.duration_ms": 180000, "spotify.is_playing": False,
        "calendar.next_title": "Dentist", "calendar.next_when": "Today 14:30",
        "calendar.count": 4,
        "calendar._events": [{"title": "Dentist", "when": "Today 14:30"},
                             {"title": "Gym", "when": "Tomorrow 18:00"},
                             {"title": "Day off", "when": "Sat 12/12"},
                             {"title": "Team meeting", "when": "Mon 12/14 09:00"}],
        "dice.value": 4,
    })
    for mod in app.mods.mods.values():  # mods bring sample data for their previews: demo.json
        if (mod.path / "demo.json").is_file():
            data.update(json.loads((mod.path / "demo.json").read_text(encoding="utf-8")))
    for svc, accent in (("spotify", "#1ed760"), ("media", "#ffb347")):  # what their services add
        values = {k: data.get(f"{svc}.{k}") for k in ("is_playing", "progress_ms", "duration_ms")}
        data.update({f"{svc}.{k}": v for k, v in {**position(values), **cover_colors(cover, accent)}.items()})
    now = time.time()
    for i, e in enumerate(data.get("calendar._events", [])):  # countdowns need real times
        e.setdefault("ts", now + [8130, 108000, 604800, 777600][i % 4])
        e.setdefault("end_ts", e["ts"] + 3600)
    rnd = random.Random(3)
    cpu = [max(2, min(98, 25 + 20 * math.sin(i / 6) + rnd.uniform(-12, 12) + (40 if 38 < i < 46 else 0)))
           for i in range(60)]
    data.update({
        "system.cpu": cpu[-1], "system.cpu_temp": 52.4, "system.ram": 46.0, "system.disk": 37.4,
        "system.load": 0.42, "system.hostname": "dotstage", "system.ip": "192.168.1.42", "system.uptime_h": 52.3,
        "system._history_cpu": cpu, "system._history_temp": [48 + c / 6 for c in cpu],
        "system._history_ram": [41 + i / 12 for i in range(60)],
    })
    return Context(data=data, assets=app.assets)


# Previews render at this moment (matches the demo weather: "Today" 2026-06-13, hours from 14:00).
T0 = dt.datetime(2026, 6, 13, 14, 25, tzinfo=dt.UTC).timestamp()
CLOCK = [T0]


@contextmanager
def frozen_clock():
    """Same time and random numbers on every run and every machine (local time = UTC), so a preview
    only changes when its template or an element changes."""
    real_dt, real_date, real_strftime, real_seed = dt.datetime, dt.date, time.strftime, random.Random.seed

    class FrozenDatetime(real_dt):
        @classmethod
        def now(cls, tz=None):
            t = real_dt.fromtimestamp(CLOCK[0], dt.UTC)
            return t.astimezone(tz) if tz else t.replace(tzinfo=None)

        @classmethod
        def today(cls):
            return cls.now()

        # naive datetimes count as UTC too, not as the machine's zone (e.g. countdown targets)
        @classmethod
        def fromtimestamp(cls, t, tz=None):
            return super().fromtimestamp(t, tz) if tz else super().fromtimestamp(t, dt.UTC).replace(tzinfo=None)

        def timestamp(self):
            return real_dt.timestamp(self.replace(tzinfo=dt.UTC) if self.tzinfo is None else self)

    class FrozenDate(real_date):
        @classmethod
        def today(cls):
            return FrozenDatetime.now().date()

        @classmethod
        def fromtimestamp(cls, t):
            return FrozenDatetime.fromtimestamp(t).date()

    with patch.multiple(time, time=lambda: CLOCK[0], monotonic=lambda: CLOCK[0],
                        localtime=lambda secs=None: time.gmtime(CLOCK[0] if secs is None else secs),
                        strftime=lambda fmt, t=None: real_strftime(fmt, t or time.gmtime(CLOCK[0]))),             patch.object(random.Random, "seed",  # random.Random() of effects: 0 instead of OS entropy
                         lambda self, a=None, version=2: real_seed(self, 0 if a is None else a, version)),             patch.object(os, "urandom", random.randbytes):  # noise of fire and life effects
        dt.datetime, dt.date = FrozenDatetime, FrozenDate
        try:
            yield
        finally:
            dt.datetime, dt.date = real_dt, real_date


def render_template(tpl: dict, ctx: Context, size: tuple[int, int]) -> Image.Image:
    tpl = localize_template(tpl, "en")
    for c in tpl["children"]:
        if c.get("type") in ("image", "gif") and not c.get("asset"):
            c["asset"] = "demo"
        if c.get("type") == "slideshow":
            c["assets"] = ["demo"]
    random.seed(0)  # effects and particles start the same way in every run
    CLOCK[0] = T0
    scene = from_dict(tpl)
    for f in range(25):
        CLOCK[0] = T0 + f / 10  # clocks and timers that read the time themselves move with the ticks
        scene.tick(CLOCK[0], ctx, size)
    return scene._layer


def template_size(name: str) -> tuple[int, int]:
    """"dotstage/weather@64x64" -> (64, 64); templates without a size are made for 64x32."""
    variant = name.partition("@")[2]
    w, _, h = variant.partition("x")
    return (int(w), int(h)) if variant else (64, 32)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        app = App(Path(tmp), backend="preview", mod_paths=[ROOT / "examples" / "mods" / "hello"])
        builtin_nodes = {k: v for k, v in REGISTRY.items() if not v.__module__.startswith("dotstage_mods")}
        mod_nodes = {k: v for k, v in REGISTRY.items() if v.__module__.startswith("dotstage_mods")}

        out = ["# Reference: elements, services and settings", "",
               ("_Generated by `scripts/gen_docs.py` - do not edit by hand. "
               "The descriptions come from the code._"), "",
               ("Fields shared by all elements: `name`, `x`, `y`, `visible`, `update_hz`, "
               "`render_hz`, `filters` (see [Scenes](../using/scenes.md))."), ""]
        common = {"name", "x", "y", "visible", "update_hz", "render_hz", "filters"}
        for title, group in (("Elements (core)", builtin_nodes), ("Elements from mods", mod_nodes)):
            out += [f"## {title}", ""]
            for name, cls in sorted(group.items()):
                if name == "counter":
                    continue  # test helper
                out += [f"### `{name}`", "", doc(cls), "",
                        "\n".join(r for r in table(cls).splitlines()
                                  if not any(r.startswith(f"| `{c}` ") for c in common)), ""]
        out += ["## Services", "", ("Shared fields: `id` (prefix of the data keys), `enabled`, "
                "`interval` (seconds)."), ""]
        for name, cls in sorted(SERVICE_TYPES.items()):
            if name in ("fake", "oauth_test"):
                continue
            mod = " (Mod)" if cls.__module__.startswith("dotstage_mods") else ""
            out += [f"### `{name}`{mod}", "", doc(cls), "",
                    "\n".join(r for r in table(cls).splitlines()
                              if not any(r.startswith(f"| `{c}` ") for c in ("id", "enabled"))), ""]
        out += ["## Settings", "", ("`<data>/settings.json`, edited under **System** in the web UI or with "
                "`python -m dotstage --data <folder> config key=value`. See [Configuration](configuration.md)."), "",
                table(Settings), "", "### `matrix`", "",
                "Hardware options; they take effect after a restart.", "", table(MatrixConfig), ""]
        ref = ROOT / "docs" / "reference" / "elements-and-services.md"
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_text("\n".join(out), encoding="utf-8", newline="\n")

        # previews with sample data
        img_dir = ROOT / "docs" / "img" / "scenes"
        img_dir.mkdir(parents=True, exist_ok=True)
        for old in img_dir.glob("*.png"):
            old.unlink()
        with frozen_clock():
            ctx = demo_data(app)
            for name, tpl in sorted(app.templates.items()):
                if name.endswith("video"):
                    continue  # needs a real video file
                img = render_template(tpl, ctx, template_size(name))
                save_png(panel(img), img_dir / f"{name.replace('/', '_').replace('@', '_')}.png")
        gallery = ROOT / "docs" / "reference" / "templates.md"
        gallery.write_text(templates_page(app), encoding="utf-8", newline="\n")
        print("wrote", ref.relative_to(ROOT), gallery.relative_to(ROOT), "and",
              len(list(img_dir.glob("*.png"))), "previews")


def templates_page(app: App) -> str:
    """Every template as a picture, grouped by the mod that brings it (64x64 variant where there is one)."""
    out = ["# All scene templates", "",
           "_Generated by `scripts/gen_docs.py` from the templates and the sample data of each mod._", "",
           ("Every template under **Scenes → New scene**, rendered as it looks on a 64x64 panel (64x32 where "
            "a template has no 64x64 variant). The pictures are rendered from the software, not photographed. "
            "Templates that read live data show sample values here. See [Built-in scenes](../using/built-in-scenes.md)."), ""]
    groups: dict[str, list[str]] = {}
    for name in sorted(app.templates):
        base = name.partition("@")[0]
        if not base.endswith("video") and base not in groups.setdefault(base.split("/")[0], []):
            groups[base.split("/")[0]].append(base)
    for mod in sorted(groups, key=lambda m: (m != "dotstage", m)):
        title = {"dotstage": "Core", "hello": "`hello` (the example mod in `examples/mods`, not built in)"}.get(mod, f"`{mod}`")
        out += [f"## {title}", "", "| | | | |", "|---|---|---|---|"]
        cells = []
        for base in groups[mod]:
            key = f"{base}@64x64" if f"{base}@64x64" in app.templates else base
            title = localize_template(app.templates[key], "en").get("name") or base
            size = "64x64" if "@" in key else "64x32"
            file = key.replace("/", "_").replace("@", "_")
            cells.append(f'<img src="../img/scenes/{file}.png" width="180" alt="{title} template on a {size} panel">'
                         f"<br>{title}<br>`{base}`")
        for i in range(0, len(cells), 4):
            row = cells[i:i + 4] + [""] * (4 - len(cells[i:i + 4]))
            out.append("| " + " | ".join(row) + " |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    main()
