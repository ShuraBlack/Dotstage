import asyncio
import json
from pathlib import Path

from dotstage import mods
from dotstage.app import App
from dotstage.mods_builtin import air
from dotstage.nodes import Context, Scene, from_dict
from dotstage.services import SERVICE_TYPES

CURRENT = {"european_aqi": 34, "us_aqi": 52, "pm2_5": 8.4, "pm10": 14.2, "nitrogen_dioxide": 18.5,
           "ozone": 61.0, "uv_index": 2.1, "alder_pollen": 4.0, "birch_pollen": 72.0, "grass_pollen": 12.0,
           "mugwort_pollen": 0.0, "olive_pollen": None, "ragweed_pollen": 0.0}


def test_levels_and_summary():
    assert [air.aqi_level(v) for v in (0, 20, 21, 55, 99, 140)] == [0, 0, 1, 2, 4, 5]
    assert air.aqi_level(160, "us") == 3
    assert [air.pollen_level(v, "birch") for v in (0, 5, 30, 90, 400)] == [0, 1, 2, 3, 4]
    out = air.summarize(CURRENT, "european", "de")
    assert (out["aqi"], out["aqi_text"], out["aqi_color"]) == (34, "mittel", "#50ccaa")
    assert (out["pollen"], out["pollen_text"], out["pollen_level"]) == ("Birke", "hoch", 3)
    assert [p["name"] for p in out["_pollen"]] == ["Birke", "Gräser", "Erle", "Beifuß", "Ambrosia"]  # no olive
    us = air.summarize(CURRENT, "us")
    assert (us["aqi"], us["aqi_text"]) == (52, "moderate")


def test_outside_europe_has_no_pollen():
    out = air.summarize({"european_aqi": None, "us_aqi": 12, **{f"{k}_pollen": None for k in air.POLLEN}})
    assert out["_pollen"] == [] and out["pollen"] == "" and out["pollen_text"] == "-"
    assert "aqi" not in out and out["aqi_text"] == "-"


def test_service_fetch(tmp_path, monkeypatch):
    App(tmp_path, backend="preview")
    urls = []

    async def fake_get_json(url, headers=None, timeout=10):
        urls.append(url)
        return {"current": CURRENT}

    monkeypatch.setattr(mods.ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["air"](id="air", latitude=48.1, longitude=11.6)
    out = asyncio.run(svc.fetch())
    assert "latitude=48.1&longitude=11.6" in urls[0] and "birch_pollen" in urls[0]
    assert out["aqi_text"] == "fair" and out["pm2_5"] == 8.4 and out["uv"] == 2.1


def test_widgets_render(tmp_path):
    App(tmp_path, backend="preview")
    ctx = Context(data={f"air.{k}": v for k, v in air.summarize(CURRENT).items()})
    for size in ((64, 32), (64, 64)):
        scene = Scene(children=[from_dict({"type": "aqi_gauge", "y": 0, "h": 6}),
                                from_dict({"type": "pollen_bars", "y": 10, "lines": 3})])
        scene.tick(0, ctx, size)
        img = scene._layer.convert("RGB")
        assert img.getpixel((15, 4)) == (0x50, 0xCC, 0xAA)  # second level ("fair") is lit
        assert img.getpixel((5, 4))[0] < 0x50  # first level dimmed
        colors = {c for _, c in img.getcolors()}
        assert (0xFF, 0x8C, 0x42) in colors  # birch: third step lit in orange
    empty = Scene(children=[from_dict({"type": "pollen_bars"})])
    empty.tick(0, Context(data={"air._pollen": []}), (64, 32))
    assert empty._layer.getbbox()  # "No pollen data"


def test_templates_both_languages(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["air"].loaded, app.mods.mods["air"].error
    demo = json.loads((Path(air.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    ctx = Context(data=demo)
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("air/")}
            assert set(tpls) == {"air/air", "air/pollen"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, ctx, size)
                assert scene._layer.getbbox()


def test_pollen_empty_color(tmp_path):
    App(tmp_path, backend="preview")
    scene = Scene(children=[from_dict({"type": "pollen_bars", "empty_color": "#ff0000"})])
    scene.tick(0, Context(data={"air._pollen": []}), (64, 32))
    assert (255, 0, 0) in {c for _, c in scene._layer.convert("RGB").getcolors()}
