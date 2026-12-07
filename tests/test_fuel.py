import asyncio
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import fuel
from dotstage.mods_builtin.fuel import level_of, summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# Tankerkönig list.php (type=diesel, sort=price), from the documented demo key, trimmed
PAYLOAD = {
    "ok": True, "license": "CC BY 4.0 -  https://creativecommons.tankerkoenig.de", "data": "MTS-K", "status": "ok",
    "stations": [
        {"id": "474e5046", "name": "TotalEnergies Berlin", "brand": "TotalEnergies", "street": "Margarete-Sommer-Str.",
         "place": "Berlin", "lat": 52.530831, "lng": 13.440946, "dist": 1.1, "price": 2.059, "isOpen": True,
         "houseNumber": "2", "postCode": 10407},
        {"id": "278130b1", "name": "Aral Tankstelle", "brand": "ARAL", "street": "Holzmarktstraße", "place": "Berlin",
         "lat": 52.514153, "lng": 13.421487, "dist": 1.4, "price": 2.079, "isOpen": True, "houseNumber": "12/14",
         "postCode": 10179},
        {"id": "c0ffee", "name": "Freie Tankstelle", "brand": "", "street": "Allee", "place": "Berlin", "dist": 0.9,
         "price": 2.109, "isOpen": True, "houseNumber": "", "postCode": 10178},
        {"id": "closed", "name": "Nachts zu", "brand": "JET", "dist": 0.3, "price": None, "isOpen": False},
        {"id": "nofuel", "name": "Kein Diesel", "brand": "Shell", "dist": 0.5, "price": False, "isOpen": True},
    ],
}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["fuel"].loaded, app.mods.mods["fuel"].error
    return app


def test_summarize():
    out = summarize(PAYLOAD)
    assert (out["price"], out["brand"], out["name"], out["dist"], out["open"]) == (2.059, "TotalEnergies", "TotalEnergies Berlin", 1.1, True)
    assert (out["street"], out["place"], out["count"], out["level"]) == ("Margarete-Sommer-Str. 2", "Berlin", 3, "cheap")
    assert [(s["price"], s["level"]) for s in out["_stations"]] == [(2.059, "cheap"), (2.079, "normal"), (2.109, "expensive")]
    assert out["_stations"][2]["brand"] == "Freie Tankstelle" and out["_stations"][2]["color"] == fuel.COLORS["expensive"]
    assert level_of(1.5, 1.5, 1.5) == "cheap"


def test_errors():
    with pytest.raises(ValueError, match="apikey nicht angegeben"):
        summarize({"status": "error", "ok": False, "message": "apikey nicht angegeben, falsch, oder im falschen Format"})
    with pytest.raises(ValueError, match="no open station"):
        summarize({**PAYLOAD, "stations": PAYLOAD["stations"][3:]})
    with pytest.raises(ValueError):
        summarize(None)


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return PAYLOAD

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    with pytest.raises(ValueError, match="no Tankerk"):
        asyncio.run(SERVICE_TYPES["fuel"](id="fuel").fetch())
    svc = SERVICE_TYPES["fuel"](id="fuel", tankerkoenig_key="00000000-0000-0000-0000-000000000002",
                                latitude=52.521, longitude=13.438, search_radius=1.5, fuel="diesel")
    assert svc.interval == 600 and "0000" not in svc.model_dump_json()  # the key stays masked
    assert asyncio.run(svc.fetch())["price"] == 2.059
    assert calls == [("https://creativecommons.tankerkoenig.de/json/list.php?lat=52.521&lng=13.438&rad=1.5"
                     "&sort=price&type=diesel&apikey=00000000-0000-0000-0000-000000000002")]
    with pytest.raises(ValueError):
        SERVICE_TYPES["fuel"](id="fuel", fuel="lpg")


def test_templates_render(app):
    demo = json.loads((Path(fuel.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("fuel/")}
            assert set(tpls) == {"fuel/fuel"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["fuel/fuel"]["name"] == "Spritpreis"
