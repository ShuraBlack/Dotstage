"""Where the International Space Station is right now, from wheretheiss.at (free, no key).

Data: latitude, longitude, altitude (km), speed (km/h), distance (km from your place, along the
ground), sunlit (the ISS is in sunlight), night (the sun is at least 6° below your horizon) and
visible (overhead and probably to be seen: within 1500 km, night at your place, ISS sunlit). For the
`iss_map` element: _home and _sun ([latitude, longitude] of your place and below the sun) and _north
(flying north; None until the second fetch).
"""

from __future__ import annotations

import math
from operator import itemgetter
from typing import Any, ClassVar

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr

from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import NORTH, SOUTH, WorldMap, pulse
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


TILT = math.radians(25)  # seen from the north, so the missing ice at the south pole stays hidden
ORBIT_R = 1.12  # in earth radii; the real 1.07 would stick to the globe


class IssGlobe(WorldMap):
    """The turning earth with day and night, your place and the ISS on its orbit around it.
    w/h of 0 = to the parent's edge."""

    service: str = "iss"
    iss_color: str = "#ffffff"
    track_color: str = "#ffd27a"
    speed: float = Field(12, ge=0, le=90, description="degrees per second")

    _view: tuple = PrivateAttr((None, None, None))  # (diameter, texel per pixel, shaded disc)
    _tex: tuple = PrivateAttr((None, ()))  # (map picture, its bands with every row twice)
    _orbit: tuple = PrivateAttr((None, []))  # (key, positions over one orbit)

    def _globe(self, d: int, turn: int, sun: Any) -> Image.Image:
        """The earth, d pixels wide, with the longitude `turn` in the middle."""
        if self._view[0] != d:
            texel, disc = [], Image.new("L", (d, d))
            for j in range(d):
                for i in range(d):
                    x, y = (2 * i + 1) / d - 1, 1 - (2 * j + 1) / d
                    z = math.sqrt(max(0.0, 1 - x * x - y * y))
                    lat = math.degrees(math.asin(max(-1.0, min(1.0, y * math.cos(TILT) + z * math.sin(TILT)))))
                    lon = math.degrees(math.atan2(x, z * math.cos(TILT) - y * math.sin(TILT)))
                    row = max(0, min(NORTH - SOUTH - 1, int(NORTH - lat)))
                    texel.append(row * 720 + int(lon + 180) % 360)
                    if x * x + y * y <= 1:
                        disc.putpixel((i, j), round(255 * (0.45 + 0.55 * z)))  # darker at the rim
            self._view = (d, itemgetter(*texel), disc)
        self._world((180, 72), sun)
        if self._tex[0] is not self._map[1]:
            flat = self._map[1].convert("RGB").resize((360, NORTH - SOUTH), Image.Resampling.BILINEAR)
            wide = Image.new("RGB", (720, flat.height))  # twice, so a turned row needs no wrap-around
            wide.paste(flat, (0, 0))
            wide.paste(flat, (360, 0))
            self._tex = (self._map[1], [band.tobytes() for band in wide.split()])
        pick, disc = self._view[1:]
        img = Image.merge("RGB", [Image.frombytes("L", (d, d), bytes(pick(band[turn:]))) for band in self._tex[1]])
        img = Image.composite(img, Image.new("RGB", (d, d)), disc)
        img.putalpha(disc.point(lambda v: 255 if v else 0))
        return img

    def render(self, size, now, data):
        w, h = size
        r = max(3, int((min(w, h) / 2 - 1) / ORBIT_R))
        turn = int(-now * self.speed) % 360  # eastwards, like the real one
        img = Image.new("RGBA", size)
        img.paste(self._globe(2 * r, turn, data.get("_sun")), (w // 2 - r, h // 2 - r))
        top = Image.new("RGBA", size)  # blended over the globe
        self._marks(ImageDraw.Draw(top), size, r, turn, now, data)
        img.alpha_composite(top)
        return img

    def _marks(self, draw: ImageDraw.ImageDraw, size: tuple[int, int], r: int, turn: int, now: float,
               data: dict[str, Any]) -> None:
        """Your place, the orbit and the ISS."""
        w, h = size

        def spot(lat: float, lon: float, height: float) -> tuple[float, float] | None:
            """Pixel of a place; None behind the globe."""
            lat, lon = math.radians(lat), math.radians(lon - turn)
            x = height * math.cos(lat) * math.sin(lon)
            y = height * (math.sin(lat) * math.cos(TILT) - math.cos(lat) * math.cos(lon) * math.sin(TILT))
            z = math.sin(lat) * math.sin(TILT) + math.cos(lat) * math.cos(lon) * math.cos(TILT)
            return None if z < 0 and x * x + y * y < 1 else (w // 2 + r * x, h // 2 - r * y)

        if (home := data.get("_home")) and (p := spot(*home, 1)):
            color = to_rgb(self.home_color)
            pulse(draw, *p, now / 2, 4, color)
            draw.point(p, fill=(*color, 255))
        lat, lon, north = (data.get(k) for k in ("latitude", "longitude", "_north"))
        if lat is None or lon is None:
            return
        color = to_rgb(self.track_color)
        if north is not None:
            if self._orbit[0] != (lat, lon, north):
                # the orbit as it hangs in space now, so without the turn of the earth
                self._orbit = ((lat, lon, north), [
                    (a, b + 360 * t / DAY_S) for t in range(0, ORBIT_S, ORBIT_S // 120)
                    for a, b in [ground_track(lat, lon, north, t)]])
            for i, place in enumerate(self._orbit[1]):
                if p := spot(*place, ORBIT_R):
                    draw.point(p, fill=(*color, max(70, 230 - round((now * 8 - i) % 12 * 40))))
        if p := spot(lat, lon, ORBIT_R):
            x, y = round(p[0]), round(p[1])
            pulse(draw, x, y, now / 1.5, 5, to_rgb(self.iss_color))
            for dx in (-2, 2):
                draw.line((x + dx, y - 1, x + dx, y + 1), fill=(*color, 255))
            draw.line((x - 1, y, x + 1, y), fill=(*to_rgb(self.iss_color), 255))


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
    api.register_node("iss_globe")(IssGlobe)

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
              '**ISS**, **ISS on the world map** (element `iss_map`) and **ISS around the globe** '
              '(`iss_globe`; the track appears after the second '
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
              'Sekunde; die ISS fliegt 8 km pro Sekunde. Vorlagen: **ISS**, **ISS auf der Weltkarte** (Element '
              '`iss_map`) und **ISS um den Globus** (`iss_globe`; die Bahn erscheint nach der zweiten Abfrage). Die erste in der Playlist nur mit '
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
