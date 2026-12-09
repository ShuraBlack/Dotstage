import asyncio
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import nowcast
from dotstage.mods_builtin.nowcast import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def answer(rain, snowfall=None):
    """Shaped like open-meteo's forecast answer with minutely_15=precipitation,snowfall (trimmed)."""
    return {"latitude": 52.512604, "longitude": 13.419517, "utc_offset_seconds": 3600, "timezone": "Europe/Berlin",
            "minutely_15_units": {"time": "iso8601", "precipitation": "mm", "snowfall": "cm"},
            "minutely_15": {"time": [f"2026-12-06T{19 + i // 4}:{i % 4 * 15:02}" for i in range(len(rain))],
                            "precipitation": rain, "snowfall": snowfall or [0.0] * len(rain)}}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["nowcast"].loaded, app.mods.mods["nowcast"].error
    return app


def test_summarize():
    out = summarize(answer([0.0, 0.0, 0.2, 0.5, 0.8, 0.6, 0.3, 0.0]))
    assert out == {"rain_now": False, "rain_mm": 0.0, "total_mm": 2.4, "minutes": 30, "snow": False,
                   "summary": "Rain in 30 min", "_rain": [0.0, 0.0, 0.2, 0.5, 0.8, 0.6, 0.3, 0.0]}
    out = summarize(answer([0.4, 0.3, 0.1, 0.05, 0.0, 0.0, 0.0, 0.0]), "de")
    assert (out["rain_now"], out["minutes"], out["summary"]) == (True, 45, "Regen hört in 45 min auf")
    assert summarize(answer([0.0] * 8))["summary"] == "Dry for 2 h"
    assert summarize(answer([0.0] * 8), "de")["summary"] == "2 h trocken"
    out = summarize(answer([1.2] * 8))
    assert (out["minutes"], out["summary"], out["total_mm"]) == (None, "Rain for 2 h", 9.6)
    # missing values count as dry
    assert summarize(answer([None, 0.3, 0.0]))["summary"] == "Rain in 15 min"
    # snow: the slot the summary is about decides, not snow elsewhere in the 2 hours
    out = summarize(answer([0.0, 0.0, 0.3, 0.3], [0.0, 0.0, 0.2, 0.0]))
    assert (out["snow"], out["summary"]) == (True, "Snow in 30 min")
    assert summarize(answer([0.4, 0.0], [0.3, 0.0]), "de")["summary"] == "Schnee hört in 15 min auf"
    assert summarize(answer([0.4] * 8, [0.3] * 8))["summary"] == "Snow for 2 h"
    assert summarize(answer([0.4, 0.4, 0.0], [0.0, 0.3, 0.0]))["snow"] is False  # rain now, snow later
    assert summarize(answer([0.0] * 8, [0.0, 0.1] + [0.0] * 6))["snow"] is False  # flakes below WET stay dry
    with pytest.raises(ValueError, match="no 15-minute forecast"):
        summarize({"minutely_15": {"time": [], "precipitation": []}})


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return answer([0.0] * 8)

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["nowcast"](id="nowcast", lang="de").fetch())
    assert calls == [("https://api.open-meteo.com/v1/forecast?latitude=52.52&longitude=13.41"
                      "&minutely_15=precipitation,snowfall&forecast_minutely_15=8&timezone=auto")]
    assert out["summary"] == "2 h trocken" and out["rain_now"] is False


def test_templates_render(app):
    demo = json.loads((Path(nowcast.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("nowcast/")}
            assert set(tpls) == {"nowcast/rain"}
            for tpl in tpls.values():
                frames = []
                for snow in (False, True):
                    scene = app.scenes.parse_dict(tpl)
                    scene.tick(0, Context(data={**demo, "nowcast.snow": snow}), size)
                    assert scene._layer.getbbox()
                    frames.append(scene._layer.tobytes())
                assert frames[0] != frames[1]  # snow swaps the icon
    assert app.templates_for((64, 32), "de")["nowcast/rain"]["name"] == "Regenvorschau"
