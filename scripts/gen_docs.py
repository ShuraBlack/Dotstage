"""Generate docs/reference.md (all node/service types incl. built-in mods) and docs/img/*.png
(LED-style previews of all scene templates) from the code, so the docs can't drift.

    python scripts/gen_docs.py
"""

from __future__ import annotations

import json
import math
import random
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from dotstage.app import App
from dotstage.i18n import localize_template
from dotstage.nodes import REGISTRY, Context, from_dict
from dotstage.notifications import Notification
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
        default = f"`{default}`" if default not in ("", None) else ("`None`" if default is None else "")
        desc = (prop.get("description") or "").replace("|", "\\|")
        rows.append(f"| `{name}` | {type_of(prop, schema.get('$defs', {}))} | {default} | {desc} |")
    return "\n".join(rows)


def doc(cls) -> str:
    text = (cls.__doc__ or "").strip()
    return " ".join(line.strip() for line in text.splitlines())


def led(img: Image.Image, scale: int = 8) -> Image.Image:
    """Upscale with dark gaps between pixels, like a real panel."""
    big = img.convert("RGB").resize((img.width * scale, img.height * scale), Image.NEAREST)
    d = ImageDraw.Draw(big)
    for x in range(0, big.width, scale):
        d.line((x, 0, x, big.height), fill=(0, 0, 0))
    for y in range(0, big.height, scale):
        d.line((0, y, big.width, y), fill=(0, 0, 0))
    return big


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
    app.assets.put_memory("demo", demo)
    app.notifications.push(Notification(title="Front door", text="Someone rang the bell", color="#ff5555", duration=0))
    app.notifications.push(Notification(title="Washing machine done", color="#55ccff", duration=0))
    data = app.ctx.data
    data.update({
        "weather.temp": 21.3, "weather.code": 2, "weather.is_day": True, "weather.text": "mostly clear",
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
                             {"title": "Grandma's birthday", "when": "Sat 12/12"},
                             {"title": "Team meeting", "when": "Mon 12/14 09:00"}],
        "dice.value": 4,
    })
    for mod in app.mods.mods.values():  # mods bring sample data for their previews: demo.json
        if (mod.path / "demo.json").is_file():
            data.update(json.loads((mod.path / "demo.json").read_text(encoding="utf-8")))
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


def render_template(tpl: dict, ctx: Context, size: tuple[int, int]) -> Image.Image:
    tpl = localize_template(tpl, "en")
    for c in tpl["children"]:
        if c.get("type") in ("image", "gif") and not c.get("asset"):
            c["asset"] = "demo"
        if c.get("type") == "slideshow":
            c["assets"] = ["demo"]
    scene = from_dict(tpl)
    for f in range(25):
        scene.tick(f / 10, ctx, size)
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

        out = ["# Reference: elements and services", "",
               ("_Generated by `scripts/gen_docs.py` - do not edit by hand. "
               "The descriptions come from the code._"), "",
               ("Fields shared by all elements: `name`, `x`, `y`, `visible`, `update_hz`, "
               "`render_hz`, `filters` (see [Scenes](scenes.md))."), ""]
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
        (ROOT / "docs").mkdir(exist_ok=True)
        (ROOT / "docs" / "reference.md").write_text("\n".join(out), encoding="utf-8", newline="\n")

        # previews with sample data
        ctx = demo_data(app)
        img_dir = ROOT / "docs" / "img"
        img_dir.mkdir(exist_ok=True)
        for old in img_dir.glob("*.png"):
            old.unlink()
        for name, tpl in sorted(app.templates.items()):
            if name.endswith("video"):
                continue  # needs a real video file
            img = render_template(tpl, ctx, template_size(name))
            led(img).save(img_dir / f"{name.replace('/', '_').replace('@', '_')}.png")
        print("wrote docs/reference.md and", len(list(img_dir.glob("*.png"))), "previews")


if __name__ == "__main__":
    main()
