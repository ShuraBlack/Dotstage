"""Live and latest scores from ESPN's scoreboard JSON
(site.api.espn.com/apis/site/v2/sports/<sport>/<league>/scoreboard). The API is unofficial and
undocumented, keyless, and may change without notice. It covers the current day (NFL: week).

Data: the running, else the latest (until a day after it) or next game, of a team if one is set:
home, away (short names), home_abbr, away_abbr, home_score, away_score ("" before the start), score
("2:1", "-:-" before the start), state ("upcoming", "live", "finished"), clock ("82'", "12:25"
while live, else ""), kickoff ("17:30" today, else "13.12. 17:30"), status ("12:25 - 1st" live,
the kickoff when upcoming, "FT"/"Final" when finished), color (by state), league ("NBA") and
_games (every game of the scoreboard: {home, away, score, status, color}).
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any, ClassVar

from pydantic import Field

from dotstage.services import pick

URL = "https://site.api.espn.com/apis/site/v2/sports"
COLORS = {"upcoming": "#8a96ad", "live": "#ff4d4d", "finished": "#ffd166"}
STATES = {"pre": "upcoming", "in": "live", "post": "finished"}
RECENT = 24 * 3600  # a finished game stays on the card this long before the next one


def _clock(ts: float, now: float) -> str:
    d = dt.datetime.fromtimestamp(ts)
    return d.strftime("%H:%M" if d.date() == dt.datetime.fromtimestamp(now).date() else "%d.%m. %H:%M")


def game(event: dict, now: float) -> dict[str, Any] | None:
    """One ESPN event -> data keys (without league/_games); None if it is not a two-team game."""
    sides = {c.get("homeAway"): c for c in pick(event, "competitions.0.competitors") or [] if isinstance(c, dict)}
    try:
        ts = dt.datetime.fromisoformat(event["date"]).timestamp()
        home, away = sides["home"], sides["away"]
    except (KeyError, AttributeError, ValueError):
        return None
    state = STATES.get(pick(event, "status.type.state"), "upcoming")
    hs, as_ = ("", "") if state == "upcoming" else (home.get("score", ""), away.get("score", ""))
    kickoff = _clock(ts, now)
    return {
        "home": pick(home, "team.shortDisplayName") or "", "away": pick(away, "team.shortDisplayName") or "",
        "home_abbr": pick(home, "team.abbreviation") or "", "away_abbr": pick(away, "team.abbreviation") or "",
        "home_score": hs, "away_score": as_, "score": "-:-" if state == "upcoming" else f"{hs}:{as_}",
        "state": state, "clock": (pick(event, "status.displayClock") or "") if state == "live" else "",
        "kickoff": kickoff, "color": COLORS[state],
        "status": kickoff if state == "upcoming" else pick(event, "status.type.shortDetail") or "",
        "_ts": ts, "_abbrs": {str(pick(s, "team.abbreviation") or "").lower() for s in (home, away)},
        "_names": " ".join(str(pick(s, "team.displayName") or "") for s in (home, away)).lower(),
    }


def summarize(board: Any, now: float, team: str = "") -> dict[str, Any]:
    """ESPN scoreboard -> data keys, see the module docstring."""
    games = sorted((g for e in pick(board, "events") or [] if isinstance(e, dict) and (g := game(e, now))),
                   key=lambda g: g["_ts"])
    t = team.strip().lower()
    # an exact abbreviation wins over part of a name ("LA" is not every Los Angeles team)
    mine = ([g for g in games if t in g["_abbrs"]] or [g for g in games if t in g["_names"]]) if t else games
    live = [g for g in mine if g["state"] == "live"]
    past = [g for g in mine if g["state"] == "finished"]
    future = [g for g in mine if g["state"] == "upcoming"]
    if live:
        g = live[0]
    elif past and (now - past[-1]["_ts"] < RECENT or not future):
        g = past[-1]
    elif future:
        g = future[0]
    else:
        raise ValueError(f"no game of {team!r} on the scoreboard" if t else "no games on the scoreboard")
    return {**{k: v for k, v in g.items() if not k.startswith("_")},
            "league": pick(board, "leagues.0.abbreviation") or "",
            "_games": [{"home": x["home_abbr"], "away": x["away_abbr"], "score": x["score"],
                        "status": x["status"], "color": x["color"]} for x in games]}


def setup(api) -> None:
    @api.register_service("scores")
    class ScoresService(api.Service):
        """Live, latest or next game from ESPN's scoreboard, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Live scores from ESPN\'s public scoreboard data (unofficial, no API key; it can '
              'change without notice). **Sport** and **League** are the ESPN names, e.g. '
              '`basketball` / `nba`, `football` / `nfl`, `hockey` / `nhl`, `baseball` / `mlb`, '
              '`soccer` / `eng.1` (Premier League), `soccer` / `ger.1` (Bundesliga), `soccer` / '
              '`uefa.champions`.\n\n**Team** is the abbreviation (`LAL`, `BOS`) or part of the '
              'name (`Lakers`). The card then shows the running game of the team, else its last '
              'result for a day, else its next game. ESPN only lists the current day (NFL: the '
              'current week); on other days the service shows an error and keeps the last '
              'result.\n\nValues: `{scores.home}`, `{scores.away}`, `{scores.home_abbr}`, '
              '`{scores.away_abbr}`, `{scores.home_score}`, `{scores.away_score}`, '
              '`{scores.score}`, `{scores.state}` (upcoming, live, finished), `{scores.clock}`, '
              '`{scores.kickoff}`, `{scores.status}`, `{scores.color}`, `{scores.league}` and the '
              'list `scores._games` (fields `home`, `away`, `score`, `status`, `color`). Give '
              'the service the ID `scores` to use the template **Game**.',
            "de": 'Live-Ergebnisse aus den öffentlichen Scoreboard-Daten von ESPN (inoffiziell, '
              'ohne API-Key; sie können sich ohne Vorwarnung ändern). **Sportart** und **Liga** '
              'sind die ESPN-Namen, z. B. `basketball` / `nba`, `football` / `nfl`, `hockey` / '
              '`nhl`, `baseball` / `mlb`, `soccer` / `eng.1` (Premier League), `soccer` / '
              '`ger.1` (Bundesliga), `soccer` / `uefa.champions`.\n\n**Team** ist das Kürzel '
              '(`LAL`, `BOS`) oder ein Teil des Namens (`Lakers`). Die Karte zeigt dann das '
              'laufende Spiel des Teams, sonst einen Tag lang sein letztes Ergebnis, sonst sein '
              'nächstes Spiel. ESPN listet nur den aktuellen Tag (NFL: die aktuelle Woche); an '
              'anderen Tagen zeigt der Dienst einen Fehler und behält das letzte Ergebnis.\n\n'
              'Werte: `{scores.home}`, `{scores.away}`, `{scores.home_abbr}`, '
              '`{scores.away_abbr}`, `{scores.home_score}`, `{scores.away_score}`, '
              '`{scores.score}`, `{scores.state}` (upcoming, live, finished), `{scores.clock}`, '
              '`{scores.kickoff}`, `{scores.status}`, `{scores.color}`, `{scores.league}` und die '
              'Liste `scores._games` (Felder `home`, `away`, `score`, `status`, `color`). Mit der '
              'ID `scores` passt die Vorlage **Spiel**.',
        }

        sport: str = Field("basketball", pattern=r"^[a-z-]{2,30}$", description="ESPN sport, e.g. basketball, football, hockey, soccer")
        competition: str = Field("nba", pattern=r"^[a-z0-9.-]{2,40}$", description="ESPN league, e.g. nba, nfl, nhl, eng.1")
        team: str = Field("", max_length=40, description="abbreviation or part of the name; empty = any game")
        interval: float = Field(60, ge=30)

        async def fetch(self) -> dict[str, Any]:
            return summarize(await api.get_json(f"{URL}/{self.sport}/{self.competition}/scoreboard"),
                             time.time(), self.team)
