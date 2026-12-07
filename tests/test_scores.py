import asyncio
import datetime as dt
import json
import time
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import scores
from dotstage.mods_builtin.scores import summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def event(date, state, home, away, detail="", clock="0:00"):
    """Trimmed ESPN scoreboard event (shape as of December 2026)."""
    side = lambda where, t: {"homeAway": where, "score": t[3], "team": {
        "abbreviation": t[0], "shortDisplayName": t[1], "displayName": t[2], "color": "ce0e2d"}}
    return {"date": date, "name": f"{away[2]} at {home[2]}",
            "status": {"clock": 0.0, "displayClock": clock, "period": 2,
                       "type": {"state": state, "completed": state == "post", "shortDetail": detail}},
            "competitions": [{"competitors": [side("home", home), side("away", away)]}]}


EVE, FUL = ("EVE", "Everton", "Everton", "2"), ("FUL", "Fulham", "Fulham", "2")
TOT, ARS = ("TOT", "Spurs", "Tottenham Hotspur", "1"), ("ARS", "Arsenal", "Arsenal", "1")
CHE, LIV = ("CHE", "Chelsea", "Chelsea", "0"), ("LIV", "Liverpool", "Liverpool", "0")
BOARD = {"leagues": [{"abbreviation": "Premier League"}], "events": [
    event("2026-12-06T16:30Z", "in", TOT, ARS, "82'", "82'"),
    event("2026-12-06T14:00Z", "post", EVE, FUL, "FT", "90'+4'"),
    event("2026-12-06T19:00Z", "pre", CHE, LIV, "12/6 - 2:00 PM EST"),
]}


def ts(iso):
    return dt.datetime.fromisoformat(iso).timestamp()


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["scores"].loaded, app.mods.mods["scores"].error
    return app


def test_live_game_first():
    out = summarize(BOARD, ts("2026-12-06T17:50:00+00:00"))
    assert {k: out[k] for k in ("home", "away", "home_abbr", "score", "state", "clock", "status", "league")} == {
        "home": "Spurs", "away": "Arsenal", "home_abbr": "TOT", "score": "1:1", "state": "live", "clock": "82'",
        "status": "82'", "league": "Premier League"}
    assert out["color"] == scores.COLORS["live"]
    assert [g["home"] for g in out["_games"]] == ["EVE", "TOT", "CHE"]  # by start time


def test_team_filter():
    now = ts("2026-12-06T17:50:00+00:00")
    out = summarize(BOARD, now, "eve")  # abbreviation
    assert (out["home"], out["state"], out["status"], out["clock"], out["home_score"]) == (
        "Everton", "finished", "FT", "", "2")
    out = summarize(BOARD, now, "Liverpool")  # part of the name
    assert (out["state"], out["score"], out["home_score"]) == ("upcoming", "-:-", "")
    local = dt.datetime.fromtimestamp(ts("2026-12-06T19:00:00+00:00")).strftime("%H:%M")
    assert out["status"] == out["kickoff"] and out["kickoff"].endswith(local)  # local time, not ESPN's EST text
    hot = {"events": [event("2026-12-06T16:30Z", "pre", TOT, ("HOT", "Hot", "Hot Dogs", "0")),
                      event("2026-12-06T18:30Z", "pre", ("SHO", "Shots", "Hotshots", "0"), ARS)]}
    assert summarize(hot, now, "hot")["away_abbr"] == "HOT"  # the exact abbreviation wins over "Tottenham Hotspur"
    with pytest.raises(ValueError, match="LAL"):
        summarize(BOARD, now, "LAL")
    with pytest.raises(ValueError):
        summarize({"events": []}, now)


def test_finished_then_next():
    board = {"events": [BOARD["events"][1], BOARD["events"][2]]}
    assert summarize(board, ts("2026-12-06T18:00:00+00:00"))["home"] == "Everton"  # latest result for a day
    assert summarize(board, ts("2026-12-07T15:00:00+00:00"))["home"] == "Chelsea"  # then the next game


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return BOARD

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: ts("2026-12-06T17:50:00+00:00"))
    out = asyncio.run(SERVICE_TYPES["scores"](id="scores", sport="soccer", competition="eng.1", team="ARS").fetch())
    assert calls == ["https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard"]
    assert out["away"] == "Arsenal"
    with pytest.raises(ValueError):
        SERVICE_TYPES["scores"](id="x", competition="../nba")


def test_templates_render(app):
    demo = json.loads((Path(scores.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("scores/")}
            assert set(tpls) == {"scores/game"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["scores/game"]["name"] == "Spiel"
