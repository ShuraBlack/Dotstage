"""Aurora alert from the planetary Kp index of NOAA SWPC (services.swpc.noaa.gov, free, no key).

Data: kp (now), kp_max (highest value from now to 24 hours ahead, forecast included), level
("quiet", "active", "storm G1" .. "storm G5" for the current kp), storm ("G1" .. "G5" for kp_max,
"" below), threshold (Kp from which aurora is likely at your place) and aurora_likely
(kp_max >= threshold).
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any, ClassVar

from pydantic import Field

from dotstage.i18n import Lang

URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"
LEVELS = {"quiet": {"en": "quiet", "de": "ruhig"}, "active": {"en": "active", "de": "aktiv"},
          "storm": {"en": "storm", "de": "Sturm"}}


def threshold_for(lat: float) -> float:
    """Kp from which aurora is likely: 6.3 in Berlin, 7.2 in Munich, 4.8 in Oslo."""
    # shortcut: geographic instead of geomagnetic latitude, fitted to Europe; North America sees aurora
    # at a lower Kp. Use a magnetic model if users outside Europe ask.
    return round(min(9.0, max(1.0, 6 + (54 - abs(lat)) / 5)), 1)


def scale(kp: float) -> str:
    """NOAA G scale: Kp 5- (4.67) is G1 .. Kp 9 is G5."""
    g = round(kp) - 4
    return f"G{min(g, 5)}" if g >= 1 else ""


def summarize(rows: Any, now: float, threshold: float, lang: str = "en") -> dict[str, Any]:
    """Rows of the Kp forecast (observed, estimated and predicted 3-hour slots) -> data keys."""
    slots = []
    for r in rows if isinstance(rows, list) else []:
        try:
            ts = dt.datetime.fromisoformat(r["time_tag"]).replace(tzinfo=dt.UTC).timestamp()
            slots.append((ts, float(r["kp"])))
        except (KeyError, TypeError, ValueError):
            continue
    past = [s for s in slots if s[0] <= now]
    if not past:
        raise ValueError("no Kp values in the answer")
    start, kp = max(past)
    kp_max = max(k for ts, k in slots if start <= ts < now + 24 * 3600)
    g = scale(kp)
    word = "storm" if g else "active" if round(kp) >= 4 else "quiet"
    return {"kp": round(kp, 1), "kp_max": round(kp_max, 1), "level": f"{LEVELS[word][lang]} {g}".strip(),
            "storm": scale(kp_max), "threshold": threshold, "aurora_likely": kp_max >= threshold}


def setup(api) -> None:
    @api.register_service("spaceweather")
    class SpaceWeatherService(api.Service):
        """Kp index and aurora alert, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Aurora alert from the planetary Kp index of the [NOAA Space Weather Prediction '
              'Center](https://www.swpc.noaa.gov/products/planetary-k-index), free and without an API '
              'key. Kp runs from 0 (quiet) to 9 (extreme geomagnetic storm); the higher it is, the '
              'farther south the northern lights can be seen.\n\n- **Threshold:** the Kp from which '
              'aurora is likely at your place. Empty = estimated from the latitude in the settings: '
              'about 6 in northern Germany, 7 in the south, 5 in Oslo. Even then you need a dark, '
              'clear sky and a view to the north.\n\nValues: `{spaceweather.kp}` (now), '
              '`{spaceweather.kp_max}` (highest value of the next 24 hours, forecast included), '
              '`{spaceweather.level}` (quiet, active or storm G1-G5), `{spaceweather.storm}` (G1-G5 '
              'of kp_max, empty below), `{spaceweather.threshold}` and `{spaceweather.aurora_likely}` '
              '(kp_max reaches the threshold). Template: **Aurora alert**; in the playlist, show it '
              'only with the condition `spaceweather.aurora_likely` **set**.',
            "de": 'Polarlicht-Alarm aus dem planetaren Kp-Index des [NOAA Space Weather Prediction '
              'Center](https://www.swpc.noaa.gov/products/planetary-k-index), kostenlos und ohne '
              'API-Key. Kp reicht von 0 (ruhig) bis 9 (extremer geomagnetischer Sturm); je höher, '
              'desto weiter im Süden sind Polarlichter zu sehen.\n\n- **Schwelle:** der Kp, ab dem '
              'Polarlicht bei dir wahrscheinlich ist. Leer = aus dem Breitengrad in den '
              'Einstellungen geschätzt: etwa 6 in Norddeutschland, 7 im Süden, 5 in Oslo. Auch dann '
              'brauchst du einen dunklen, klaren Himmel und freie Sicht nach Norden.\n\nWerte: '
              '`{spaceweather.kp}` (jetzt), `{spaceweather.kp_max}` (höchster Wert der nächsten 24 '
              'Stunden, mit Vorhersage), `{spaceweather.level}` (ruhig, aktiv oder Sturm G1-G5), '
              '`{spaceweather.storm}` (G1-G5 von kp_max, darunter leer), `{spaceweather.threshold}` '
              'und `{spaceweather.aurora_likely}` (kp_max erreicht die Schwelle). Vorlage: '
              '**Polarlicht-Alarm**; in der Playlist nur mit der Bedingung '
              '`spaceweather.aurora_likely` **gesetzt** zeigen.',
        }

        threshold: float | None = Field(None, ge=0, le=9,
                                        description="Kp from which aurora is likely; empty = from your latitude")
        lang: Lang = Field("en", description="language of the level text")
        interval: float = Field(1800, ge=300)  # Kp comes in 3-hour slots, the forecast twice a day

        async def fetch(self) -> dict[str, Any]:
            limit = self.threshold if self.threshold is not None else threshold_for(self.place()[0])
            return summarize(await api.get_json(URL), time.time(), limit, self.lang)
