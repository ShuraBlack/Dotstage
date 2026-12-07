import asyncio
import datetime as dt
import io
import json
import time
import urllib.error
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import pegel
from dotstage.mods_builtin.pegel import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# trimmed answers of PEGELONLINE /stations/DRESDEN.json and /stations/DRESDEN/W/measurements.json?start=P1D
STATION = {"uuid": "70272185-b2b3-4178-96b8-43bea330dcae", "number": "501060", "shortname": "DRESDEN",
           "longname": "DRESDEN", "km": 55.63, "agency": "STANDORT DRESDEN", "longitude": 13.738832,
           "latitude": 51.05446, "water": {"shortname": "ELBE", "longname": "ELBE"}}
NOW = dt.datetime.fromisoformat("2026-12-06T19:05:00+01:00").timestamp()


def series(values, end="2026-12-06T19:00:00+01:00"):
    last, n = dt.datetime.fromisoformat(end), len(values)
    return [{"timestamp": (last - dt.timedelta(minutes=15 * (n - 1 - i))).isoformat(), "value": v}
            for i, v in enumerate(values)]


def local(iso: str, fmt: str) -> str:
    return dt.datetime.fromtimestamp(dt.datetime.fromisoformat(iso).timestamp()).strftime(fmt)


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["pegel"].loaded, app.mods.mods["pegel"].error
    return app


def test_summarize():
    out = summarize(STATION, series([70.0, 70.0, 71.0, 71.0, 71.0, 72.0, 73.0, 74.0]), NOW)
    # the value an hour before the last one is 71 -> +3 cm
    assert out == {"station": "DRESDEN", "water": "ELBE", "level": 74.0, "change": 3.0, "trend": "rising",
                   "trend_text": "rising", "time": local("2026-12-06T19:00:00+01:00", "%H:%M"),
                   "_history": [70.0, 70.0, 71.0, 71.0, 71.0, 72.0, 73.0, 74.0]}
    de = summarize(STATION, series([80.0, 79.0, 77.0, 76.0, 75.0]), NOW, "de")
    assert (de["trend"], de["trend_text"], de["change"]) == ("falling", "fallend", -5.0)
    flat = summarize(STATION, series([71.0, 72.0, 71.0, 72.0, 72.0]), NOW)
    assert (flat["trend"], flat["change"]) == ("steady", 1.0)
    # entries without a number or time are skipped; stale data shows the date
    old = summarize({}, [{"timestamp": "2026-12-05T08:15:00+01:00", "value": 12.0}, {"timestamp": "x", "value": 3},
                         {"timestamp": "2026-12-05T08:30:00+01:00", "value": None}], NOW)
    assert (old["level"], old["trend"], old["station"], old["water"]) == (12.0, "steady", "", "")
    assert old["time"] == local("2026-12-05T08:15:00+01:00", "%d.%m. %H:%M")
    with pytest.raises(ValueError, match="no water level"):
        summarize(STATION, [], NOW)


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        if "NOPE" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO())
        return series([70.0, 71.0]) if "/W/" in url else STATION

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: NOW)
    out = asyncio.run(SERVICE_TYPES["pegel"](id="pegel", station="Köln").fetch())
    base = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations/K%C3%B6ln"
    assert calls == [f"{base}.json", f"{base}/W/measurements.json?start=P1D"] and out["level"] == 71.0
    with pytest.raises(ValueError, match="no gauge 'NOPE'"):
        asyncio.run(SERVICE_TYPES["pegel"](id="p", station="NOPE").fetch())


def test_templates_render(app):
    demo = json.loads((Path(pegel.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("pegel/")}
            assert set(tpls) == {"pegel/level"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["pegel/level"]["name"] == "Wasserstand"
