import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import launches
from dotstage.mods_builtin.launches import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def row(name, net, status, lsp, mission, pad, location):
    return {"id": "x", "url": "https://ll.thespacedevs.com/2.2.0/launch/x/", "slug": "x", "name": name,
            "status": {"id": 1, "name": "Go for Launch", "abbrev": status, "description": "..."},
            "last_updated": "2026-12-10T21:02:11Z", "net": net,
            "net_precision": {"id": 1, "name": "Minute", "abbrev": "MIN"}, "window_end": net, "window_start": net,
            "lsp_name": lsp, "mission": mission, "mission_type": "Government/Top Secret", "pad": pad,
            "location": location, "landing": None, "landing_success": None, "launcher": None, "orbit": None,
            "image": None, "infographic": None, "type": "list"}


# trimmed answer of ll.thespacedevs.com/2.2.0/launch/upcoming/?mode=list (December 2026)
ANSWER = {"count": 474, "next": "https://ll.thespacedevs.com/2.2.0/launch/upcoming/?limit=3&offset=3",
          "previous": None, "results": [
              row("Falcon 9 Block 5 | NROL-53", "2026-12-11T14:00:00Z", "Go", "SpaceX", "NROL-53",
                  "Space Launch Complex 4E", "Vandenberg SFB, CA, USA"),
              row("Electron | BlackSky Gen-3 6", "2026-12-12T12:45:00Z", "TBC", "Rocket Lab", "BlackSky Gen-3 6",
                  "Unknown Pad", "Rocket Lab Launch Complex 1, Mahia Peninsula, New Zealand"),
              {"name": "broken", "net": None}]}
NOW = dt.datetime(2026, 12, 11, 11, 45, tzinfo=dt.UTC).timestamp()


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["launches"].loaded, app.mods.mods["launches"].error
    return app


def test_summarize():
    out = summarize(ANSWER, NOW, "de")
    net = dt.datetime.fromisoformat("2026-12-11T14:00:00+00:00").timestamp()
    assert (out["rocket"], out["mission"], out["provider"], out["pad"], out["status"]) == (
        "Falcon 9 Block 5", "NROL-53", "SpaceX", "Space Launch Complex 4E", "Go")
    assert out["net_ts"] == net and out["countdown"] == "in 2h 15m" and out["count"] == 2
    assert out["net"] == "Fr " + dt.datetime.fromtimestamp(net).strftime("%d.%m. %H:%M")
    assert out["_launches"][1]["rocket"] == "Electron" and out["_launches"][1]["countdown"] == "Morgen"
    empty = summarize({"detail": "Request was throttled."}, NOW)
    assert empty["count"] == 0 and empty["net_ts"] == "" and empty["_launches"] == []


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return ANSWER

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["launches"](id="launches", max_launches=3).fetch())
    assert calls == ["https://ll.thespacedevs.com/2.2.0/launch/upcoming/?mode=list&hide_recent_previous=true&limit=3"]
    assert out["rocket"] == "Falcon 9 Block 5"


def test_templates_render(app):
    demo = json.loads((Path(launches.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("launches/")}
            assert set(tpls) == {"launches/next-launch"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
