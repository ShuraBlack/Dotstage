import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import spaceweather
from dotstage.mods_builtin.spaceweather import scale, summarize, threshold_for
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# trimmed answer of services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json (December 2026)
ROWS = [
    {"time_tag": "2026-12-11T03:00:00", "kp": 2.00, "observed": "observed", "noaa_scale": None},
    {"time_tag": "2026-12-11T06:00:00", "kp": 0.67, "observed": "observed", "noaa_scale": None},
    {"time_tag": "2026-12-11T09:00:00", "kp": 4.67, "observed": "estimated", "noaa_scale": "G1"},
    {"time_tag": "2026-12-11T12:00:00", "kp": 5.33, "observed": "estimated", "noaa_scale": "G1"},
    {"time_tag": "2026-12-12T00:00:00", "kp": 6.67, "observed": "predicted", "noaa_scale": "G3"},
    {"time_tag": "2026-12-12T09:00:00", "kp": 3.00, "observed": "predicted", "noaa_scale": None},
    {"time_tag": "2026-12-13T09:00:00", "kp": 8.67, "observed": "predicted", "noaa_scale": "G4"},
]
NOW = dt.datetime(2026, 12, 11, 10, 30, tzinfo=dt.UTC).timestamp()


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["spaceweather"].loaded, app.mods.mods["spaceweather"].error
    return app


def test_threshold_and_scale():
    assert threshold_for(52.52) == 6.3 and threshold_for(48.14) == 7.2 and threshold_for(-52.52) == 6.3
    assert threshold_for(0) == 9 and threshold_for(85) == 1
    assert [scale(k) for k in (4.33, 4.67, 6.0, 7.33, 9.0)] == ["", "G1", "G2", "G3", "G5"]


def test_summarize():
    # 10:30 lies in the 09:00 slot; the 24 hours ahead reach 6.67, the 8.67 two days later not
    out = summarize(ROWS, NOW, 6.3)
    assert out == {"kp": 4.7, "kp_max": 6.7, "level": "storm G1", "storm": "G3", "threshold": 6.3,
                   "aurora_likely": True}
    assert not summarize(ROWS, NOW, 7.2)["aurora_likely"]
    quiet = summarize(ROWS[:2], NOW, 6.3, "de")
    assert (quiet["kp"], quiet["level"], quiet["storm"], quiet["aurora_likely"]) == (0.7, "ruhig", "", False)
    with pytest.raises(ValueError, match="no Kp"):
        summarize({"error": "down"}, NOW, 6)


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return ROWS

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(spaceweather.time, "time", lambda: NOW)
    out = asyncio.run(SERVICE_TYPES["spaceweather"](id="spaceweather").fetch())  # Berlin from the settings
    assert calls == [spaceweather.URL] and out["threshold"] == 6.3 and out["aurora_likely"]
    assert asyncio.run(SERVICE_TYPES["spaceweather"](id="sw", threshold=8).fetch())["threshold"] == 8


def test_templates_render(app):
    demo = json.loads((Path(spaceweather.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("spaceweather/")}
            assert set(tpls) == {"spaceweather/aurora-alert"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
