"""Aircraft overhead from adsb.lol (ADS-B Exchange compatible API, free, no key, data under ODbL).

Data: flights.count (airborne aircraft in the radius) and the nearest one: flights.callsign,
flights.type (ICAO type code, e.g. A320), flights.altitude (m), flights.speed (km/h over ground),
flights.distance (km), flights.heading (degrees, 0 = north). Empty strings / None when the sky
is empty. Routes are left out: adsb.lol's routeset endpoint answers with an empty body.
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import Field

URL = "https://api.adsb.lol/v2/point"
FT, KT, NM = 0.3048, 1.852, 1.852  # -> m, km/h, km
EMPTY = {"callsign": "", "type": "", "altitude": None, "speed": None, "distance": None, "heading": None}


def _num(value: Any) -> float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def summarize(payload: Any) -> dict[str, Any]:
    """/v2/point answer -> count of airborne aircraft and the values of the nearest one."""
    items = payload.get("ac") if isinstance(payload, dict) else None
    # alt_baro is "ground" for taxiing planes; without dst there is no position
    air = [a for a in items or [] if isinstance(a, dict) and _num(a.get("alt_baro")) is not None
           and _num(a.get("dst")) is not None]
    if not air:
        return {"count": 0, **EMPTY}
    a = min(air, key=lambda a: a["dst"])
    speed, heading = _num(a.get("gs")), _num(a.get("track"))
    if heading is None:  # 0 is north
        heading = _num(a.get("true_heading"))
    return {
        "count": len(air),
        "callsign": str(a.get("flight") or a.get("r") or a.get("hex") or "").strip().upper(),
        "type": str(a.get("t") or ""),
        "altitude": max(0, round(a["alt_baro"] * FT)),
        "speed": round(speed * KT) if speed is not None else None,
        "distance": round(a["dst"] * NM, 1),
        "heading": round(heading) if heading is not None else None,
    }


def setup(api) -> None:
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
              'Template: **Plane overhead**; in the playlist, show it only with the condition '
              '`flights.count > 0`.',
            "de": 'Flugzeuge über dir, von [adsb.lol](https://adsb.lol): kostenlos, ohne Key, Daten '
              'unter der [ODbL](https://opendatacommons.org/licenses/odbl/) (© adsb.lol-Mitwirkende).'
              '\n\n**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit der '
              'rechten Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
              'Längengrad.\n\n- **Radius:** in km; Flugzeuge am Boden zählen nicht.\n- Einheiten: '
              'Höhe in m, Geschwindigkeit in km/h, Entfernung in km.\n\nWerte: `{flights.count}` '
              'und das nächste Flugzeug: `{flights.callsign}`, `{flights.type}` (z. B. A320), '
              '`{flights.altitude}`, `{flights.speed}`, `{flights.distance}`, `{flights.heading}`. '
              'Vorlage: **Flugzeug über dir**; in der Playlist nur mit der Bedingung '
              '`flights.count > 0` zeigen.',
        }

        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        radius_km: float = Field(15, gt=0, le=460, description="around the place (API maximum: 250 nm)")
        interval: float = Field(15, ge=10)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            nm = round(self.radius_km / NM, 1)
            return summarize(await api.get_json(f"{URL}/{lat}/{lon}/{nm}"))
