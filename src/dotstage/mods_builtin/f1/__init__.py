"""Formula 1 from the Jolpica API (https://api.jolpi.ca, the Ergast successor), free and without
a key.

Data: next race: race ("Abu Dhabi Grand Prix"), race_short ("Abu Dhabi GP"), round, season,
circuit, locality, country, race_time (local, "Sun 06.12. 14:00"), quali_time (same weekend:
"Sat 15:00") and race_ts / quali_ts (Unix time, e.g. for the countdown element; "" when unknown or after the season). Last
race: last_race, p1, p2, p3 (driver codes) and _podium. Standings: leader, leader_points and
_standings (list of {pos, code, name, team, points, wins}).
"""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any, ClassVar

from pydantic import Field

from dotstage.i18n import Lang, strftime
from dotstage.services import pick

URL = "https://api.jolpi.ca/ergast/f1/current"


def _ts(session: Any) -> float | None:
    """{"date": "2026-12-06", "time": "13:00:00Z"} -> Unix time; None without a time."""
    try:
        return dt.datetime.fromisoformat(f"{session['date']}T{session['time']}").timestamp()
    except (KeyError, TypeError, ValueError):
        return None


def _when(ts: float | None, lang: str, fmt: str = "%a %d.%m. %H:%M") -> str:
    return strftime(fmt, lang, dt.datetime.fromtimestamp(ts).timetuple()) if ts else ""


def _driver(row: dict, team: Any) -> dict[str, Any]:
    d = row.get("Driver") or {}
    return {"pos": int(row.get("position") or 0), "code": d.get("code") or d.get("familyName", "")[:3].upper(),
            "name": d.get("familyName", ""), "team": (team or {}).get("name", "")}


def next_race(answer: Any, lang: str = "en") -> dict[str, Any]:
    """/current/next.json -> data keys; empty values after the last race of the season."""
    race = pick(answer, "MRData.RaceTable.Races.0") or {}
    name = race.get("raceName", "")
    race_ts, quali_ts = _ts(race), _ts(race.get("Qualifying"))
    return {"race": name, "race_short": name.replace("Grand Prix", "GP"), "round": race.get("round", ""),
            "season": race.get("season", ""), "circuit": pick(race, "Circuit.circuitName") or "",
            "locality": pick(race, "Circuit.Location.locality") or "",
            "country": pick(race, "Circuit.Location.country") or "",
            "race_time": _when(race_ts, lang), "race_ts": race_ts or "",
            "quali_time": _when(quali_ts, lang, "%a %H:%M"), "quali_ts": quali_ts or ""}


def podium(answer: Any) -> dict[str, Any]:
    """/current/last/results.json -> data keys."""
    race = pick(answer, "MRData.RaceTable.Races.0") or {}
    rows = [{**_driver(r, r.get("Constructor")), "time": pick(r, "Time.time") or r.get("status", "")}
            for r in (race.get("Results") or [])[:3]]
    codes = [r["code"] for r in rows] + ["", "", ""]
    return {"last_race": race.get("raceName", ""), "p1": codes[0], "p2": codes[1], "p3": codes[2], "_podium": rows}


def standings(answer: Any) -> dict[str, Any]:
    """/current/driverStandings.json -> data keys."""
    rows = [{**_driver(r, (r.get("Constructors") or [None])[-1]), "points": r.get("points", ""),
             "wins": r.get("wins", "")}
            for r in pick(answer, "MRData.StandingsTable.StandingsLists.0.DriverStandings") or []]
    return {"leader": rows[0]["code"] if rows else "", "leader_points": rows[0]["points"] if rows else "",
            "_standings": rows}


def setup(api) -> None:
    @api.register_service("f1")
    class F1Service(api.Service):
        """Formula 1: next race, last podium and driver standings, see the module docstring for
        the keys."""

        help: ClassVar = {
            "en": 'Formula 1 data from the [Jolpica API](https://github.com/jolpica/jolpica-f1) '
              '(the successor of Ergast), free and without an API key: the next race with its '
              'local start time and a countdown, the podium of the last race and the driver '
              'standings. **Standings** sets how many drivers the list holds. The data changes '
              'rarely, so the default interval is 3 hours.\n\nValues: `{f1.race}`, '
              '`{f1.race_short}`, `{f1.round}`, `{f1.circuit}`, `{f1.locality}`, `{f1.country}`, '
              '`{f1.race_time}`, `{f1.quali_time}`, `{f1.race_ts}` (Unix time for the countdown '
              'element), `{f1.last_race}`, `{f1.p1}`, `{f1.p2}`, `{f1.p3}`, `{f1.leader}`, '
              '`{f1.leader_points}` and the lists `f1._standings` (fields `pos`, `code`, `name`, '
              '`team`, `points`, `wins`) and `f1._podium`. Give the service the ID `f1` to use '
              'the templates **Next race** and **Driver standings**. Between seasons the next-race '
              'values are empty: a playlist condition `f1.race` **is set** hides the scene then.',
            "de": 'Formel-1-Daten von der [Jolpica-API](https://github.com/jolpica/jolpica-f1) '
              '(dem Nachfolger von Ergast), kostenlos und ohne API-Key: das nächste Rennen mit '
              'lokaler Startzeit und Countdown, das Podium des letzten Rennens und die '
              'Fahrerwertung. **Wertung** legt fest, wie viele Fahrer die Liste enthält. Die '
              'Daten ändern sich selten, darum ist das Intervall standardmäßig 3 Stunden.\n\n'
              'Werte: `{f1.race}`, `{f1.race_short}`, `{f1.round}`, `{f1.circuit}`, '
              '`{f1.locality}`, `{f1.country}`, `{f1.race_time}`, `{f1.quali_time}`, '
              '`{f1.race_ts}` (Unix-Zeit für das Countdown-Element), `{f1.last_race}`, '
              '`{f1.p1}`, `{f1.p2}`, `{f1.p3}`, `{f1.leader}`, `{f1.leader_points}` und die '
              'Listen `f1._standings` (Felder `pos`, `code`, `name`, `team`, `points`, `wins`) '
              'und `f1._podium`. Mit der ID `f1` passen die Vorlagen **Nächstes Rennen** und '
              '**Fahrerwertung**. Zwischen den Saisons sind die Werte zum nächsten Rennen leer: eine '
              'Playlist-Bedingung `f1.race` **ist gesetzt** blendet die Szene dann aus.',
        }

        top: int = Field(10, ge=1, le=30, description="drivers in the standings list")
        lang: Lang = Field("en", description="language of the day names")
        interval: float = Field(3 * 3600, ge=600)

        async def fetch(self) -> dict[str, Any]:
            nxt, last, table = await asyncio.gather(
                api.get_json(f"{URL}/next.json"), api.get_json(f"{URL}/last/results.json?limit=3"),
                api.get_json(f"{URL}/driverStandings.json?limit={self.top}"))
            return {**next_race(nxt, self.lang), **podium(last), **standings(table)}
