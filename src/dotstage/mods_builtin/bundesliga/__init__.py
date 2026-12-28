"""Football results from OpenLigaDB (https://www.openligadb.de), free and without a key:
Bundesliga (bl1), 2. (bl2) and 3. Liga (bl3), DFB-Pokal (dfb) and more.

Data: the running, else the latest (until a day after it) or next match of a team, or of the
current matchday without a team: home, away, home_goals, away_goals ("" before kickoff), score
("2:1", "-:-" before kickoff), state ("upcoming", "live", "finished"), minute (estimated from the
kickoff while live), kickoff ("17:30" today, else "13.12. 17:30"), status ("67'" live, the
kickoff when upcoming, the date when finished), color (by state), round ("12. Spieltag") and with
a team its table position and points (league tables only, else "").
"""

from __future__ import annotations

import datetime as dt
import time
from collections import Counter
from typing import Any, ClassVar
from urllib.parse import quote

from pydantic import Field

URL = "https://api.openligadb.de"
COLORS = {"upcoming": "#8a96ad", "live": "#ff4d4d", "finished": "#ffd166"}
LIVE_FOR = 130 * 60  # kickoff to final whistle with halftime and stoppage time
LIVE_FOR_CUP = 180 * 60  # plus extra time and penalties
RECENT = 24 * 3600  # a finished match stays on the card this long before the next one


def season_of(now: float) -> int:
    """OpenLigaDB names a season by the year it starts in (July)."""
    d = dt.datetime.fromtimestamp(now)
    return d.year if d.month >= 7 else d.year - 1


def _dicts(value: Any) -> list[dict]:
    return [d for d in value if isinstance(d, dict)] if isinstance(value, list) else []


