"""Generate docs/reference.md (all node/service types incl. built-in mods) and docs/img/*.png
(LED-style previews of all scene templates) from the code, so the docs can't drift.

    python scripts/gen_docs.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pyxel.app import App
from pyxel.nodes import REGISTRY, Context, from_dict
from pyxel.notifications import Notification
from pyxel.services import SERVICE_TYPES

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
    rows = ["| Feld | Typ | Standard | Beschreibung |", "|---|---|---|---|"]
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


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        app = App(Path(tmp), backend="preview", mod_paths=[ROOT / "examples" / "mods" / "hello"])
        builtin_nodes = {k: v for k, v in REGISTRY.items() if not v.__module__.startswith("pyxel_mods")}
        mod_nodes = {k: v for k, v in REGISTRY.items() if v.__module__.startswith("pyxel_mods")}

        out = ["# Referenz: Elemente und Services", "",
               ("_Automatisch erzeugt von `scripts/gen_docs.py` - nicht von Hand ändern. "
               "Die Beschreibungen stammen aus dem Code (englisch)._"), "",
               ("Gemeinsame Felder aller Elemente: `name`, `x`, `y`, `visible`, `update_hz`, "
               "`render_hz` (siehe [Szenen](scenes.md))."), ""]
        common = {"name", "x", "y", "visible", "update_hz", "render_hz"}
        for title, group in (("Elemente (Kern)", builtin_nodes), ("Elemente aus Mods", mod_nodes)):
            out += [f"## {title}", ""]
            for name, cls in sorted(group.items()):
                if name == "counter":
                    continue  # test helper
                out += [f"### `{name}`", "", doc(cls), "",
                        "\n".join(r for r in table(cls).splitlines()
                                  if not any(r.startswith(f"| `{c}` ") for c in common)), ""]
        out += ["## Services", "", ("Gemeinsame Felder: `id` (Präfix der Daten-Keys), `enabled`, "
                "`interval` (Sekunden)."), ""]
        for name, cls in sorted(SERVICE_TYPES.items()):
            if name in ("fake", "oauth_test"):
                continue
            mod = " (Mod)" if cls.__module__.startswith("pyxel_mods") else ""
            out += [f"### `{name}`{mod}", "", doc(cls), "",
                    "\n".join(r for r in table(cls).splitlines()
                              if not any(r.startswith(f"| `{c}` ") for c in ("id", "enabled"))), ""]
        (ROOT / "docs").mkdir(exist_ok=True)
        (ROOT / "docs" / "reference.md").write_text("\n".join(out), encoding="utf-8", newline="\n")

        # previews with sample data
        cover = Image.linear_gradient("L").resize((64, 64)).convert("RGB")
        cover = Image.merge("RGB", (cover.split()[0], cover.split()[0].rotate(90), Image.new("L", (64, 64), 120)))
        app.assets.put_memory("spotify_cover", cover)
        demo = Image.new("RGB", (64, 32))
        dd = ImageDraw.Draw(demo)
        for i in range(32):
            dd.line((0, i, 63, i), fill=(20 + i * 3, 40 + i * 2, 120 - i * 2))
        dd.ellipse((40, 4, 56, 20), fill=(255, 200, 60))
        app.assets.put_memory("demo", demo)
        app.notifications.push(Notification(title="Haustür", text="Es hat geklingelt", color="#ff5555", duration=0))
        app.notifications.push(Notification(title="Waschmaschine fertig", color="#55ccff", duration=0))
        data = app.ctx.data
        data.update({
            "weather.temp": 21.3, "weather.code": 2, "weather.is_day": True, "weather.text": "partly cloudy",
            "weather.today_min": 14, "weather.today_max": 23, "weather.sunrise_h": 6, "weather.sunset_h": 21,
            "spotify.title": "Neon Nights", "spotify.artist": "Pixel Band", "spotify.track_id": "x",
            "spotify.progress_ms": 60000, "spotify.duration_ms": 180000, "spotify.is_playing": False,
            "calendar.next_title": "Zahnarzt", "calendar.next_when": "Heute 14:30",
            "calendar._events": [{"title": "Zahnarzt", "when": "Heute 14:30"},
                                 {"title": "Sport", "when": "Morgen 18:00"}],
            "dice.value": 4,
        })
        ctx = Context(data=data, assets=app.assets)
        img_dir = ROOT / "docs" / "img"
        img_dir.mkdir(exist_ok=True)
        for name, tpl in sorted(app.templates.items()):
            tpl = {**tpl, "children": [
                {**c, "asset": "demo"} if c.get("type") in ("image", "gif") and not c.get("asset") else c
                for c in tpl["children"]]}
            if name.endswith("slideshow"):
                tpl["children"][0]["assets"] = ["demo"]
            if name.endswith("video"):
                continue  # needs a real video file
            scene = from_dict(tpl)
            for f in range(25):
                scene.tick(f / 10, ctx, (64, 32))
            led(scene._layer).save(img_dir / f"{name.replace('/', '_')}.png")
        print("wrote docs/reference.md and", len(list(img_dir.glob("*.png"))), "previews")


if __name__ == "__main__":
    main()
