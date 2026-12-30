import asyncio
import json
from pathlib import Path

import pytest

from dotstage.mods import ModAPI
from dotstage.mods_builtin import iss
from dotstage.mods_builtin.iss import IssMap, ground_track, summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES
from dotstage.util import distance_km

# answer of api.wheretheiss.at/v1/satellites/25544
POS = {"name": "iss", "id": 25544, "latitude": 40.283072851985, "longitude": -139.75325093203,
       "altitude": 417.51239960586, "velocity": 27604.001044082, "visibility": "daylight",
       "footprint": 4494.7859518213, "timestamp": 1796580508, "daynum": 2461381.2558796,
       "solar_lat": -22.552070283443, "solar_lon": 265.66152775938, "units": "kilometers"}


def test_distance():
    assert distance_km(52.52, 13.41, 48.86, 2.35) == pytest.approx(878, abs=3)  # Berlin - Paris
    assert distance_km(0, 0, 0, 180) == pytest.approx(20015, abs=1)


def test_summarize():
    # Berlin: far away and, with the sun over the Pacific (solar_lon 265.7 = -94.3), dark
    out = summarize(POS, 52.52, 13.41)
    assert (out["latitude"], out["longitude"], out["altitude"], out["speed"]) == (40.28, -139.75, 418, 27604)
    assert out["night"] and out["sunlit"] and not out["visible"] and out["distance"] > 8000
    # close below the ISS in the afternoon: not dark
    near = summarize(POS, 45.0, -130.0)
    assert near["distance"] < 1500 and not near["night"] and not near["visible"]
    # the same place at night (sun over Asia) sees it
    assert summarize({**POS, "solar_lon": 80.0}, 45.0, -130.0)["visible"]
    # in the earth's shadow the station can't be seen
    assert not summarize({**POS, "solar_lon": 80.0, "visibility": "eclipsed"}, 45.0, -130.0)["visible"]
    with pytest.raises(ValueError, match="no ISS position"):
        summarize({"error": "not found"}, 0, 0)


def test_direction_of_flight():
    before = {**POS, "latitude": 39.0, "timestamp": POS["timestamp"] - 30}
    assert summarize(POS, 0, 0)["_north"] is None  # one position has no direction
    assert summarize(POS, 0, 0, before)["_north"] is True
    assert summarize(POS, 0, 0, {**before, "latitude": 41.0})["_north"] is False
    assert summarize(POS, 0, 0, {**before, "timestamp": POS["timestamp"] - 3600})["_north"] is None


def test_ground_track():
    # real positions of api.wheretheiss.at, 0, 10, 25, 47 and 93 minutes apart
    for seconds, lat, lon in ((0, 16.5, 76.8), (600, -13.9, 99.0), (1500, -49.7, 151.9), (2800, -15.8, -114.5), (5574, 16.3, 53.4)):
        assert distance_km(*ground_track(16.5, 76.8, False, seconds), lat, lon) < 60


def test_map_spots():
    size = (64, 26)
    assert IssMap.spot(size, 52.5, 13.4) == (34, 5)  # Berlin
    assert IssMap.spot(size, 0, 180) == IssMap.spot(size, 0, -180) == (0, 15)
    assert IssMap.spot(size, 90, 0)[1] == 0 and IssMap.spot(size, -90, 0)[1] == 25  # stays on the map


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return POS

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["iss"](id="iss").fetch())
    assert calls == ["https://api.wheretheiss.at/v1/satellites/25544"] and out["distance"] > 8000


def test_templates_render(app):
    demo = json.loads((Path(iss.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("iss/")}
            assert set(tpls) == {"iss/globe", "iss/iss", "iss/world-map"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
