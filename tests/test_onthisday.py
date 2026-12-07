import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import onthisday
from dotstage.mods_builtin.onthisday import events
from dotstage.services import SERVICE_TYPES

# trimmed from de.wikipedia.org/api/rest_v1/feed/onthisday/selected/12/06 (each event also has "pages")
FEED = {"selected": [
    {"text": "João Goulart, Präsident Brasiliens, stirbt.", "pages": [{"title": "João_Goulart"}], "year": 1976},
    {"text": "In London wird der Anglo-Irische Vertrag zur Beendigung des Irischen Unabhängig\xadkeits"
             "kriegs   unterzeichnet.", "pages": [], "year": 1921},
    {"text": "", "year": 1900},
    {"text": "No year"},
]}


def test_events():
    out = events(FEED, dt.date(2026, 12, 6))
    assert out == [
        {"year": 1976, "text": "João Goulart, Präsident Brasiliens, stirbt.", "years_ago": 50},
        {"year": 1921, "text": "In London wird der Anglo-Irische Vertrag zur Beendigung des Irischen "
                               "Unabhängigkeitskriegs unterzeichnet.", "years_ago": 105}]
    assert events({}, dt.date(2026, 12, 6)) == events(None, dt.date(2026, 12, 6)) == []


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["onthisday"].loaded, app.mods.mods["onthisday"].error
    return app


def _today(monkeypatch, day):
    class FakeDate(dt.date):
        @classmethod
        def today(cls):
            return cls(*day)

    monkeypatch.setattr(onthisday.dt, "date", FakeDate)


def test_fetch_rotates_and_caches(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return FEED

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    _today(monkeypatch, (2026, 12, 6))
    svc = SERVICE_TYPES["onthisday"](id="onthisday", lang="de")
    picks = [asyncio.run(svc.fetch()) for _ in range(3)]
    assert [p["year"] for p in picks] == [1976, 1921, 1976]
    assert picks[1]["years_ago"] == 105 and picks[0]["count"] == 2 and len(picks[0]["_items"]) == 2
    assert calls == [("https://de.wikipedia.org/api/rest_v1/feed/onthisday/selected/12/06",
                      {"User-Agent": "Dotstage (github.com/ShuraBlack/Dotstage)"})]

    svc.lang = "en"
    asyncio.run(svc.fetch())
    _today(monkeypatch, (2027, 1, 2))
    asyncio.run(svc.fetch())
    assert [u for u, _ in calls[1:]] == ["https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/12/06",
                                         "https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/01/02"]


def test_fetch_empty(app, monkeypatch):
    async def fake_get_json(url, headers=None, timeout=10):
        return {"selected": []}

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["onthisday"](id="onthisday").fetch())
    assert (out["year"], out["text"], out["count"], out["_items"]) == ("", "", 0, [])


def test_templates_render(app):
    data = json.loads((Path(onthisday.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    ctx = app.ctx
    ctx.data.update(data)
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("onthisday/")}
            assert set(tpls) == {"onthisday/onthisday"}
            scene = app.scenes.parse_dict(tpls["onthisday/onthisday"])
            scene.tick(0, ctx, size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["onthisday/onthisday"]["name"] == "An diesem Tag"
