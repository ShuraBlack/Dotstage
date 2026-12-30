"""Aircraft overhead from adsb.lol (ADS-B Exchange compatible API, free, no key, data under ODbL).

Data: flights.count (airborne aircraft in the radius) and the nearest one: flights.callsign,
flights.type (ICAO type code, e.g. A320), flights.altitude (m), flights.speed (km/h over ground),
flights.distance (km), flights.heading (degrees, 0 = north). Empty strings / None when the sky
is empty. Routes are left out: adsb.lol's routeset endpoint answers with an empty body.
For the `flight_sky` element: radius (km), _aircraft (nearest first: km east and north of the place,
heading, speed, ts of the position); sunrise_h and sunset_h color the `sky` element behind it.
"""

from __future__ import annotations

import math
import time
from typing import Any, ClassVar

from PIL import Image, ImageDraw
from pydantic import Field

from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import LiveNode, pulse
from dotstage.sun import sun_times

URL = "https://api.adsb.lol/v2/point"
FT, KT, NM = 0.3048, 1.852, 1.852  # -> m, km/h, km
EMPTY = {"callsign": "", "type": "", "altitude": None, "speed": None, "distance": None, "heading": None}


SS = 4  # planes are drawn at 4x and scaled down, so they glide instead of jumping from pixel to pixel
MAX_PLANES = 40
# seen from above, nose up; the left half mirrors it
HALF = [(0, -4.2), (0.6, -3), (0.6, -1), (4.2, 1.4), (4.2, 2.1), (0.6, 0.9), (0.5, 3), (1.8, 4), (1.8, 4.6), (0, 4.2)]
PLANE = HALF + [(-x, y) for x, y in reversed(HALF)]


def _num(value: Any) -> float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def aircraft(a: dict[str, Any], now: float) -> dict[str, Any]:
    """One adsb.lol entry -> where it is seen from the place, for flight_sky."""
    way = math.radians(a["dir"])
    speed, heading = _num(a.get("gs")), _heading(a)
    return {"east": round(a["dst"] * NM * math.sin(way), 2), "north": round(a["dst"] * NM * math.cos(way), 2),
            "heading": heading, "speed": speed and round(speed * KT), "ts": now - (_num(a.get("seen_pos")) or 0)}


def _heading(a: dict[str, Any]) -> float | None:
    track = _num(a.get("track"))  # 0 is north
    return track if track is not None else _num(a.get("true_heading"))


def summarize(payload: Any) -> dict[str, Any]:
    """/v2/point answer -> count of airborne aircraft and the values of the nearest one."""
    items = payload.get("ac") if isinstance(payload, dict) else None
    # alt_baro is "ground" for taxiing planes; without dst there is no position
    air = [a for a in items or [] if isinstance(a, dict) and _num(a.get("alt_baro")) is not None
           and _num(a.get("dst")) is not None]
    if not air:
        return {"count": 0, **EMPTY, "_aircraft": []}
    air.sort(key=lambda a: a["dst"])
    a, now = air[0], time.time()
    speed, heading = _num(a.get("gs")), _heading(a)
    return {
        "count": len(air),
        "callsign": str(a.get("flight") or a.get("r") or a.get("hex") or "").strip().upper(),
        "type": str(a.get("t") or ""),
        "altitude": max(0, round(a["alt_baro"] * FT)),
        "speed": round(speed * KT) if speed is not None else None,
        "distance": round(a["dst"] * NM, 1),
        "heading": round(heading) if heading is not None else None,
        "_aircraft": [aircraft(p, now) for p in air[:MAX_PLANES] if _num(p.get("dir")) is not None],
    }


