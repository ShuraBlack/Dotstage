import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import f1
from dotstage.mods_builtin.f1 import next_race, podium, standings
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# trimmed answers of api.jolpi.ca (December 2026)
NEXT = {"MRData": {"RaceTable": {"season": "2026", "round": "23", "Races": [{
    "season": "2026", "round": "23", "raceName": "Abu Dhabi Grand Prix",
    "Circuit": {"circuitId": "yas_marina", "circuitName": "Yas Marina Circuit",
                "Location": {"lat": "24.4672", "long": "54.6031", "locality": "Abu Dhabi", "country": "UAE"}},
    "date": "2026-12-06", "time": "13:00:00Z",
    "FirstPractice": {"date": "2026-12-04", "time": "09:30:00Z"},
    "Qualifying": {"date": "2026-12-05", "time": "14:00:00Z"}}]}}}
SEASON_OVER = {"MRData": {"RaceTable": {"season": "2026", "Races": []}}}


def result(pos, code, family, team, time):
    return {"position": str(pos), "points": "25", "Driver": {"code": code, "givenName": "X", "familyName": family},
            "Constructor": {"name": team}, "status": "Finished", **({"Time": {"time": time}} if time else {})}


LAST = {"MRData": {"RaceTable": {"Races": [{"raceName": "Qatar Grand Prix", "Results": [
    result(1, "ANT", "Antonelli", "Mercedes", "1:23:58.209"), result(2, "RUS", "Russell", "Mercedes", "+31.476"),
    result(3, "PIA", "Piastri", "McLaren", None)]}]}}}
STANDINGS = {"MRData": {"StandingsTable": {"StandingsLists": [{"DriverStandings": [
    {"position": "1", "points": "427", "wins": "10", "Driver": {"code": "ANT", "familyName": "Antonelli"},
     "Constructors": [{"name": "Mercedes"}]},
    {"position": "2", "points": "316", "wins": "4", "Driver": {"familyName": "Verstappen"},
     "Constructors": [{"name": "Red Bull"}]}]}]}}}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["f1"].loaded, app.mods.mods["f1"].error
    return app


def test_next_race():
    out = next_race(NEXT, "de")
    race_ts = dt.datetime.fromisoformat("2026-12-06T13:00:00+00:00").timestamp()
    assert (out["race"], out["race_short"], out["round"], out["country"]) == (
        "Abu Dhabi Grand Prix", "Abu Dhabi GP", "23", "UAE")
    assert out["race_ts"] == race_ts
    assert out["race_time"] == "So " + dt.datetime.fromtimestamp(race_ts).strftime("%d.%m. %H:%M")
    assert out["quali_time"].startswith("Sa ") and len(out["quali_time"]) == len("Sa 15:00")
    over = next_race(SEASON_OVER)
    assert over["race"] == "" and over["race_ts"] == "" and over["race_time"] == ""


def test_podium_and_standings():
    out = podium(LAST)
    assert (out["last_race"], out["p1"], out["p2"], out["p3"]) == ("Qatar Grand Prix", "ANT", "RUS", "PIA")
    assert out["_podium"][0] == {"pos": 1, "code": "ANT", "name": "Antonelli", "team": "Mercedes", "time": "1:23:58.209"}
    assert out["_podium"][2]["time"] == "Finished"
    assert podium(SEASON_OVER)["p1"] == ""
    out = standings(STANDINGS)
    assert (out["leader"], out["leader_points"]) == ("ANT", "427")
    assert out["_standings"][1] == {"pos": 2, "code": "VER", "name": "Verstappen", "team": "Red Bull",
                                    "points": "316", "wins": "4"}  # no code: from the name
    assert standings({})["_standings"] == []


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return NEXT if "next" in url else LAST if "results" in url else STANDINGS

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["f1"](id="f1", top=5).fetch())
    assert sorted(calls) == sorted([f"{f1.URL}/next.json", f"{f1.URL}/last/results.json?limit=3",
                                    f"{f1.URL}/driverStandings.json?limit=5"])
    assert out["race_short"] == "Abu Dhabi GP" and out["p1"] == "ANT" and out["leader"] == "ANT"
    with pytest.raises(ValueError):
        SERVICE_TYPES["f1"](id="f1", top=0)


def test_templates_render(app):
    demo = json.loads((Path(f1.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("f1/")}
            assert set(tpls) == {"f1/next-race", "f1/standings"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["f1/standings"]["name"] == "Fahrerwertung"
