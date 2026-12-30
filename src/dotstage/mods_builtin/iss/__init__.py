"""Where the International Space Station is right now, from wheretheiss.at (free, no key).

Data: latitude, longitude, altitude (km), speed (km/h), distance (km from your place, along the
ground), sunlit (the ISS is in sunlight), night (the sun is at least 6° below your horizon) and
visible (overhead and probably to be seen: within 1500 km, night at your place, ISS sunlit). For the
`iss_map` element: _home and _sun ([latitude, longitude] of your place and below the sun) and _north
(flying north; None until the second fetch).
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

from pydantic import Field, PrivateAttr

from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import WorldMap, pulse
from dotstage.util import EARTH_KM, distance_km

URL = "https://api.wheretheiss.at/v1/satellites/25544"
VISIBLE_KM = 1500
INCLINATION = math.radians(51.64)
ORBIT_S, DAY_S = 5574, 86164  # one orbit; one turn of the earth


def ground_track(lat: float, lon: float, north: bool, seconds: float) -> tuple[float, float]:
    """Where a circular orbit passes `seconds` after (before: negative) the given position."""
    def along(u: float) -> float:
        return math.atan2(math.cos(INCLINATION) * math.sin(u), math.cos(u))

    start = math.asin(max(-1.0, min(1.0, math.sin(math.radians(lat)) / math.sin(INCLINATION))))
    if not north:
        start = math.pi - start
    u = start + 2 * math.pi * seconds / ORBIT_S
    there = lon + math.degrees(along(u) - along(start)) - 360 * seconds / DAY_S
    return math.degrees(math.asin(math.sin(INCLINATION) * math.sin(u))), (there + 180) % 360 - 180


class IssMap(WorldMap):
    """World map with day and night, the ISS on its track (lights run ahead of it over the next orbit)
    and your place. w/h of 0 = to the parent's edge."""

    service: str = "iss"
    iss_color: str = "#ffffff"
    track_color: str = "#ffd27a"

    _track: tuple = PrivateAttr((None, []))  # (key, pixels: a quarter orbit behind, one ahead)

    def overlay(self, draw, size, now, data):
        lat, lon, north = (data.get(k) for k in ("latitude", "longitude", "_north"))
        if lat is None or lon is None:
            return
        if north is not None:
            key = (size, lat, lon, north)
            if self._track[0] != key:
                step = ORBIT_S / size[0] / 3
                spots = {n: self.spot(size, *ground_track(lat, lon, north, n * step))
                         for n in range(-size[0] * 3 // 4, size[0] * 3)}
                ahead = dict.fromkeys(p for n, p in spots.items() if n >= 0)
                behind = dict.fromkeys(p for n, p in reversed(spots.items()) if n < 0)
                self._track = (key, (list(ahead), list(behind)))
            color, (ahead, behind) = to_rgb(self.track_color), self._track[1]
            for i, p in enumerate(behind):
                draw.point(p, fill=(*color, round(130 * (1 - i / len(behind)))))
            for i, p in enumerate(ahead):  # a light every 12 pixels
                draw.point(p, fill=(*color, max(60, 230 - round((now * 8 - i) % 12 * 40))))
        x, y = self.spot(size, lat, lon)
        color = to_rgb(self.iss_color)
        pulse(draw, x, y, now / 1.5, 6, color)
        for dx in (-2, 2):  # solar panels
            draw.line((x + dx, y - 1, x + dx, y + 1), fill=(*to_rgb(self.track_color), 255))
        draw.line((x - 1, y, x + 1, y), fill=(*color, 255))


def summarize(pos: dict[str, Any], lat: float, lon: float, before: dict[str, Any] | None = None) -> dict[str, Any]:
    """wheretheiss.at satellite answer + your place (+ the answer before) -> data keys, see the module docstring."""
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
    # after a longer pause it may have turned around in between
    recent = before and 0 < (pos.get("timestamp") or 0) - (before.get("timestamp") or 0) <= 600
    return {
        "latitude": round(ilat, 2), "longitude": round(ilon, 2), "altitude": round(pos.get("altitude") or 0),
        "speed": round(pos.get("velocity") or 0), "distance": round(dist), "sunlit": sunlit, "night": night,
        "visible": dist <= VISIBLE_KM and night and sunlit,
        "_home": [lat, lon], "_sun": list(sun) if all(isinstance(v, int | float) for v in sun) else None,
        "_north": ilat > float(before["latitude"]) if recent else None,
    }


def setup(api) -> None:
    api.register_node("iss_map")(IssMap)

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
              'The API allows about one request per second; the ISS moves 8 km per second. Templates: '
              '**ISS** and **ISS on the world map** (element `iss_map`; the track appears after the second '
              'fetch). In the playlist, show the first only with the condition `iss.visible` **set**.',
            "de": 'Wo die Internationale Raumstation gerade ist, von '
              '[wheretheiss.at](https://wheretheiss.at), kostenlos und ohne API-Key.\n\n'
              '**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit der rechten '
              'Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
              'Längengrad.\n\nWerte: `{iss.latitude}`, `{iss.longitude}`, `{iss.altitude}` (km), '
              '`{iss.speed}` (km/h), `{iss.distance}` (km von deinem Ort), `{iss.night}`, '
              '`{iss.sunlit}` und `{iss.visible}`: true, solange die ISS höchstens 1500 km entfernt '
              'ist, es bei dir dunkel ist und die Station in der Sonne steht - ein grober Hinweis zum '
              'Hochschauen, keine genaue Überflugvorhersage. Die API erlaubt etwa eine Anfrage pro '
              'Sekunde; die ISS fliegt 8 km pro Sekunde. Vorlagen: **ISS** und **ISS auf der Weltkarte** (Element '
              '`iss_map`; die Bahn erscheint nach der zweiten Abfrage). Die erste in der Playlist nur mit '
              'der Bedingung `iss.visible` **gesetzt** zeigen.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        interval: float = Field(30, ge=5)

        _before: dict[str, Any] | None = PrivateAttr(None)

        async def fetch(self) -> dict[str, Any]:
            pos = await api.get_json(URL)
            out = summarize(pos, *self.place(), self._before)
            self._before = pos
            return out
