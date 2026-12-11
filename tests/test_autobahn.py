import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import autobahn
from dotstage.mods_builtin.autobahn import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# answers of verkehr.autobahn.de/o/autobahn/A3/services/warning and .../closure, without geometry
SLOW = {
    "identifier": "INRIX--vi-avl.2026-12-11_10-51-00-000_015.de0", "icon": "101", "isBlocked": "false", "future": False,
    "display_type": "WARNING", "subtitle": " Nürnberg -> Passau", "title": "A3 | Rosenhof - Kirchroth",
    "startTimestamp": "2026-12-11T10:51:00Z", "delayTimeValue": "11", "abnormalTrafficType": "SLOW_TRAFFIC",
    "description": ["Beginn: 11.12.26 um 11:51 Uhr", "", "Angespannte Verkehrslage, seit 11.12.2026, 10:51",
                    "A3: Nürnberg -> Passau, zwischen 8.8 km hinter AS Rosenhof und 5.9 km vor AS Kirchroth", "",
                    "Ereignismeldung:", "- Stockender Verkehr", "- Reisezeitverlust: 11 Minuten (zunehmend)"],
    "routeRecommendation": [], "footer": [], "lorryParkingFeatureIcons": [], "source": "inrix"}
JAM = {
    "identifier": "INRIX--vi-avl.2026-12-11_07-17-00-000_008.de0", "icon": "101", "isBlocked": "false", "future": False,
    "display_type": "WARNING", "subtitle": " Nürnberg -> Würzburg", "title": "A3 | Feuerbach - Kitzingen/Schwarzach",
    "startTimestamp": "2026-12-11T07:17:00Z", "delayTimeValue": "60", "abnormalTrafficType": "QUEUING_TRAFFIC",
    "description": ["Beginn: 11.12.26 um 08:17 Uhr", "", "Angespannte Verkehrslage, seit 11.12.2026, 07:17",
                    "A3: Nürnberg -> Würzburg, zwischen 1.7 km hinter Feuerbach und 0.6 km vor AS Kitzingen/Schwarzach",
                    "", "Ereignismeldung:", "- Im Stillstand", "- Reisezeitverlust: 60 Minuten (abnehmend)"],
    "routeRecommendation": [], "footer": [], "lorryParkingFeatureIcons": [], "source": "inrix"}
DAMAGE = {
    "identifier": "NLW_2026_002954--vi-hind.2026-12-11_10-42-01-042.de0", "icon": "101", "isBlocked": "false",
    "future": False, "display_type": "WARNING", "subtitle": " Köln -> Frankfurt", "title": "A3 | Limburg-Süd - Idstein",
    "startTimestamp": "2026-09-09T14:43:00+02:00",
    "description": ["Beginn: 09.09.26 um 14:43 Uhr", "", "Ereignismeldung:", "- Fahrbahnschäden", "",
                    "A3: Köln -> Frankfurt, zwischen 1.0 km hinter AS Limburg-Süd und 9.6 km vor AS Idstein", " ",
                    "Ereignisnummer: NLW_2026_002954"],
    "routeRecommendation": [], "footer": [], "lorryParkingFeatureIcons": [], "source": "eva"}
CLOSED = {
    "identifier": "2023-001968--vi-fbm.2025-10-29_00-00-00-000.devi-zus.2022-12-03_00-00-00-000.f_001.de161",
    "icon": "448", "isBlocked": "false", "future": False, "display_type": "CLOSURE_ENTRY_EXIT",
    "subtitle": " Oberhausen -> Köln", "title": "A3 - Umbau AK Kaiserberg", "startTimestamp": "2025-10-29T00:00:00+01:00",
    "description": ["Zeitraum dieser Bauphase:", "Beginn: 29.10.25 um 00:00 Uhr", "Ende: 01.01.27 um 00:00 Uhr"],
    "routeRecommendation": [], "footer": [], "lorryParkingFeatureIcons": []}
PLANNED = {**CLOSED, "identifier": "2026-062958--vi-fbm.de1", "future": True, "subtitle": " Frankfurt -> Würzburg",
           "title": "A3 | Frankfurt am Main-Süd - Offenbach"}
A3 = ({"warning": [SLOW, DAMAGE, JAM]}, {"closure": [CLOSED, PLANNED]})


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["autobahn"].loaded, app.mods.mods["autobahn"].error
    return app


def test_summarize():
    out = summarize({"A3": A3, "A5": ({"warning": []}, {"closure": []})})
    assert (out["count"], out["jams"], out["closures"], out["delay"]) == (3, 2, 1, 60)
    assert (out["road"], out["location"], out["direction"], out["event"]) == \
        ("A3", "Feuerbach - Kitzingen/Schwarzach", "Nürnberg -> Würzburg", "Im Stillstand")
    assert out["text"] == "A3 Feuerbach - Kitzingen/Schwarzach (Nürnberg -> Würzburg): Im Stillstand, +60 min"
    assert [i["delay"] for i in out["_items"]] == [60, 11, 0]
    assert out["ticker"].endswith("  +++  A3 Limburg-Süd - Idstein (Köln -> Frankfurt): Fahrbahnschäden")


def test_filter_and_empty():
    out = summarize({"A3": A3}, "frankfurt")  # direction "Köln -> Frankfurt"; the closure there is planned
    assert (out["count"], out["jams"], out["closures"], out["delay"]) == (1, 0, 0, 0)
    assert out["event"] == "Fahrbahnschäden"
    # the same message on two queried roads counts once; no warnings: the first road, empty texts
    assert summarize({"A3": A3, "A45": A3})["count"] == 3
    empty = summarize({"A5": ({"warning": []}, {"closure": []})})
    assert (empty["road"], empty["count"], empty["text"], empty["ticker"]) == ("A5", 0, "", "")


def test_roads_are_checked(app):
    svc = SERVICE_TYPES["autobahn"](id="autobahn", roads=[" a3 ", "A64a", ""])
    assert svc.roads == ["A3", "A64a"]
    with pytest.raises(ValidationError):
        SERVICE_TYPES["autobahn"](id="autobahn", roads=["A3/../x"])


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        if url.endswith("/warning"):
            return A3[0] if "/A3/" in url else {"warning": []}
        return A3[1] if "/A3/" in url else {"closure": []}

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["autobahn"](id="autobahn", roads=["A5", "A3"]).fetch())
    assert calls == [f"https://verkehr.autobahn.de/o/autobahn/{r}/services/{k}"
                     for r in ("A5", "A3") for k in ("warning", "closure")]
    assert out["count"] == 3 and out["road"] == "A3"
    with pytest.raises(ValueError, match="at least one"):
        asyncio.run(SERVICE_TYPES["autobahn"](id="autobahn", roads=[]).fetch())


def test_templates_render(app):
    demo = json.loads((Path(autobahn.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("autobahn/")}
            assert set(tpls) == {"autobahn/traffic"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
