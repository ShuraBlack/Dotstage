import asyncio
import datetime as dt
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import quakes
from dotstage.mods_builtin.quakes import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def feature(mag, place, ms, lon, lat, depth):
    return {"type": "Feature", "properties": {
        "mag": mag, "place": place, "time": ms, "updated": ms + 4955000, "tz": None,
        "url": "https://earthquake.usgs.gov/earthquakes/eventpage/us7000u5k4", "felt": None, "cdi": None,
        "mmi": None, "alert": None, "status": "reviewed", "tsunami": 0, "sig": 354, "net": "us",
        "magType": "mb", "type": "earthquake", "title": f"M {mag} - {place}"},
        "geometry": {"type": "Point", "coordinates": [lon, lat, depth]}, "id": "us7000u5k4"}


# trimmed answer of earthquake.usgs.gov/fdsnws/event/1/query?format=geojson (December 2026), newest first
ANSWER = {"type": "FeatureCollection", "metadata": {
    "generated": 1796987775000, "title": "USGS Earthquakes", "status": 200, "api": "2.9.0", "count": 3},
    "features": [
        feature(4.6, "17 km S of Neochórion, Greece", 1796728047257, 21.2933, 38.2558, 10),
        feature(4.8, "53 km E of Onagawa Chō, Japan", 1796974824492, 142.0541, 38.4865, 55.523),
        feature(None, "unknown magnitude", 1796900000000, 0, 0, 10)]}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["quakes"].loaded, app.mods.mods["quakes"].error
    return app


def test_summarize():
    out = summarize(ANSWER, 52.52, 13.41, "de")  # Berlin
    assert (out["mag"], out["place"], out["depth"], out["count"]) == (4.8, "53 km E of Onagawa Chō, Japan", 56, 2)
    assert out["distance"] == pytest.approx(8750, abs=50) and out["time"] == "Fr " + dt.datetime.fromtimestamp(1796974824.492).strftime("%H:%M")
    assert (out["latest_mag"], out["latest_place"]) == (4.8, out["place"])  # also the newest
    assert [q["mag"] for q in out["_quakes"]] == [4.8, 4.6]
    assert out["_quakes"][1]["distance"] == pytest.approx(1700, abs=50)
    empty = summarize({"type": "FeatureCollection", "features": []}, 52.52, 13.41)
    assert empty["count"] == 0 and empty["mag"] == "" and empty["latest_place"] == "" and empty["_quakes"] == []


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return ANSWER

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    asyncio.run(SERVICE_TYPES["quakes"](id="quakes").fetch())
    out = asyncio.run(SERVICE_TYPES["quakes"](id="q", radius=1500, min_magnitude=2.5, days=7).fetch())
    world, near = (parse_qs(urlsplit(u).query) for u in calls)
    assert calls[0].startswith(quakes.URL) and "latitude" not in world and world["minmagnitude"] == ["4.5"]
    assert near["maxradiuskm"] == ["1500"] and near["latitude"] == ["52.52"] and near["minmagnitude"] == ["2.5"]
    assert out["count"] == 2


def test_templates_render(app):
    demo = json.loads((Path(quakes.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("quakes/")}
            assert set(tpls) == {"quakes/earthquake"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
