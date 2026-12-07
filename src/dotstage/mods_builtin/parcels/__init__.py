"""DHL parcel tracking via the "Shipment Tracking - Unified" API (free key from developer.dhl.com).

Data: parcels.count (not delivered yet), parcels.delivered_count, parcels.next ("Shoes: On the
way" for the most interesting parcel that is not delivered) and parcels._items (list of {label,
status, status_code, eta, color}; status_code is pre-transit, transit, delivered, failure or unknown).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import re
import urllib.error
from typing import Any, ClassVar

from pydantic import Field, SecretStr, field_validator, model_validator

from dotstage.i18n import Lang, strftime

URL = "https://api-eu.dhl.com/track/shipments?trackingNumber="
CALLS_PER_DAY = 250  # free plan; it also allows only one call every 5 seconds
STATUS = {
    "failure": ("Problem", "Problem", "#ff5a5a"),
    "transit": ("On the way", "Unterwegs", "#ffb224"),
    "pre-transit": ("Announced", "Angekündigt", "#5b9bff"),
    "unknown": ("Unknown", "Unbekannt", "#8a96ad"),
    "delivered": ("Delivered", "Zugestellt", "#3ddc97"),
}
ORDER = list(STATUS)  # most interesting first


def parse_shipment(payload: Any, label: str, lang: str = "en") -> dict[str, Any]:
    """DHL /track/shipments response -> {label, status, status_code, eta, color}."""
    shipments = payload.get("shipments") if isinstance(payload, dict) else None
    s = shipments[0] if isinstance(shipments, list) and shipments and isinstance(shipments[0], dict) else {}
    status = s.get("status") if isinstance(s.get("status"), dict) else {}
    code = status.get("statusCode") if status.get("statusCode") in STATUS else "unknown"
    eta = s.get("estimatedTimeOfDelivery") or (s.get("estimatedDeliveryTimeFrame") or {}).get("estimatedFrom")
    try:
        eta = strftime("%a %d.%m." if lang == "de" else "%a %m/%d",
                       lang, dt.datetime.fromisoformat(eta).astimezone().timetuple())
    except (TypeError, ValueError):
        eta = ""
    en, de, color = STATUS[code]
    return {"label": label, "status": de if lang == "de" else en, "status_code": code,
            "eta": "" if code == "delivered" else eta, "color": color}


def setup(api) -> None:
    @api.register_service("parcels")
    class ParcelsService(api.Service):
        """Status of DHL parcels: count, delivered_count, next, _items."""

        help: ClassVar = {
            "en": 'Tracks **DHL** parcels (DHL Paket, Express, eCommerce). You need a free API key:\n\n'
              '- Sign up on [developer.dhl.com](https://developer.dhl.com) and create an app under '
              '*My Apps* with the API **Shipment Tracking - Unified**.\n'
              '- Copy its **API Key** into the field below.\n\n'
              'Under **Parcels**, enter one tracking number per row, optionally with a name such as '
              '*Shoes*. The free plan allows 250 requests a day; each parcel costs one request per '
              'interval, so with the default 30 minutes up to 5 parcels fit. Delete delivered parcels '
              'to save requests. Then create a scene from the template **Parcels**.',
            "de": 'Verfolgt **DHL**-Sendungen (DHL Paket, Express, eCommerce). Dafür brauchst du einen '
              'kostenlosen API-Key:\n\n'
              '- Auf [developer.dhl.com](https://developer.dhl.com) registrieren und unter *My Apps* '
              'eine App mit der API **Shipment Tracking - Unified** anlegen.\n'
              '- Deren **API Key** unten eintragen.\n\n'
              'Unter **Sendungen** pro Zeile eine Sendungsnummer eintragen, optional mit einem Namen '
              'wie *Schuhe*. Der kostenlose Zugang erlaubt 250 Abfragen am Tag; jede Sendung kostet '
              'eine Abfrage pro Intervall, beim Standard von 30 Minuten passen also bis zu 5 Sendungen. '
              'Zugestellte Sendungen löschen spart Abfragen. Danach eine Szene aus der Vorlage '
              '**Pakete** anlegen.',
        }

        api_key: SecretStr = Field(SecretStr(""), description="from developer.dhl.com (see help)")
        parcels: dict[str, str] = Field(default_factory=dict, description="tracking number -> name (optional)")
        lang: Lang = Field("en", description="language of the status texts")
        interval: float = Field(1800, ge=300)

        @field_validator("parcels")
        @classmethod
        def _check(cls, value: dict[str, str]) -> dict[str, str]:
            out = {}
            for number, label in value.items():
                number = re.sub(r"\s+", "", number).upper()  # goes into the URL
                if not re.fullmatch(r"[A-Z0-9]{6,40}", number):
                    raise ValueError(f"not a tracking number (letters and digits only): {number!r}")
                out[number] = label.strip()
            return out

        @model_validator(mode="after")
        def _limit(self):
            calls = len(self.parcels) * 86400 / self.interval
            if calls > CALLS_PER_DAY:
                raise ValueError(f"{len(self.parcels)} parcels every {self.interval:.0f} s are {calls:.0f} "
                                 f"requests a day, DHL allows {CALLS_PER_DAY}: raise the interval")
            return self

        async def fetch(self) -> dict[str, Any]:
            key = self.api_key.get_secret_value().strip()
            if not key:
                raise ValueError("no DHL API key (see help)")
            items = []
            for i, (number, label) in enumerate(self.parcels.items()):
                if i:
                    await asyncio.sleep(5)  # free plan: one call every 5 seconds
                try:
                    payload = await api.get_json(URL + number, {"DHL-API-Key": key, "Accept": "application/json"})
                except urllib.error.HTTPError as e:
                    if e.code != 404:  # 404: DHL does not know the number (yet)
                        raise
                    payload = None
                items.append(parse_shipment(payload, label or number[-6:], self.lang))
            items.sort(key=lambda p: ORDER.index(p["status_code"]))
            active = [p for p in items if p["status_code"] != "delivered"]
            return {"count": len(active), "delivered_count": len(items) - len(active),
                    "next": f"{active[0]['label']}: {active[0]['status']}" if active else "",
                    "_items": items}
