import asyncio

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin.flights import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# trimmed /v2/point answer of api.adsb.lol
POINT = {"msg": "No error", "total": 4, "ac": [
    {"hex": "3006b5", "flight": "DLA253  ", "r": "I-ADJU", "t": "E195", "alt_baro": 3375, "gs": 175.3,
     "track": 69.29, "dst": 13.701},
    {"hex": "3c4b26", "flight": "DLH7LL  ", "t": "A320", "alt_baro": 8775, "gs": 264.9, "track": 249.44,
     "dst": 8.792},
    {"hex": "3c6dd1", "flight": "DLH9917 ", "t": "A321", "alt_baro": "ground", "gs": 22.5, "dst": 1.596},
    {"hex": "3c5ee1", "t": "A20N", "alt_baro": -50, "gs": 130.4, "true_heading": 69.3, "dst": 1.934},
]}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["flights"].loaded, app.mods.mods["flights"].error
    return app


def test_summarize_nearest_airborne():
    # the taxiing plane is closer but not counted; the nearest airborne one has no callsign
    assert summarize(POINT) == {"count": 3, "callsign": "3C5EE1", "type": "A20N", "altitude": 0,
                                "speed": 242, "distance": 3.6, "heading": 69}
    out = summarize({"ac": POINT["ac"][:2]})
    assert out == {"count": 2, "callsign": "DLH7LL", "type": "A320", "altitude": 2675, "speed": 491,
                   "distance": 16.3, "heading": 249}


def test_summarize_empty():
    empty = {"count": 0, "callsign": "", "type": "", "altitude": None, "speed": None, "distance": None,
             "heading": None}
    assert summarize({"ac": [], "msg": "No error"}) == empty
    assert summarize(None) == empty
    assert summarize({"ac": [{"hex": "x", "alt_baro": 1000}]}) == empty  # no position


def test_fetch(app, monkeypatch):
    urls = []

    async def fake_get_json(url, headers=None, timeout=10):
        urls.append(url)
        return POINT

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["flights"](id="flights", latitude=50.03, longitude=8.57, radius_km=20)
    assert asyncio.run(svc.fetch())["count"] == 3
    assert urls == ["https://api.adsb.lol/v2/point/50.03/8.57/10.8"]
    with pytest.raises(ValidationError):
        SERVICE_TYPES["flights"](id="flights", interval=5)


def test_templates_render(app):
    data = {"flights.count": 3, "flights.callsign": "DLH7LL", "flights.type": "A320",
            "flights.altitude": 2675, "flights.speed": 491, "flights.distance": 4.2, "flights.heading": 249}
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpl = app.templates_for(size, lang)["flights/plane"]
            scene = app.scenes.parse_dict(tpl)
            for f in range(3):
                scene.tick(f / 10, Context(data=data), size)
            assert scene._layer.getbbox()  # something was drawn


def test_heading_north_is_a_heading():
    plane = {"alt_baro": 1000, "dst": 1.0, "true_heading": 12.0}
    assert summarize({"ac": [{**plane, "track": 0}]})["heading"] == 0
    assert summarize({"ac": [plane]})["heading"] == 12
