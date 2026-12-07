import asyncio
import datetime as dt
import json
import time
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import energy
from dotstage.mods_builtin.energy import level_of, summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

START = dt.datetime(2026, 12, 5, 13).timestamp()  # local time, like the published hours
# EUR/MWh from 13:00 on; the cheapest hour is 03:00 (index 14)
PRICES = [248.05, 272.4, 303.11, 324.07, 310.0, 280.0, 226.0, 184.0, 151.0, 127.0, 102.0, 91.0,
          84.0, 80.5, 79.0, 82.0, 96.0, 138.0, 175.0, 162.0, 129.0, 104.0, 98.0, 106.0]
PAYLOAD = {"object": "list", "url": "/de/v1/marketdata", "data": [
    {"start_timestamp": int((START + i * 3600) * 1000), "end_timestamp": int((START + (i + 1) * 3600) * 1000),
     "marketprice": p, "unit": "Eur/MWh"} for i, p in enumerate(PRICES)]}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["energy"].loaded, app.mods.mods["energy"].error
    return app


def test_level():
    assert [level_of(p, 0, 30) for p in (0, 10, 11, 19, 20, 30)] == \
        ["cheap", "cheap", "normal", "normal", "expensive", "expensive"]
    assert level_of(5, 5, 5) == "cheap"  # flat day


def test_summarize():
    out = summarize(PAYLOAD, START + 1800)  # 13:30
    assert (out["now"], out["min"], out["max"]) == (24.8, 7.9, 32.41)
    assert out["cheapest_at"] == "03:00" and out["level"] == "expensive" and out["color"] == energy.COLORS["expensive"]
    assert len(out["_hours"]) == 24 and out["_hours"][0] == {"hour": "13", "price": 24.8}
    # an hour later the 13:00 slot is gone; surcharge and VAT give the end price
    out = summarize(PAYLOAD, START + 3600 + 60, surcharge=20, vat=19)
    assert out["_hours"][0]["hour"] == "14" and out["now"] == round((27.24 + 20) * 1.19, 2)
    assert out["min"] == round((7.9 + 20) * 1.19, 2)


def test_quarter_hours_are_averaged():
    q = {"data": [{"start_timestamp": int((START + i * 900) * 1000), "marketprice": p}
                  for i, p in enumerate([100, 200, 300, 400, 40, 40, 40, 40])]}
    out = summarize(q, START)
    assert [h["price"] for h in out["_hours"]] == [25.0, 4.0] and out["level"] == "expensive"
    with pytest.raises(ValueError):
        summarize({"data": []}, START)


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return PAYLOAD

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: START + 600)
    svc = SERVICE_TYPES["energy"](id="energy", country="at", vat=20)
    assert svc.interval == 900
    out = asyncio.run(svc.fetch())
    assert calls == ["https://api.awattar.at/v1/marketdata"]
    assert out["now"] == round(24.805 * 1.2, 2)
    with pytest.raises(ValueError):
        SERVICE_TYPES["energy"](id="energy", country="fr")


def test_templates_render(app):
    demo = json.loads((Path(energy.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("energy/")}
            assert set(tpls) == {"energy/energy"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["energy/energy"]["name"] == "Strompreis"