def _kickoff(m: dict) -> float | None:
    try:
        return dt.datetime.fromisoformat(m["matchDateTimeUTC"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None


def _clock(ts: float, now: float) -> str:
    d = dt.datetime.fromtimestamp(ts)
    return d.strftime("%H:%M" if d.date() == dt.datetime.fromtimestamp(now).date() else "%d.%m. %H:%M")


def _score(m: dict) -> tuple[Any, Any]:
    results = sorted(_dicts(m.get("matchResults")), key=lambda r: r.get("resultOrderID") or 0)
    goals = _dicts(m.get("goals"))
    if m.get("matchIsFinished") and results:
        return results[-1].get("pointsTeam1"), results[-1].get("pointsTeam2")
    if goals:  # entered live, ahead of the half-time result
        return goals[-1].get("scoreTeam1"), goals[-1].get("scoreTeam2")
    if results:
        return results[-1].get("pointsTeam1"), results[-1].get("pointsTeam2")
    return 0, 0


def _name(team: Any) -> str:
    return str(team.get("shortName") or team.get("teamName") or "") if isinstance(team, dict) else ""


def team_id(matches: Any) -> int | None:
    """The team all matches of a team filter have in common."""
    ids = Counter(m[side].get("teamId") for m in _dicts(matches) for side in ("team1", "team2")
                  if isinstance(m.get(side), dict))
    return ids.most_common(1)[0][0] if ids else None


def summarize(matches: Any, now: float, table: Any = None, team: int | None = None,
              live_for: int = LIVE_FOR) -> dict[str, Any]:
    """OpenLigaDB getmatchdata (+ getbltable) -> data keys, see the module docstring."""
    timed = sorted(((t, m) for m in _dicts(matches) if (t := _kickoff(m)) is not None),
                   key=lambda x: x[0])
    live = [x for x in timed if x[0] <= now < x[0] + live_for and not x[1].get("matchIsFinished")]
    past = [x for x in timed if x[0] <= now]
    future = [x for x in timed if x[0] > now]
    if live:
        t, m = live[0]
    elif past and (now - past[-1][0] < RECENT or not future):
        t, m = past[-1]
    elif future:
        t, m = future[0]
    else:
        raise ValueError("no matches found")
    state = "live" if live else "upcoming" if t > now else "finished"
    minute = None
    if state == "live":
        elapsed = int(now - t) // 60  # shortcut: assumes a 15-minute halftime, no stoppage time
        minute = min(elapsed + 1, 45) if elapsed < 60 else min(elapsed - 14, 90)
    home_goals, away_goals = ("", "") if state == "upcoming" else _score(m)
    kickoff = _clock(t, now)
    group = m.get("group") if isinstance(m.get("group"), dict) else {}
    out = {
        "home": _name(m.get("team1")), "away": _name(m.get("team2")),
        "home_goals": home_goals, "away_goals": away_goals,
        "score": "-:-" if state == "upcoming" else f"{home_goals}:{away_goals}",
        "state": state, "minute": minute, "kickoff": kickoff, "color": COLORS[state],
        "status": f"{minute}'" if state == "live" else kickoff if state == "upcoming"
        else dt.datetime.fromtimestamp(t).strftime("%d.%m."),
        "round": str(group.get("groupName") or ""), "position": "", "points": "",
    }
    for i, row in enumerate(_dicts(table)):
        if team is not None and row.get("teamInfoId") == team:
            out["position"], out["points"] = i + 1, row.get("points", "")
    return out


def setup(api) -> None:
    @api.register_service("bundesliga")
    class BundesligaService(api.Service):
        """Live, latest or next match of a team from OpenLigaDB, see the module docstring for the
        keys."""

        help: ClassVar = {
            "en": 'Football scores from [OpenLigaDB](https://www.openligadb.de), a free community '
              'database without an API key. **League** is the OpenLigaDB shortcut: `bl1` '
              'Bundesliga, `bl2` 2. Bundesliga, `bl3` 3. Liga, `dfb` DFB-Pokal.\n\n**Team** is '
              'part of the team name, e.g. `Bayern`, `Dortmund` or `St. Pauli`. The card then '
              'shows the running match of the team, else its last result for a day, else its '
              'next match, plus its table position. Without a team it shows a match of the '
              'current matchday. Results are entered by volunteers and can lag a little; the '
              'minute is estimated from the kickoff.\n\nValues: `{bundesliga.home}`, '
              '`{bundesliga.away}`, `{bundesliga.home_goals}`, `{bundesliga.away_goals}`, '
              '`{bundesliga.score}`, `{bundesliga.state}` (upcoming, live, finished), '
              '`{bundesliga.minute}`, `{bundesliga.kickoff}`, `{bundesliga.status}`, '
              '`{bundesliga.color}`, `{bundesliga.round}`, `{bundesliga.position}` and '
              '`{bundesliga.points}`. Give the service the ID `bundesliga` to use the template '
              '**Match**.',
            "de": 'Fußballergebnisse von [OpenLigaDB](https://www.openligadb.de), einer kostenlosen '
              'Community-Datenbank ohne API-Key. **Liga** ist das OpenLigaDB-Kürzel: `bl1` '
              'Bundesliga, `bl2` 2. Bundesliga, `bl3` 3. Liga, `dfb` DFB-Pokal.\n\n**Team** ist ein '
              'Teil des Vereinsnamens, z. B. `Bayern`, `Dortmund` oder `St. Pauli`. Die Karte zeigt '
              'dann das laufende Spiel des Teams, sonst einen Tag lang sein letztes Ergebnis, sonst '
              'sein nächstes Spiel, dazu den Tabellenplatz. Ohne Team zeigt sie ein Spiel des '
              'aktuellen Spieltags. Ergebnisse tragen Freiwillige ein, sie können etwas '
              'nachhängen; die Minute ist aus dem Anstoß geschätzt.\n\nWerte: `{bundesliga.home}`, '
              '`{bundesliga.away}`, `{bundesliga.home_goals}`, `{bundesliga.away_goals}`, '
              '`{bundesliga.score}`, `{bundesliga.state}` (upcoming, live, finished), '
              '`{bundesliga.minute}`, `{bundesliga.kickoff}`, `{bundesliga.status}`, '
              '`{bundesliga.color}`, `{bundesliga.round}`, `{bundesliga.position}` und '
              '`{bundesliga.points}`. Mit der ID `bundesliga` passt die Vorlage **Spiel**.',
        }

        league: str = Field("bl1", pattern=r"^[a-z0-9]{2,20}$", description="OpenLigaDB shortcut, e.g. bl1, bl2, bl3, dfb")
        team: str = Field("", max_length=40, description="part of the team name; empty = current matchday")
        interval: float = Field(120, ge=60)

        async def fetch(self) -> dict[str, Any]:
            now, team = time.time(), self.team.strip()
            league = self.league.startswith("bl")
            live_for = LIVE_FOR if league else LIVE_FOR_CUP
            if not team:
                return summarize(await api.get_json(f"{URL}/getmatchdata/{self.league}"), now, live_for=live_for)
            season = season_of(now)
            matches = await api.get_json(f"{URL}/getmatchdata/{self.league}/{season}/{quote(team, safe='')}")
            if not matches:
                raise ValueError(f"no matches of {team!r} in {self.league} {season}")
            # the table only exists for leagues; the cup has none
            table = await api.get_json(f"{URL}/getbltable/{self.league}/{season}") if league else None
            return summarize(matches, now, table, team_id(matches), live_for)
