"""Water level of a German gauge from PEGELONLINE (https://www.pegelonline.wsv.de, WSV, free, no
key, data under DL-DE->Zero-2.0).

Data: station, water (river), level (cm), change (cm in the last hour), trend ("rising",
"falling", "steady"), trend_text (translated), time (of the last measurement: "19:00" today,
else "05.12. 19:00") and _history (levels of the last 24 hours, oldest first, for a `graph`).
"""

from __future__ import annotations

import datetime as dt
import time
import urllib.error
from typing import Any, ClassVar
from urllib.parse import quote

from pydantic import Field

from dotstage.i18n import Lang

URL = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations"
STEADY = 2  # cm per hour; gauges jitter by a centimeter
TREND = {"en": {"rising": "rising", "falling": "falling", "steady": "steady"},
         "de": {"rising": "steigend", "falling": "fallend", "steady": "konstant"}}


def _epoch(iso: Any) -> float | None:
    try:
        return dt.datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return None


def summarize(station: Any, series: Any, now: float, lang: str = "en") -> dict[str, Any]:
    """PEGELONLINE station + W/measurements (last 24 h) -> data keys, see the module docstring."""
    points = [(t, m["value"]) for m in series if isinstance(m, dict) and isinstance(m.get("value"), int | float)
              and (t := _epoch(m.get("timestamp"))) is not None] if isinstance(series, list) else []
    if not points:
        raise ValueError("no water level measurements in the last 24 hours")
    last_t, level = points[-1]
    hour_ago = next((v for t, v in points if t >= last_t - 3600), level)
    change = level - hour_ago
    trend = "steady" if abs(change) < STEADY else "rising" if change > 0 else "falling"
    d = dt.datetime.fromtimestamp(last_t)
    station = station if isinstance(station, dict) else {}
    water = station.get("water")
    return {
        "station": str(station.get("longname") or ""),
        "water": str(water.get("longname") or "") if isinstance(water, dict) else "",
        "level": level, "change": change, "trend": trend, "trend_text": TREND.get(lang, TREND["en"])[trend],
        "time": d.strftime("%H:%M") if d.date() == dt.datetime.fromtimestamp(now).date() else d.strftime("%d.%m. %H:%M"),
        "_history": [v for _, v in points],
    }


def setup(api) -> None:
    @api.register_service("pegel")
    class PegelService(api.Service):
        """Water level of a German gauge, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Water level of a gauge on German federal waterways from '
              '[PEGELONLINE](https://www.pegelonline.wsv.de) (WSV), free and without an API key.\n\n'
              '**Station:** its name as on the [gauge map](https://www.pegelonline.wsv.de/gast/karte/'
              'standard), e.g. `DRESDEN`, `KÖLN` or `MAXAU`, or its UUID.\n\nThe gauges measure every '
              '15 minutes, so a shorter interval brings no new data. Values: `{pegel.level}` (cm), '
              '`{pegel.trend}` (rising, falling, steady), `{pegel.trend_text}`, `{pegel.change}` (cm '
              'in the last hour), `{pegel.time}`, `{pegel.station}`, `{pegel.water}` and the list '
              '`pegel._history` (last 24 hours) for a `graph`. Give the service the ID `pegel` to use '
              'the template **Water level**.',
            "de": 'Wasserstand eines Pegels an Bundeswasserstraßen von '
              '[PEGELONLINE](https://www.pegelonline.wsv.de) (WSV), kostenlos und ohne API-Key.\n\n'
              '**Station:** ihr Name wie auf der [Pegelkarte](https://www.pegelonline.wsv.de/gast/'
              'karte/standard), z. B. `DRESDEN`, `KÖLN` oder `MAXAU`, oder ihre UUID.\n\nDie Pegel '
              'messen alle 15 Minuten, ein kürzeres Intervall bringt keine neuen Daten. Werte: '
              '`{pegel.level}` (cm), `{pegel.trend}` (rising, falling, steady), `{pegel.trend_text}`, '
              '`{pegel.change}` (cm in der letzten Stunde), `{pegel.time}`, `{pegel.station}`, '
              '`{pegel.water}` und die Liste `pegel._history` (letzte 24 Stunden) für einen `graph`. '
              'Mit der ID `pegel` passt die Vorlage **Wasserstand**.',
        }

        station: str = Field("DRESDEN", min_length=1, description="gauge name or UUID")
        lang: Lang = Field("en", description="language of trend_text")
        interval: float = Field(900, ge=300)

        async def fetch(self) -> dict[str, Any]:
            url = f"{URL}/{quote(self.station.strip())}"
            try:
                station = await api.get_json(f"{url}.json")
                series = await api.get_json(f"{url}/W/measurements.json?start=P1D")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise ValueError(f"no gauge {self.station!r} with a water level on PEGELONLINE") from None
                raise
            return summarize(station, series, time.time(), self.lang)
