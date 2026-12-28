import asyncio
import datetime as dt
import json
import time
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import bundesliga
from dotstage.mods_builtin.bundesliga import season_of, summarize, team_id
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def match(kickoff: str, home: tuple, away: tuple, finished=False, results=(), goals=(), group="12. Spieltag"):
    """Shaped like OpenLigaDB getmatchdata (unused fields left out)."""
    team = lambda t: {"teamId": t[0], "teamName": f"FC {t[1]}", "shortName": t[1]}
    return {
        "matchDateTimeUTC": kickoff, "group": {"groupName": group, "groupOrderID": 12},
        "team1": team(home), "team2": team(away), "matchIsFinished": finished,
        "matchResults": [{"resultName": n, "pointsTeam1": a, "pointsTeam2": b, "resultOrderID": i + 1}
                         for i, (n, a, b) in enumerate(results)],
        "goals": [{"scoreTeam1": a, "scoreTeam2": b, "matchMinute": m} for a, b, m in goals],
    }


BAYERN, PADERBORN, HOFFENHEIM = (40, "Bayern"), (31, "Paderborn"), (175, "Hoffenheim")
MATCHES = [
    match("2026-12-04T19:30:00Z", BAYERN, PADERBORN, True, [("Halbzeit", 1, 0), ("Endergebnis", 1, 0)], [(1, 0, 11)]),
    match("2026-12-13T16:30:00Z", HOFFENHEIM, BAYERN, group="13. Spieltag"),
]
TABLE = [{"teamInfoId": 6, "shortName": "Leverkusen", "points": 27}, {"teamInfoId": 40, "shortName": "Bayern", "points": 26}]


def ts(iso: str) -> float:
    return dt.datetime.fromisoformat(iso).timestamp()


def local_day(iso: str) -> str:
    return dt.datetime.fromtimestamp(ts(iso)).strftime("%d.%m.")


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["bundesliga"].loaded, app.mods.mods["bundesliga"].error
    return app


def test_season():
    assert season_of(ts("2026-12-05T12:00:00+01:00")) == 2026
    assert season_of(ts("2027-03-01T12:00:00+01:00")) == 2026
    assert season_of(ts("2027-07-20T12:00:00+02:00")) == 2027


def test_last_result_then_next_match():
    now = ts("2026-12-05T10:00:00Z")  # the night after the match
    out = summarize(MATCHES, now, TABLE, team_id(MATCHES))
    assert (out["home"], out["away"], out["score"], out["state"]) == ("Bayern", "Paderborn", "1:0", "finished")
    assert out["status"] == local_day(MATCHES[0]["matchDateTimeUTC"])
    assert (out["position"], out["points"], out["round"]) == (2, 26, "12. Spieltag")
    assert out["color"] == bundesliga.COLORS["finished"] and out["minute"] is None
    out = summarize(MATCHES, ts("2026-12-06T10:00:00Z"))  # a day later: the next match
    assert (out["home"], out["state"], out["score"], out["home_goals"]) == ("Hoffenheim", "upcoming", "-:-", "")
    assert out["status"] == out["kickoff"] == dt.datetime.fromtimestamp(ts("2026-12-13T16:30:00Z")).strftime("%d.%m. %H:%M")
    assert out["position"] == ""  # no table


def test_live_match():
    kickoff = "2026-12-13T16:30:00Z"
    live = [*MATCHES[:1], match(kickoff, HOFFENHEIM, BAYERN, results=[("Halbzeit", 0, 1)], goals=[(0, 1, 30), (1, 1, 70)])]
    out = summarize(live, ts(kickoff) + 20 * 60)
    assert (out["state"], out["minute"], out["status"], out["score"]) == ("live", 21, "21'", "1:1")
    assert summarize(live, ts(kickoff) + 50 * 60)["minute"] == 45  # halftime
    assert summarize(live, ts(kickoff) + 100 * 60)["minute"] == 86
    # no goals entered yet: 0:0
    out = summarize([match(kickoff, HOFFENHEIM, BAYERN)], ts(kickoff) + 60)
    assert (out["state"], out["score"], out["home_goals"]) == ("live", "0:0", 0)
    # long past the final whistle without a result: finished, not live forever
    out = summarize([match(kickoff, HOFFENHEIM, BAYERN)], ts(kickoff) + 4 * 3600)
    assert out["state"] == "finished" and out["status"] == local_day(kickoff)  # the date, also on the same day


def test_extra_time_in_the_cup():
    kickoff = "2026-12-13T16:30:00Z"
    cup = [match(kickoff, HOFFENHEIM, BAYERN, goals=[(1, 1, 70)])]
    late = ts(kickoff) + 150 * 60
    assert summarize(cup, late)["state"] == "finished"
    assert summarize(cup, late, live_for=bundesliga.LIVE_FOR_CUP)["state"] == "live"


def test_no_matches():
    assert team_id([]) is None and team_id(MATCHES) == 40
    with pytest.raises(ValueError):
        summarize([], time.time())


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return TABLE if "getbltable" in url else MATCHES

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: ts("2026-12-05T10:00:00Z"))
    out = asyncio.run(SERVICE_TYPES["bundesliga"](id="bundesliga", team="St. Pauli").fetch())
    assert calls == ["https://api.openligadb.de/getmatchdata/bl1/2026/St.%20Pauli",
                     "https://api.openligadb.de/getbltable/bl1/2026"]
    assert out["position"] == 2
    calls.clear()
    asyncio.run(SERVICE_TYPES["bundesliga"](id="cup", league="dfb").fetch())
    assert calls == ["https://api.openligadb.de/getmatchdata/dfb"]
    with pytest.raises(ValueError):
        SERVICE_TYPES["bundesliga"](id="x", league="../bl1")


def test_templates_render(app):
    demo = json.loads((Path(bundesliga.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("bundesliga/")}
            assert set(tpls) == {"bundesliga/match"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["bundesliga/match"]["name"] == "Spiel"
