"""Day-ahead electricity prices for Germany or Austria from aWATTar (no key).

Data (ct/kWh, with the optional surcharge and VAT): now, min, max (of the coming 24 h),
cheapest_at ("HH:00", local time), level ("cheap", "normal", "expensive": lower, middle or upper
third of the coming 24 h), color and _hours (list of {hour: "HH", price} from the current hour on).
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any, ClassVar, Literal

from pydantic import Field

COLORS = {"cheap": "#3ddc97", "normal": "#ffd166", "expensive": "#ff4d4d"}


def level_of(price: float, lo: float, hi: float) -> str:
    third = (hi - lo) / 3
    return "cheap" if price <= lo + third else "expensive" if price >= hi - third else "normal"


def summarize(payload: Any, now: float, surcharge: float = 0, vat: float = 0) -> dict[str, Any]:
    """aWATTar /v1/marketdata -> data keys. Slots shorter than an hour are averaged per hour."""
    hours: dict[int, list[float]] = {}
    items = payload.get("data") if isinstance(payload, dict) else None
    for d in items if isinstance(items, list) else []:
        if not isinstance(d, dict):
            continue
        start, price = d.get("start_timestamp"), d.get("marketprice")
        if isinstance(start, int | float) and isinstance(price, int | float):
            hours.setdefault(int(start // 3_600_000) * 3600, []).append(price)
    # EUR/MWh -> ct/kWh is / 10
    rows = [(ts, round((sum(p) / len(p) / 10 + surcharge) * (1 + vat / 100), 2))
            for ts, p in sorted(hours.items()) if ts + 3600 > now][:24]
    if not rows:
        raise ValueError("no prices for the coming hours")
    prices = [p for _, p in rows]
    lo, hi, current = min(prices), max(prices), prices[0]
    cheapest = rows[prices.index(lo)][0]
    level = level_of(current, lo, hi)
    return {
        "now": current, "min": lo, "max": hi, "level": level, "color": COLORS[level],
        "cheapest_at": dt.datetime.fromtimestamp(cheapest).strftime("%H:00"),
        "_hours": [{"hour": dt.datetime.fromtimestamp(ts).strftime("%H"), "price": p} for ts, p in rows],
    }


def setup(api) -> None:
    @api.register_service("energy")
    class EnergyService(api.Service):
        """Electricity price now, min/max and cheapest hour of the coming 24 h, see the module
        docstring for the keys."""

        help: ClassVar = {
            "en": 'Hourly day-ahead electricity prices (EPEX spot) for Germany or Austria from '
              '[aWATTar](https://www.awattar.de/services/api), free and without an API key. '
              'Prices for the next day come out around 14:00.\n\nThe exchange price is shown in '
              'ct/kWh. To get closer to your real price with a dynamic tariff, add your grid fees, '
              'taxes and levies as **Surcharge** (ct/kWh, net) and set **VAT** (19 in Germany, 20 '
              'in Austria).\n\nValues: `{energy.now}`, `{energy.min}`, `{energy.max}`, '
              '`{energy.cheapest_at}`, `{energy.level}` (cheap, normal, expensive), '
              '`{energy.color}` and the list `energy._hours` for a `graph` (field `price`). Give the '
              'service the ID `energy` to use the template **Electricity price**.',
            "de": 'Stündliche Day-Ahead-Strompreise (EPEX Spot) für Deutschland oder Österreich von '
              '[aWATTar](https://www.awattar.de/services/api), kostenlos und ohne API-Key. Die '
              'Preise für den nächsten Tag kommen gegen 14 Uhr.\n\nGezeigt wird der Börsenpreis in '
              'ct/kWh. Um mit einem dynamischen Tarif näher an deinen echten Preis zu kommen, '
              'Netzentgelte, Steuern und Umlagen als **Aufschlag** (ct/kWh, netto) eintragen und '
              '**MwSt.** setzen (19 in Deutschland, 20 in Österreich).\n\nWerte: `{energy.now}`, '
              '`{energy.min}`, `{energy.max}`, `{energy.cheapest_at}`, `{energy.level}` (cheap, '
              'normal, expensive), `{energy.color}` und die Liste `energy._hours` für einen `graph` '
              '(Feld `price`). Mit der ID `energy` passt die Vorlage **Strompreis**.',
        }

        country: Literal["de", "at"] = "de"
        surcharge: float = Field(0, ge=0, le=100, description="ct/kWh, net, added to the exchange price")
        vat: float = Field(0, ge=0, le=50, description="% on top, e.g. 19")
        interval: float = Field(900, ge=300)

        async def fetch(self) -> dict[str, Any]:
            data = await api.get_json(f"https://api.awattar.{self.country}/v1/marketdata")
            return summarize(data, time.time(), self.surcharge, self.vat)
