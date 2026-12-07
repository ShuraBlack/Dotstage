"""Official weather warnings of the German Weather Service (DWD) for a place in Germany, via Bright
Sky (https://brightsky.dev), free and without a key.

Data: active (bool), count, severity ("minor", "moderate", "severe", "extreme", "" without a
warning), level (0-4), event (e.g. "FROST"; "NO WARNINGS" without one), headline, description,
color (DWD color of the level), until (end of the worst warning: "11:00" today, else
"06.12. 11:00"), location and _alerts (list of {event, headline, severity, level, color, until},
worst first).
"""

from __future__ import annotations

import datetime as dt
import time
import urllib.error
from typing import Any, ClassVar

from pydantic import Field

from dotstage.i18n import Lang

URL = "https://api.brightsky.dev/alerts"
SEVERITY = ("", "minor", "moderate", "severe", "extreme")  # index = level
# DWD warning levels: yellow, orange, red, violet
COLORS = ("#3ddc97", "#ffd60a", "#ff8c00", "#ff2a2a", "#c040ff")
NONE = {"en": "NO WARNINGS", "de": "KEINE WARNUNG"}


def _epoch(iso: Any) -> float | None:
    try:
        return dt.datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return None


def _clock(ts: float | None, now: float) -> str:
    if ts is None:
        return ""
    d = dt.datetime.fromtimestamp(ts)
    return d.strftime("%H:%M") if d.date() == dt.datetime.fromtimestamp(now).date() else d.strftime("%d.%m. %H:%M")


def _text(a: dict, key: str, lang: str) -> str:
    return " ".join(str(a.get(f"{key}_{lang}") or a.get(f"{key}_en") or "").split())  # one line


def summarize(payload: Any, now: float, lang: str = "en") -> dict[str, Any]:
    """Bright Sky /alerts -> data keys, see the module docstring."""
    alerts = []
    for a in payload.get("alerts") or [] if isinstance(payload, dict) else []:
        if not isinstance(a, dict) or a.get("status") not in (None, "actual"):
            continue  # test messages
        expires = _epoch(a.get("expires"))
        if a.get("response_type") == "allclear" or (expires is not None and expires <= now):
            continue
        severity = a.get("severity") if a.get("severity") in SEVERITY[1:] else "minor"
        level = SEVERITY.index(severity)
        alerts.append({
            "event": _text(a, "event", lang).upper(), "headline": _text(a, "headline", lang),
            "description": _text(a, "description", lang), "severity": severity, "level": level,
            "color": COLORS[level], "until": _clock(expires, now),
            "_order": (-level, _epoch(a.get("onset")) or 0),
        })
    alerts.sort(key=lambda a: a.pop("_order"))
    top = alerts[0] if alerts else {"event": NONE.get(lang, NONE["en"]), "headline": "", "description": "",
                                     "severity": "", "level": 0, "color": COLORS[0], "until": ""}
    location = payload.get("location") if isinstance(payload, dict) else None
    return {
        **top, "active": bool(alerts), "count": len(alerts),
        "location": str(location.get("name") or "") if isinstance(location, dict) else "",
        "_alerts": [{k: v for k, v in a.items() if k != "description"} for a in alerts],
    }


def setup(api) -> None:
    @api.register_service("weather_warnings")
    class WeatherWarningsService(api.Service):
        """Official DWD weather warnings for a place in Germany via Bright Sky, see the module
        docstring for the keys."""

        help: ClassVar = {
            "en": 'Official weather warnings of the German Weather Service '
              '([DWD](https://www.dwd.de)) for your place, via [Bright Sky](https://brightsky.dev), '
              'free and without an API key. Germany only.\n\nEnter the coordinates of your place '
              '(right-click it in Google Maps). The worst current warning comes first.\n\nValues: '
              '`{weather_warnings.active}` (true while there is a warning), '
              '`{weather_warnings.count}`, `{weather_warnings.severity}` (minor, moderate, severe, '
              'extreme), `{weather_warnings.level}` (0-4), `{weather_warnings.event}`, '
              '`{weather_warnings.headline}`, `{weather_warnings.description}`, '
              '`{weather_warnings.color}` (DWD color of the level), `{weather_warnings.until}`, '
              '`{weather_warnings.location}` and the list `weather_warnings._alerts`.\n\nGive the '
              'service the ID `weather_warnings` to use the template **Weather warning**. To show '
              'it only when there is a warning, give the scene the playlist condition '
              '`weather_warnings.active` **set**.',
            "de": 'Amtliche Unwetterwarnungen des Deutschen Wetterdienstes '
              '([DWD](https://www.dwd.de)) für deinen Ort, über [Bright Sky](https://brightsky.dev), '
              'kostenlos und ohne API-Key. Nur für Deutschland.\n\nDie Koordinaten deines Orts '
              'eintragen (in Google Maps mit der rechten Maustaste anklicken). Die schwerste '
              'aktuelle Warnung kommt zuerst.\n\nWerte: `{weather_warnings.active}` (true, solange '
              'eine Warnung besteht), `{weather_warnings.count}`, `{weather_warnings.severity}` '
              '(minor, moderate, severe, extreme), `{weather_warnings.level}` (0-4), '
              '`{weather_warnings.event}`, `{weather_warnings.headline}`, '
              '`{weather_warnings.description}`, `{weather_warnings.color}` (DWD-Farbe der Stufe), '
              '`{weather_warnings.until}`, `{weather_warnings.location}` und die Liste '
              '`weather_warnings._alerts`.\n\nMit der ID `weather_warnings` passt die Vorlage '
              '**Wetterwarnung**. Damit sie nur bei einer Warnung erscheint, der Szene die '
              'Playlist-Bedingung `weather_warnings.active` **gesetzt** geben.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        lang: Lang = Field("en", description="language of the warning texts")
        interval: float = Field(600, ge=120)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            try:
                data = await api.get_json(f"{URL}?lat={lat}&lon={lon}")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise ValueError("this place is not covered by the DWD (Germany only)") from None
                raise
            return summarize(data, time.time(), self.lang)
