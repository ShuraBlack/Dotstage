"""Earthquakes from the USGS event catalog (earthquake.usgs.gov, free, no key), worldwide or within
a radius around your place.

Data of the strongest quake in the period: mag, place ("53 km E of Onagawa, Japan"), time (local,
"Thu 14:03"), ts (Unix time), depth (km) and distance (km from your place); latest_mag,
latest_place and latest_time for the newest one; count and _quakes (newest first, list of {mag,
place, time, ts, depth, distance, latitude, longitude}). Without a quake the values are empty and
count is 0. _home is [latitude, longitude] of your place, for the `quake_map` element.
"""

from __future__ import annotations

import time
import urllib.parse
from typing import Any, ClassVar

from pydantic import Field

from dotstage.i18n import Lang, strftime
from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import WorldMap, pulse
from dotstage.util import distance_km

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
# shortcut: only the newest 500 quakes count (about 120 KB); enough above magnitude 2.5 for a week
# worldwide. Page through the answer if users want small quakes over long periods.
LIMIT = 500
EMPTY = dict.fromkeys(("mag", "place", "time", "ts", "depth", "distance", "latitude", "longitude"), "")


class QuakeMap(WorldMap):
    """World map with the recent earthquakes: a dot each, waves around the strongest (big) and the
    newest one (small), and your place. w/h of 0 = to the parent's edge."""

    service: str = "quakes"
    quake_color: str = "#ff8a3d"
    strongest_color: str = "#ff3b30"

    def overlay(self, draw, size, now, data):
        rows = [q for q in data.get("_quakes") or [] if q.get("latitude") is not None]
        if not rows:
            return
        color, top = to_rgb(self.quake_color), max(rows, key=lambda q: q["mag"])
        for q in rows:
            draw.point(self.spot(size, q["latitude"], q["longitude"]), fill=(*color, 255))
        pulse(draw, *self.spot(size, rows[0]["latitude"], rows[0]["longitude"]), now / 1.5, 4, color)
        x, y = self.spot(size, top["latitude"], top["longitude"])
        color = to_rgb(self.strongest_color)
        for shift in (0, 0.5):  # two waves; a magnitude more = 2 pixels wider
            pulse(draw, x, y, now / 2 + shift, max(3, 2 * top["mag"] - 3), color)
        draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill=(*color, 255))


def quake(feature: Any, lat: float, lon: float, lang: str) -> dict[str, Any] | None:
    """One GeoJSON feature -> list entry; None without magnitude, time or position."""
    try:
        p, (qlon, qlat, depth) = feature["properties"], feature["geometry"]["coordinates"][:3]
        mag, ts = float(p["mag"]), p["time"] / 1000
    except (KeyError, TypeError, ValueError):
        return None
    return {"mag": round(mag, 1), "place": p.get("place") or "", "ts": ts,
            "time": strftime("%a %H:%M", lang, time.localtime(ts)), "depth": round(depth or 0),
            "distance": round(distance_km(lat, lon, qlat, qlon)),
            "latitude": round(qlat, 2), "longitude": round(qlon, 2)}


def summarize(answer: Any, lat: float, lon: float, lang: str = "en") -> dict[str, Any]:
    """USGS GeoJSON -> data keys, see the module docstring."""
    feats = answer.get("features") if isinstance(answer, dict) else None
    rows = sorted((q for f in feats or [] if (q := quake(f, lat, lon, lang))), key=lambda q: -q["ts"])
    top = max(rows, key=lambda q: q["mag"]) if rows else EMPTY
    latest = rows[0] if rows else EMPTY
    return {**top, "latest_mag": latest["mag"], "latest_place": latest["place"], "latest_time": latest["time"],
            "count": len(rows), "_quakes": rows, "_home": [lat, lon]}


def setup(api) -> None:
    api.register_node("quake_map")(QuakeMap)

    @api.register_service("quakes")
    class QuakesService(api.Service):
        """Recent earthquakes, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Recent earthquakes from the [USGS](https://earthquake.usgs.gov/earthquakes/map/) '
              'catalog, free and without an API key.\n\n- **Min. magnitude:** smaller quakes are left '
              'out; worldwide there are a few of 5+ every day.\n- **Radius:** only quakes within this '
              'many km of your place (the location from the settings, or latitude/longitude here); 0 = '
              'worldwide.\n- **Days:** how far back to look.\n\nValues of the strongest quake: '
              '`{quakes.mag}`, `{quakes.place}`, `{quakes.time}`, `{quakes.depth}` (km), '
              '`{quakes.distance}` (km from your place); of the newest: `{quakes.latest_mag}`, '
              '`{quakes.latest_place}`, `{quakes.latest_time}`; `{quakes.count}` and the list '
              '`quakes._quakes` (newest first, fields `mag`, `place`, `time`, `depth`, `distance`). '
              'Template: **Earthquake**; in the playlist, show it only with the condition '
              '`quakes.count` **greater than** 0.',
            "de": 'Aktuelle Erdbeben aus dem Katalog des '
              '[USGS](https://earthquake.usgs.gov/earthquakes/map/), kostenlos und ohne API-Key.\n\n'
              '- **Min. Magnitude:** kleinere Beben werden weggelassen; weltweit gibt es täglich ein '
              'paar ab 5.\n- **Umkreis:** nur Beben höchstens so viele km von deinem Ort (der Ort aus '
              'den Einstellungen oder Breiten-/Längengrad hier); 0 = weltweit.\n- **Tage:** wie weit '
              'zurück.\n\nWerte des stärksten Bebens: `{quakes.mag}`, `{quakes.place}`, '
              '`{quakes.time}`, `{quakes.depth}` (km), `{quakes.distance}` (km von deinem Ort); des '
              'neuesten: `{quakes.latest_mag}`, `{quakes.latest_place}`, `{quakes.latest_time}`; '
              '`{quakes.count}` und die Liste `quakes._quakes` (neueste zuerst, Felder `mag`, '
              '`place`, `time`, `depth`, `distance`). Ortsnamen kommen vom USGS auf Englisch. '
              'Vorlage: **Erdbeben**; in der Playlist nur mit der Bedingung `quakes.count` **größer '
              'als** 0 zeigen.',
        }

        min_magnitude: float = Field(4.5, ge=0, le=10)
        radius: int = Field(0, ge=0, le=20000, description="km around your place, 0 = worldwide")
        days: int = Field(1, ge=1, le=30, description="how far back")
        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        lang: Lang = Field("en", description="language of the day names")
        interval: float = Field(600, ge=60)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            since = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - self.days * 86400))
            query = {"format": "geojson", "eventtype": "earthquake", "orderby": "time", "limit": LIMIT,
                     "starttime": since, "minmagnitude": self.min_magnitude,
                     **({"latitude": lat, "longitude": lon, "maxradiuskm": self.radius} if self.radius else {})}
            return summarize(await api.get_json(f"{URL}?{urllib.parse.urlencode(query)}"), lat, lon, self.lang)