class FlightSky(LiveNode):
    """The sky above you, north at the top: you in the middle, the aircraft around you fly on between
    two fetches, the nearest one in its own color; the ring is the service's radius. Transparent, put
    e.g. a `sky` element behind it. w/h of 0 = to the parent's edge."""

    service: str = "flights"
    plane_color: str = "#e8eef8"
    nearest_color: str = "#ffd27a"
    home_color: str = "#3ddc97"
    ring_color: str = "#ffffff30"

    def render(self, size, now, data):
        w, h = size
        cx, cy, reach = w / 2, h / 2, min(w, h) / 2 - 1
        scale = reach / (data.get("radius") or 15)  # pixels per km
        img = Image.new("RGBA", size)
        draw = ImageDraw.Draw(img)
        draw.ellipse((cx - reach, cy - reach, cx + reach, cy + reach), outline=self.ring_color)
        planes = data.get("_aircraft") or []
        for group, color in ((planes[1:], self.plane_color), (planes[:1], self.nearest_color)):
            if not group:
                continue
            mask = Image.new("L", (w * SS, h * SS))
            pen = ImageDraw.Draw(mask)
            for p in group:
                self._plane(pen, p, cx, cy, scale)
            layer = Image.new("RGBA", size, (*to_rgb(color), 0))
            layer.putalpha(mask.reduce(SS).point(lambda v: min(255, v * 5 // 4)))
            img.alpha_composite(layer)
        draw = ImageDraw.Draw(img)
        home = to_rgb(self.home_color)
        pulse(draw, int(cx), int(cy), now / 2, 5, home)
        draw.point((int(cx), int(cy)), fill=(*home, 255))
        return img

    @staticmethod
    def _plane(pen: ImageDraw.ImageDraw, p: dict[str, Any], cx: float, cy: float, scale: float) -> None:
        way = math.radians(p["heading"] or 0)
        sin, cos = math.sin(way), math.cos(way)
        # without a time (sample data) it stands still
        flown = (p["speed"] or 0) / 3600 * max(0.0, time.time() - p["ts"]) if p.get("ts") else 0
        x, y = cx + (p["east"] + flown * sin) * scale, cy - (p["north"] + flown * cos) * scale
        if not (-20 < x < 2 * cx + 20 and -20 < y < 2 * cy + 20):
            return  # flown out of the picture
        if p["heading"] is None:
            pen.ellipse([(v - 1.5) * SS for v in (x, y)] + [(v + 1.5) * SS for v in (x, y)], fill=255)
            return
        if p["speed"]:
            for i in range(5):  # contrail, fading
                a, b = 4 + 2 * i, 6 + 2 * i
                pen.line([(x - a * sin) * SS, (y + a * cos) * SS, (x - b * sin) * SS, (y + b * cos) * SS],
                         fill=90 - 17 * i, width=SS)
        pen.polygon([((x + px * cos - py * sin) * SS, (y + px * sin + py * cos) * SS) for px, py in PLANE], fill=255)


def setup(api) -> None:
    api.register_node("flight_sky")(FlightSky)

    @api.register_service("flights")
    class FlightsService(api.Service):
        """Aircraft near a place: count and the nearest one's callsign, type, altitude (m),
        speed (km/h), distance (km), heading (degrees)."""

        help: ClassVar = {
            "en": 'Aircraft overhead, from [adsb.lol](https://adsb.lol): free, no key, data under the '
              '[ODbL](https://opendatacommons.org/licenses/odbl/) (© adsb.lol contributors).\n\n'
              '**Finding your coordinates:** right-click your place in [Google '
              'Maps](https://www.google.com/maps); the first menu entry shows latitude and '
              'longitude.\n\n- **Radius:** in km; planes on the ground are not counted.\n- Units: '
              'altitude in m, speed in km/h, distance in km.\n\nValues: `{flights.count}` and the '
              'nearest aircraft: `{flights.callsign}`, `{flights.type}` (e.g. A320), '
              '`{flights.altitude}`, `{flights.speed}`, `{flights.distance}`, `{flights.heading}`. '
              'Templates: **Plane overhead** and **Sky with planes** (element `flight_sky`: north is at the '
              'top, you are in the middle); in the playlist, show them only with the condition '
              '`flights.count > 0`.',
            "de": 'Flugzeuge über dir, von [adsb.lol](https://adsb.lol): kostenlos, ohne Key, Daten '
              'unter der [ODbL](https://opendatacommons.org/licenses/odbl/) (© adsb.lol-Mitwirkende).'
              '\n\n**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit der '
              'rechten Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
              'Längengrad.\n\n- **Radius:** in km; Flugzeuge am Boden zählen nicht.\n- Einheiten: '
              'Höhe in m, Geschwindigkeit in km/h, Entfernung in km.\n\nWerte: `{flights.count}` '
              'und das nächste Flugzeug: `{flights.callsign}`, `{flights.type}` (z. B. A320), '
              '`{flights.altitude}`, `{flights.speed}`, `{flights.distance}`, `{flights.heading}`. '
              'Vorlagen: **Flugzeug über dir** und **Himmel mit Flugzeugen** (Element `flight_sky`: Norden '
              'ist oben, du bist in der Mitte); in der Playlist nur mit der Bedingung '
              '`flights.count > 0` zeigen.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        radius_km: float = Field(15, gt=0, le=460, description="around the place (API maximum: 250 nm)")
        interval: float = Field(15, ge=10)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            nm = round(self.radius_km / NM, 1)
            out = summarize(await api.get_json(f"{URL}/{lat}/{lon}/{nm}"))
            t = time.localtime()
            sun = sun_times(t.tm_yday, lat, lon, t.tm_gmtoff or 0)
            return {**out, "radius": self.radius_km, **{f"{k}_h": round(v / 60, 2) for k, v in sun.items()}}
