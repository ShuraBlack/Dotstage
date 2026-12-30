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

from PIL import Image, ImageDraw
from pydantic import Field, SecretStr, field_validator, model_validator

from dotstage.i18n import Lang, strftime
from dotstage.nodes.live import LiveNode, skyline, sprite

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


VAN = ("#########....", "#########oo..", "#########ooo.", "#############", "#############", ".ww#####ww##.", ".ww.....ww...")
DEPOT = ("....####....", "..########..", "############", "############", "#dddddddddd#", "#dddddddddd#", "#dddddddddd#",
         "#dddddddddd#", "#dddddddddd#")
HOME = (".....#.....", "...#####...", ".#########.", "###########", ".wwwwwwwww.", ".wyywwwddw.", ".wyywwwddw.",
        ".wwwwwwddw.", ".wwwwwwddw.")
TRIP = 12  # seconds from the depot to the house


class DeliveryView(LiveNode):
    """The parcel of {parcels.next} on its way: it is loaded at the depot (announced), the van drives
    to your house again and again (on the way), stands with hazard lights (problem), or the parcel
    lies at the door (delivered). DHL tells no position. w/h of 0 = to the parent's edge."""

    service: str = "parcels"
    van_color: str = "#ffcc00"

    def render(self, size, now, data):
        w, h = size
        img = Image.new("RGBA", size)
        draw = ImageDraw.Draw(img)
        ground = h - 3
        skyline(draw, w, ground)
        sprite(draw, DEPOT, 0, ground - 9, {"#": "#c0392b", "d": "#5a6070"})
        sprite(draw, HOME, w - 11, ground - 9, {"#": "#b5533c", "w": "#d8c8a8", "y": "#ffe082", "d": "#6b4a2f"})
        draw.rectangle((0, ground, w, h), fill=(48, 52, 62, 255))
        items = data.get("_items") or []
        if not items:
            return img
        start, end = 2, max(2, w - 26)
        code, t, parcel = items[0].get("status_code"), now % TRIP, None
        if code == "transit":
            k = min(1.0, t / (TRIP - 2))
            x = start + (end - start) * k * k * (3 - 2 * k)  # sets off and brakes softly
        elif code == "failure":
            x = (start + end) / 2
        elif code == "delivered":
            x, parcel = end - 3, (w - 13, ground - 3)
        else:  # announced: parcels go into the van
            x = start + 12
            parcel = (round(2 + min(1.0, now % 3 / 2) * 10), ground - 4)
        if parcel:
            draw.rectangle((*parcel, parcel[0] + 2, parcel[1] + 2), fill=(196, 146, 92, 255))
            draw.point((parcel[0] + 1, parcel[1]), fill=(240, 210, 160, 255))
        bump = 1 if code == "transit" and 0 < t < TRIP - 2 and int(now * 5) % 5 == 0 else 0
        sprite(draw, VAN, x, ground - 7 - bump, {"#": self.van_color, "o": "#aad7ff", "w": "#8a919e"})
        if code == "failure" and now % 1 < 0.5:
            for px in (0, 12):
                draw.point((round(x) + px, ground - 3), fill=(255, 60, 20, 255))
            mid = round(x) + 6
            draw.line((mid, ground - 15, mid, ground - 12), fill=(255, 80, 70, 255))
            draw.point((mid, ground - 10), fill=(255, 80, 70, 255))
        return img


def setup(api) -> None:
    api.register_node("delivery_view")(DeliveryView)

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
              'to save requests. Then create a scene from the template **Parcels** or **Parcel on its way**.',
            "de": 'Verfolgt **DHL**-Sendungen (DHL Paket, Express, eCommerce). Dafür brauchst du einen '
              'kostenlosen API-Key:\n\n'
              '- Auf [developer.dhl.com](https://developer.dhl.com) registrieren und unter *My Apps* '
              'eine App mit der API **Shipment Tracking - Unified** anlegen.\n'
              '- Deren **API Key** unten eintragen.\n\n'
              'Unter **Sendungen** pro Zeile eine Sendungsnummer eintragen, optional mit einem Namen '
              'wie *Schuhe*. Der kostenlose Zugang erlaubt 250 Abfragen am Tag; jede Sendung kostet '
              'eine Abfrage pro Intervall, beim Standard von 30 Minuten passen also bis zu 5 Sendungen. '
              'Zugestellte Sendungen löschen spart Abfragen. Danach eine Szene aus der Vorlage '
              '**Pakete** oder **Paket unterwegs** anlegen.',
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
