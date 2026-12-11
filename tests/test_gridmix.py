import asyncio
import datetime as dt
import json
import urllib.error
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import gridmix
from dotstage.mods_builtin.gridmix import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

START = dt.datetime(2026, 12, 11, 11).timestamp()  # local time; the API starts at midnight
TIMES = [int(START + i * 900) for i in range(12)]
# answers of api.energy-charts.info, cut to 11:00-13:45
SIGNAL = {"unix_seconds": TIMES,
          "share": [63.2, 63.8, 64.4, 64.6, 65.2, 66.1, 67.0, 67.7, 69.3, 70.2, 71.1, 71.7],
          "signal": [1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2], "substitute": False, "deprecated": False}
REN = {"unix_seconds": TIMES,
       "ren_share": [62.9, 63.5, 64.1, 64.4, 65.0, 66.0, 66.8, 67.5, 69.0, 70.1, 71.0, 71.5],
       "solar_share": [14.6, 14.2, 13.5, 12.4, 10.9, 8.8, 6.1, 3.2],  # ends at sunset
       "wind_onshore_share": [40.0, 40.1, 41.2, 42.4, 44.0, 46.2, 49.0, 52.3, 54.8, 56.0, 57.1, 58.0],
       "wind_offshore_share": [8.5, 8.6, 8.8, 9.0, 9.2, 9.4, 9.6, 9.8, 10.0, 10.1, 10.2, 10.3],
       "substitute": False, "deprecated": False}
CO2 = {"unix_seconds": TIMES,
       "co2eq": [336.9, 334.8] + [None] * 10,
       "co2eq_forecast": [None, None, 337.5, 335.4, 333.6, 332.2, 335.7, 335.6, 330.1, 327.4, 322.0, 318.3],
       "deprecated": False}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["gridmix"].loaded, app.mods.mods["gridmix"].error
    return app


def test_summarize():
    out = summarize(SIGNAL, REN, CO2, START + 1000)  # 11:16
    assert (out["share"], out["signal"], out["level"], out["color"]) == (64, 1, "yellow", gridmix.COLORS["yellow"])
    assert (out["best_hour"], out["best_share"]) == ("13:00", 71)
    assert out["_hours"] == [{"hour": "11", "share": 64.0}, {"hour": "12", "share": 66.5},
                             {"hour": "13", "share": 70.6}]
    assert (out["solar"], out["wind"], out["co2"]) == (14, 49, 335)
    # 13:30: green, the 11:00 hour is gone, no solar value after sunset, CO2 from the forecast
    out = summarize(SIGNAL, REN, CO2, START + 9100)
    assert (out["level"], out["share"], len(out["_hours"])) == ("green", 71, 1)
    assert (out["solar"], out["wind"], out["co2"]) == (0, 67, 322)


def test_missing_values():
    red = {**SIGNAL, "signal": [-1] * 12}  # grid congestion is red too
    out = summarize(red, {}, None, START)
    assert out["level"] == "red" and not {"solar", "wind", "co2"} & set(out)
    with pytest.raises(ValueError, match="no renewable share"):
        summarize(SIGNAL, REN, CO2, START - 1)
    with pytest.raises(ValueError):
        summarize({"detail": "Not Found"}, REN, CO2, START)


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        if "co2eq" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return SIGNAL if "/signal" in url else REN

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(gridmix.time, "time", lambda: START + 1000)
    out = asyncio.run(SERVICE_TYPES["gridmix"](id="gridmix").fetch())
    assert sorted(calls) == ["https://api.energy-charts.info/co2eq?country=de",
                             "https://api.energy-charts.info/ren_share_forecast?country=de",
                             "https://api.energy-charts.info/signal?country=de"]
    assert out["share"] == 64 and out["wind"] == 49 and "co2" not in out


def test_templates_render(app):
    demo = json.loads((Path(gridmix.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("gridmix/")}
            assert set(tpls) == {"gridmix/gridmix"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
