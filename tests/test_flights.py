import asyncio

import pytest
from pydantic import ValidationError

from dotstage.mods import ModAPI
from dotstage.mods_builtin.flights import summarize
from dotstage.nodes import Context, from_dict
from dotstage.services import SERVICE_TYPES

# trimmed /v2/point answer of api.adsb.lol
POINT = {"msg": "No error", "total": 4, "ac": [
    {"hex": "3006b5", "flight": "DLA253  ", "r": "I-ADJU", "t": "E195", "alt_baro": 3375, "gs": 175.3,
     "track": 69.29, "dst": 13.701, "dir": 90},
    {"hex": "3c4b26", "flight": "DLH7LL  ", "t": "A320", "alt_baro": 8775, "gs": 264.9, "track": 249.44,
     "dst": 8.792, "dir": 0},
    {"hex": "3c6dd1", "flight": "DLH9917 ", "t": "A321", "alt_baro": "ground", "gs": 22.5, "dst": 1.596},
    {"hex": "3c5ee1", "t": "A20N", "alt_baro": -50, "gs": 130.4, "true_heading": 69.3, "dst": 1.934, "dir": 180},
]}


def test_summarize_nearest_airborne():
    # the taxiing plane is closer but not counted; the nearest airborne one has no callsign
    out = summarize(POINT)
    assert out.pop("_aircraft")[0]["ts"] > 0
    assert out == {"count": 3, "callsign": "3C5EE1", "type": "A20N", "altitude": 0,
                                "speed": 242, "distance": 3.6, "heading": 69}
    out = summarize({"ac": POINT["ac"][:2]})
    del out["_aircraft"]
    assert out == {"count": 2, "callsign": "DLH7LL", "type": "A320", "altitude": 2675, "speed": 491,
                   "distance": 16.3, "heading": 249}


def test_summarize_empty():
    empty = {"count": 0, "callsign": "", "type": "", "altitude": None, "speed": None, "distance": None,
             "heading": None, "_aircraft": []}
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
    out = asyncio.run(svc.fetch())
    assert out["count"] == 3 and out["radius"] == 20 and 0 <= out["sunrise_h"] < out["sunset_h"] < 24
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


def test_planes_fly_on_between_fetches(app, monkeypatch):
    sky = from_dict({"type": "flight_sky", "home_color": "#000000", "ring_color": "#00000000"})
    now = 1000.0
    monkeypatch.setattr("time.time", lambda: now)
    planes = summarize({"ac": [{"alt_baro": 9000, "dst": 5.4, "dir": 270, "gs": 486, "track": 90, "seen_pos": 0}]})
    assert planes["_aircraft"][0]["east"] == -10.0 and planes["_aircraft"][0]["north"] == 0

    def middle():
        img = sky.render((60, 60), 0, {"radius": 15, **planes})
        xs = [x for x in range(60) for y in range(60) if min(img.getpixel((x, y))[::3]) > 150]  # without contrail and ring
        return sum(xs) / len(xs)

    start = middle()
    now += 40  # 900 km/h east = 10 km: over the place in the middle
    assert start < 14 and abs(middle() - 30) < 2
    now += 3600
    img = sky.render((60, 60), 0, planes)
    assert not any(img.getpixel((x, y))[0] for x in range(60) for y in range(60))  # flown away
