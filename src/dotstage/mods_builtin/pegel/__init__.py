"""Water level of a German gauge from PEGELONLINE (https://www.pegelonline.wsv.de, WSV, free, no
key, data under DL-DE->Zero-2.0).

Data: station, water (river), level (cm), change (cm in the last hour), trend ("rising",
"falling", "steady"), trend_text (translated), time (of the last measurement: "19:00" today,
else "05.12. 19:00") and _history (levels of the last 24 hours, oldest first, for a `graph`).
"""

from __future__ import annotations

import math
import time
import urllib.error
from typing import Any, ClassVar
from urllib.parse import quote

from PIL import Image, ImageDraw
from pydantic import Field

from dotstage.i18n import Lang
from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import LiveNode
from dotstage.util import clock, epoch

URL = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations"
STEADY = 2  # cm per hour; gauges jitter by a centimeter
TREND = {"en": {"rising": "rising", "falling": "falling", "steady": "steady"},
         "de": {"rising": "steigend", "falling": "fallend", "steady": "konstant"}}


def summarize(station: Any, series: Any, now: float, lang: str = "en") -> dict[str, Any]:
    """PEGELONLINE station + W/measurements (last 24 h) -> data keys, see the module docstring."""
    points = [(t, m["value"]) for m in series if isinstance(m, dict) and isinstance(m.get("value"), int | float)
              and (t := epoch(m.get("timestamp"))) is not None] if isinstance(series, list) else []
    if not points:
        raise ValueError("no water level measurements in the last 24 hours")
    last_t, level = points[-1]
    hour_ago = next((v for t, v in points if t >= last_t - 3600), level)
    change = level - hour_ago
    trend = "steady" if abs(change) < STEADY else "rising" if change > 0 else "falling"
    station = station if isinstance(station, dict) else {}
    water = station.get("water")
    return {
        "station": str(station.get("longname") or ""),
        "water": str(water.get("longname") or "") if isinstance(water, dict) else "",
        "level": level, "change": change, "trend": trend, "trend_text": TREND.get(lang, TREND["en"])[trend],
        "time": clock(last_t, now),
        "_history": [v for _, v in points],
    }


class WaterLevel(LiveNode):
    """Moving water as high as the level lies between the lowest and highest one of the last 24 hours
    (marked on the staff at the right); bubbles rise while the water does. w/h of 0 = to the parent's edge."""

    service: str = "pegel"
    water_color: str = "#1656a8"
    mark_color: str = "#ffd166"

    def render(self, size, now, data):
        w, h = size
        img = Image.new("RGBA", size)
        level = data.get("level")
        if not isinstance(level, int | float):
            return img
        seen = [*(data.get("_history") or []), level]
        lo, hi = min(seen), max(seen)
        span = max(hi - lo, 20)  # cm; a calm river must not look like a flood
        mid = (lo + hi) / 2

        def row(cm: float) -> float:
            return h * (0.5 - 0.6 * (cm - mid) / span)

        top, color = row(level), to_rgb(self.water_color)
        draw = ImageDraw.Draw(img)
        waves = ((0.55, 2.1, 0.21, -1.0), (1.0, 1.4, 0.16, 1.6))  # brightness, height, length, speed: back, front
        for light, amp, k, speed in waves:
            fill = (*(round(c * light) for c in color), 255)
            crest = tuple(min(255, round(c * light + 70)) for c in color)
            for x in range(w):
                y = round(top + amp * math.sin(x * k + now * speed) - (light < 1))
                draw.line((x, y, x, h), fill=fill)
                draw.point((x, y), fill=(*crest, 255))
        if data.get("trend") == "rising":
            deep = max(1.0, h - top - 3)
            for i in range(w // 10):
                y = h - (now * (3 + i % 3) + i * 7.3) % deep
                draw.point((round((i * 37 + 5) % w + math.sin(now + i)), round(y)), fill=(200, 230, 255, 200))
        for y in range(0, h, 4):  # staff
            draw.line((w - (3 if y % 8 else 5), y, w - 1, y), fill=(255, 255, 255, 110))
        for cm in (lo, hi):
            draw.line((w - 6, round(row(cm)), w - 1, round(row(cm))), fill=(*to_rgb(self.mark_color), 255))
        return img


def setup(api) -> None:
    api.register_node("water_level")(WaterLevel)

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
