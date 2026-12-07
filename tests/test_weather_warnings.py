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
from dotstage.mods_builtin import weather_warnings
from dotstage.mods_builtin.weather_warnings import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def alert(event_en, event_de, severity, onset, expires, **extra):
    """Shaped like Bright Sky /alerts (descriptions shortened)."""
    return {
        "id": 1, "effective": onset, "onset": onset, "expires": expires, "category": "met",
        "response_type": "prepare", "urgency": "immediate", "severity": severity, "certainty": "likely",
        "event_en": event_en, "event_de": event_de,
        "headline_en": f"Official WARNING of {event_en.upper()}", "headline_de": f"Amtliche WARNUNG vor {event_de}",
        "description_en": "There is a risk of frost (level 1 of 2).\nMinimum temperature: 0 - -4 °C",
        "description_de": "Es tritt leichter Frost zwischen 0 °C und -4 °C auf.", "status": "actual", **extra,
    }


PAYLOAD = {
    "alerts": [
        alert("frost", "FROST", "minor", "2026-12-05T11:00:00+00:00", "2026-12-06T11:00:00+00:00"),
        alert("storm gusts", "STURMBÖEN", "moderate", "2026-12-05T15:00:00+00:00", "2026-12-05T21:00:00+00:00"),
        alert("icy surfaces", "GLÄTTE", "minor", "2026-12-05T15:00:00+00:00", "2026-12-06T09:00:00+00:00"),
        alert("frost", "FROST", "minor", "2026-12-05T10:00:00+00:00", "2026-12-05T11:00:00+00:00"),  # expired
        alert("test", "TEST", "extreme", "2026-12-05T10:00:00+00:00", None, status="test"),
    ],
    "location": {"warn_cell_id": 711000101, "name": "Berl. - Mitte", "name_short": "B.-Mitte", "district": "Berlin"},
}
NOW = dt.datetime.fromisoformat("2026-12-05T18:00:00+00:00").timestamp()


def local(iso: str, fmt: str) -> str:
    return dt.datetime.fromtimestamp(dt.datetime.fromisoformat(iso).timestamp()).strftime(fmt)


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["weather_warnings"].loaded, app.mods.mods["weather_warnings"].error
    return app


def test_summarize():
    out = summarize(PAYLOAD, NOW)
    assert (out["active"], out["count"], out["severity"], out["level"]) == (True, 3, "moderate", 2)
    assert (out["event"], out["headline"]) == ("STORM GUSTS", "Official WARNING of STORM GUSTS")
    assert out["color"] == weather_warnings.COLORS[2] and out["location"] == "Berl. - Mitte"
    assert out["description"] == "There is a risk of frost (level 1 of 2). Minimum temperature: 0 - -4 °C"
    assert out["until"] == local("2026-12-05T21:00:00+00:00", "%H:%M")
    # same level: the earlier onset first
    assert [a["event"] for a in out["_alerts"]] == ["STORM GUSTS", "FROST", "ICY SURFACES"]
    assert "description" not in out["_alerts"][0]
    de = summarize(PAYLOAD, NOW, "de")
    assert (de["event"], de["headline"]) == ("STURMBÖEN", "Amtliche WARNUNG vor STURMBÖEN")
    assert de["_alerts"][1]["until"] == local("2026-12-06T11:00:00+00:00", "%d.%m. %H:%M")


def test_no_warnings():
    out = summarize({"alerts": [], "location": None}, NOW, "de")
    assert (out["active"], out["count"], out["severity"], out["level"], out["event"]) == (False, 0, "", 0, "KEINE WARNUNG")
    assert out["color"] == weather_warnings.COLORS[0] and out["_alerts"] == [] and out["location"] == ""


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        if "lat=48.85" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO())
        return PAYLOAD

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: NOW)
    out = asyncio.run(SERVICE_TYPES["weather_warnings"](id="weather_warnings").fetch())
    assert calls == ["https://api.brightsky.dev/alerts?lat=52.52&lon=13.41"] and out["active"]
    with pytest.raises(ValueError, match="Germany only"):
        asyncio.run(SERVICE_TYPES["weather_warnings"](id="w", latitude=48.85, longitude=2.35).fetch())


def test_templates_render(app):
    demo = json.loads((Path(weather_warnings.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("weather_warnings/")}
            assert set(tpls) == {"weather_warnings/warning"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["weather_warnings/warning"]["name"] == "Wetterwarnung"
