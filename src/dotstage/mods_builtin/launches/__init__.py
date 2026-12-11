"""Next rocket launches from The Space Devs Launch Library 2 (thespacedevs.com, free, no key).

Data of the next launch: name ("Falcon 9 Block 5 | NROL-53"), rocket, mission, provider, pad,
location, status ("Go", "TBD", "Hold" ...), net (local start, "Fri 11.12. 15:00"), net_ts (Unix
time, for the countdown element; "" without a launch) and countdown ("in 2h 15m", as of the last
fetch). Also count and _launches (list of {name, rocket, mission, provider, pad, location, status,
net, net_ts, countdown}).
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any, ClassVar

from pydantic import Field

from dotstage.i18n import Lang, strftime
from dotstage.mods_builtin.ical import countdown
from dotstage.services import pick

URL = "https://ll.thespacedevs.com/2.2.0/launch/upcoming/?mode=list&hide_recent_previous=true&limit={n}"
EMPTY = dict.fromkeys(("name", "rocket", "mission", "provider", "pad", "location", "status", "net",
                       "net_ts", "countdown"), "")


def launch(row: dict, now: float, lang: str) -> dict[str, Any] | None:
    """One launch of the list mode answer; None without a start time."""
    try:
        ts = dt.datetime.fromisoformat(row["net"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None
    name = str(row.get("name") or "")
    rocket, _, mission = name.partition(" | ")  # list mode names are "<rocket> | <mission>"
    return {"name": name, "rocket": rocket, "mission": row.get("mission") or mission,
            "provider": row.get("lsp_name") or "", "pad": row.get("pad") or "",
            "location": row.get("location") or "", "status": pick(row, "status.abbrev") or "",
            "net": strftime("%a %d.%m. %H:%M", lang, time.localtime(ts)), "net_ts": ts,
            "countdown": countdown([{"ts": ts}], now, lang)}


def summarize(answer: Any, now: float, lang: str = "en") -> dict[str, Any]:
    """/launch/upcoming/?mode=list -> data keys, see the module docstring."""
    rows = [x for r in pick(answer, "results") or [] if isinstance(r, dict) and (x := launch(r, now, lang))]
    return {**(rows[0] if rows else EMPTY), "count": len(rows), "_launches": rows}


def setup(api) -> None:
    @api.register_service("launches")
    class LaunchesService(api.Service):
        """Next rocket launches worldwide, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'The next rocket launches worldwide from [The Space Devs Launch Library 2]'
              '(https://thespacedevs.com/llapi), free and without an API key. The free API allows '
              'only 15 requests an hour, so the default interval is one hour; `{launches.countdown}` '
              'is as old as the last fetch, the countdown element in the template runs live.\n\n'
              'Values of the next launch: `{launches.name}`, `{launches.rocket}`, '
              '`{launches.mission}`, `{launches.provider}`, `{launches.pad}`, `{launches.location}`, '
              '`{launches.status}` (Go, TBD, TBC, Hold ...), `{launches.net}` (local start time), '
              '`{launches.net_ts}` (Unix time for the countdown element), `{launches.countdown}`, '
              '`{launches.count}` and the list `launches._launches` with the same fields per launch. '
              'Template: **Next launch**.',
            "de": 'Die nächsten Raketenstarts weltweit aus der [The Space Devs Launch Library 2]'
              '(https://thespacedevs.com/llapi), kostenlos und ohne API-Key. Die kostenlose API '
              'erlaubt nur 15 Anfragen pro Stunde, darum ist das Intervall standardmäßig eine '
              'Stunde; `{launches.countdown}` ist so alt wie der letzte Abruf, das Countdown-Element '
              'in der Vorlage läuft live.\n\nWerte des nächsten Starts: `{launches.name}`, '
              '`{launches.rocket}`, `{launches.mission}`, `{launches.provider}`, `{launches.pad}`, '
              '`{launches.location}`, `{launches.status}` (Go, TBD, TBC, Hold ...), `{launches.net}` '
              '(lokale Startzeit), `{launches.net_ts}` (Unix-Zeit für das Countdown-Element), '
              '`{launches.countdown}`, `{launches.count}` und die Liste `launches._launches` mit '
              'denselben Feldern pro Start. Vorlage: **Nächster Start**.',
        }

        max_launches: int = Field(5, ge=1, le=20, description="launches in the list")
        lang: Lang = Field("en", description="language of the day names and the countdown")
        interval: float = Field(3600, ge=600)  # the free API allows 15 requests an hour

        async def fetch(self) -> dict[str, Any]:
            return summarize(await api.get_json(URL.format(n=self.max_launches)), time.time(), self.lang)
