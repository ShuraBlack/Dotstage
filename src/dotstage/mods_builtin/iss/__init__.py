"""Where the International Space Station is right now, from wheretheiss.at (free, no key).

Data: latitude, longitude, altitude (km), speed (km/h), distance (km from your place, along the
ground), sunlit (the ISS is in sunlight), night (the sun is at least 6° below your horizon) and
visible (overhead and probably to be seen: within 1500 km, night at your place, ISS sunlit).
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

from pydantic import Field

URL = "https://api.wheretheiss.at/v1/satellites/25544"
EARTH_KM = 6371.0
VISIBLE_KM = 1500


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(min(1.0, a)))


def summarize(pos: dict[str, Any], lat: float, lon: float) -> dict[str, Any]:
    """wheretheiss.at satellite answer + your place -> data keys, see the module docstring."""
    try:
        ilat, ilon = float(pos["latitude"]), float(pos["longitude"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("no ISS position in the answer") from None
    dist = distance_km(lat, lon, ilat, ilon)
    # shortcut: rough visibility from the subsolar point (sun more than 96° away = civil twilight over)
    # instead of real pass predictions with elevation; use a TLE library if users want pass times.
    sun = (pos.get("solar_lat"), pos.get("solar_lon"))
    night = all(isinstance(v, int | float) for v in sun) and distance_km(lat, lon, *sun) > math.radians(96) * EARTH_KM
    sunlit = pos.get("visibility") == "daylight"
    return {
        "latitude": round(ilat, 2), "longitude": round(ilon, 2), "altitude": round(pos.get("altitude") or 0),
        "speed": round(pos.get("velocity") or 0), "distance": round(dist), "sunlit": sunlit, "night": night,
        "visible": dist <= VISIBLE_KM and night and sunlit,
    }


def setup(api) -> None:
    @api.register_service("iss")
    class IssService(api.Service):
        """Current ISS position and its distance to your place, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Where the International Space Station is right now, from '
              '[wheretheiss.at](https://wheretheiss.at), free and without an API key.\n\n**Finding '
              'your coordinates:** right-click your place in [Google Maps](https://www.google.com/'
              'maps); the first menu entry shows latitude and longitude.\n\nValues: '
              '`{iss.latitude}`, `{iss.longitude}`, `{iss.altitude}` (km), `{iss.speed}` (km/h), '
              '`{iss.distance}` (km from your place), `{iss.night}`, `{iss.sunlit}` and '
              '`{iss.visible}`: true while the ISS is within 1500 km, it is dark at your place and '
              'the station is in sunlight - a rough hint to look up, not an exact pass prediction. '
              'The API allows about one request per second; the ISS moves 8 km per second. Template: '
              '**ISS**; in the playlist, show it only with the condition `iss.visible` **set**.',
            "de": 'Wo die Internationale Raumstation gerade ist, von '
              '[wheretheiss.at](https://wheretheiss.at), kostenlos und ohne API-Key.\n\n'
              '**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit der rechten '
              'Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
              'Längengrad.\n\nWerte: `{iss.latitude}`, `{iss.longitude}`, `{iss.altitude}` (km), '
              '`{iss.speed}` (km/h), `{iss.distance}` (km von deinem Ort), `{iss.night}`, '
              '`{iss.sunlit}` und `{iss.visible}`: true, solange die ISS höchstens 1500 km entfernt '
              'ist, es bei dir dunkel ist und die Station in der Sonne steht - ein grober Hinweis zum '
              'Hochschauen, keine genaue Überflugvorhersage. Die API erlaubt etwa eine Anfrage pro '
              'Sekunde; die ISS fliegt 8 km pro Sekunde. Vorlage: **ISS**; in der Playlist nur mit der '
              'Bedingung `iss.visible` **gesetzt** zeigen.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        interval: float = Field(30, ge=5)

        async def fetch(self) -> dict[str, Any]:
            return summarize(await api.get_json(URL), *self.place())
