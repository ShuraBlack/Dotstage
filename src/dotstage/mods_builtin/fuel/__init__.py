"""Fuel prices in Germany from Tankerkönig (https://creativecommons.tankerkoenig.de), data of the
MTS-K under CC BY 4.0, free API key.

Data (cheapest open station around a place): price (EUR/l), name, brand, street, place, dist (km),
open, level, color, count (open stations with a price) and _stations (list of {name, brand,
street, place, dist, price, open, level, color}, cheapest first). level ("cheap", "normal",
"expensive") is the lower, middle or upper third of the prices around, so the cheapest station is
always "cheap"; it tells the stations of _stations apart.
"""

from __future__ import annotations

from typing import Any, ClassVar, Literal
from urllib.parse import urlencode

from pydantic import Field, SecretStr

URL = "https://creativecommons.tankerkoenig.de/json/list.php"
COLORS = {"cheap": "#3ddc97", "normal": "#ffd166", "expensive": "#ff4d4d"}


def level_of(price: float, lo: float, hi: float) -> str:
    third = (hi - lo) / 3
    return "cheap" if price <= lo + third else "expensive" if price >= hi - third else "normal"


def summarize(payload: Any) -> dict[str, Any]:
    """Tankerkönig list.php (one fuel type) -> data keys, see the module docstring."""
    if not isinstance(payload, dict) or not payload.get("ok"):
        msg = payload.get("message") if isinstance(payload, dict) else None
        raise ValueError(f"Tankerkönig: {msg or 'unexpected answer'}")
    rows = []
    for s in payload.get("stations") or []:
        price = s.get("price") if isinstance(s, dict) else None
        # closed stations and stations without this fuel have price null or false
        if isinstance(price, int | float) and not isinstance(price, bool) and price > 0:
            rows.append({
                "name": str(s.get("name") or "").strip(), "brand": str(s.get("brand") or s.get("name") or "").strip(),
                "street": f"{s.get('street') or ''} {s.get('houseNumber') or ''}".strip(),
                "place": str(s.get("place") or "").strip(), "dist": s.get("dist"), "price": price,
                "open": bool(s.get("isOpen")),
            })
    if not rows:
        raise ValueError("no open station with this fuel in the radius")
    rows.sort(key=lambda r: (r["price"], r["dist"] or 0))
    lo, hi = rows[0]["price"], rows[-1]["price"]
    for r in rows:
        r["level"] = level_of(r["price"], lo, hi)
        r["color"] = COLORS[r["level"]]
    return {**rows[0], "count": len(rows), "_stations": rows}


def setup(api) -> None:
    @api.register_service("fuel")
    class FuelService(api.Service):
        """Cheapest fuel price around a place from Tankerkönig, see the module docstring for the
        keys."""

        help: ClassVar = {
            "en": 'Fuel prices of German petrol stations from '
              '[Tankerkönig](https://creativecommons.tankerkoenig.de). Data: MTS-K via Tankerkönig, '
              'licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).\n\n'
              '**API key:** request a free key on '
              '[creativecommons.tankerkoenig.de](https://creativecommons.tankerkoenig.de) and enter '
              'it below.\n\nEnter the coordinates of your place (right-click it in Google Maps), '
              'the **radius** in km (max. 25) and the fuel type. Prices change often, but '
              'Tankerkönig asks not to fetch more often than every 5 minutes.\n\nValues: '
              '`{fuel.price}` (EUR/l of the cheapest open station), `{fuel.brand}`, `{fuel.name}`, '
              '`{fuel.street}`, `{fuel.place}`, `{fuel.dist}` (km), `{fuel.open}`, `{fuel.count}` '
              'and the list `fuel._stations` (cheapest first, each with `level` cheap, normal or '
              'expensive and `color` compared to the others). Give the service the ID `fuel` to use '
              'the template **Fuel price**.',
            "de": 'Spritpreise deutscher Tankstellen von '
              '[Tankerkönig](https://creativecommons.tankerkoenig.de). Daten: MTS-K über '
              'Tankerkönig, Lizenz [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de).'
              '\n\n**API-Key:** auf [creativecommons.tankerkoenig.de]'
              '(https://creativecommons.tankerkoenig.de) kostenlos beantragen und unten '
              'eintragen.\n\nDie Koordinaten deines Orts (in Google Maps mit der rechten Maustaste '
              'anklicken), den **Umkreis** in km (max. 25) und die Sorte eintragen. Die Preise '
              'ändern sich oft, Tankerkönig bittet aber, höchstens alle 5 Minuten abzufragen.\n\n'
              'Werte: `{fuel.price}` (EUR/l der günstigsten offenen Tankstelle), `{fuel.brand}`, '
              '`{fuel.name}`, `{fuel.street}`, `{fuel.place}`, `{fuel.dist}` (km), `{fuel.open}`, '
              '`{fuel.count}` und die Liste `fuel._stations` (günstigste zuerst, jede mit `level` '
              'cheap, normal oder expensive und `color` im Vergleich zu den anderen). Mit der ID '
              '`fuel` passt die Vorlage **Spritpreis**.',
        }

        # not "api_key": UI field labels are shared, and that one already explains the DHL key
        tankerkoenig_key: SecretStr = Field(SecretStr(""), description="free key from creativecommons.tankerkoenig.de")
        latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
        longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
        search_radius: float = Field(5, gt=0, le=25, description="search radius in km")
        fuel: Literal["e5", "e10", "diesel"] = "e10"
        interval: float = Field(600, ge=300)

        async def fetch(self) -> dict[str, Any]:
            lat, lon = self.place()
            key = self.tankerkoenig_key.get_secret_value().strip()
            if not key:
                raise ValueError("no Tankerkönig API key (see help)")
            query = {"lat": lat, "lng": lon, "rad": self.search_radius,
                     "sort": "price", "type": self.fuel, "apikey": key}
            return summarize(await api.get_json(f"{URL}?{urlencode(query)}"))
