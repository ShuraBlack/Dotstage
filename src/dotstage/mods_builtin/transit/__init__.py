"""Public transport departures. Default source: Transitous (https://transitous.org), a free
community-run MOTIS API with GTFS realtime data for Germany and many other countries, no key.
Alternative: any transport.rest (hafas-rest-api v6) server, e.g. https://v6.vbb.transport.rest.

Data: transit.station, transit.count, transit.next_line, transit.next_direction,
transit.next_minutes and transit._departures (list of {line, direction, minutes, delay, product,
platform, cancelled, when, color, text_color}) for the departure_board widget. when = departure as
Unix time, so the board counts down between fetches.

With a destination (`to`), the rows are the next connections from the station to there instead:
direction reads "<destination> · <n> min" (+ the lines you change to), plus duration (minutes),
transfers and arrival; extra values destination, next_duration, next_arrival, next_transfers.
"""

from __future__ import annotations

import datetime as dt
import math
import re
import time
from collections import Counter
from typing import Any, ClassVar
from urllib.parse import quote, urlencode

from PIL import Image, ImageColor, ImageDraw
from pydantic import Field, PrivateAttr

from dotstage import __version__
from dotstage.i18n import Lang
from dotstage.nodes import Container
from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import LiveNode, skyline, sprite
from dotstage.util import epoch

TRANSITOUS = "https://api.transitous.org"
# Transitous usage policy: a User-Agent with app name, version and a way of contact
USER_AGENT = f"Dotstage/{__version__} (+https://github.com/ShuraBlack/Dotstage)"

# API product (transport.rest) or mode (MOTIS) -> filter field of the service
CATEGORY = {
    "bus": "bus", "tram": "tram", "subway": "subway", "suburban": "suburban",
    "regional": "regional", "regionalExpress": "regional", "regionalExp": "regional",
    "national": "national", "nationalExpress": "national", "express": "national",
    "BUS": "bus", "TRAM": "tram", "SUBWAY": "subway", "METRO": "subway", "SUBURBAN": "suburban",
    "REGIONAL_RAIL": "regional", "REGIONAL_FAST_RAIL": "regional", "RAIL": "regional",
    # long-distance coaches (Flixbus) count as long-distance: big stations list them, and this
    # way they can be hidden without hiding the city buses
    "HIGHSPEED_RAIL": "national", "LONG_DISTANCE": "national", "NIGHT_RAIL": "national",
    "COACH": "national", "FERRY": "ferry",
}
PRODUCTS = ("bus", "tram", "subway", "suburban", "regional", "national")
# MOTIS modes asked for per filter field when some are switched off; the rest is always shown
MODES = {
    "bus": "BUS", "tram": "TRAM", "subway": "SUBWAY", "suburban": "SUBURBAN",
    "regional": "REGIONAL_RAIL,REGIONAL_FAST_RAIL,RAIL",
    "national": "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL,COACH",
}
OTHER_MODES = "FERRY,FUNICULAR,AERIAL_LIFT,CABLE_CAR,OTHER"
# line badge: (background, text)
BADGE = {
    "suburban": ("#169c49", "#ffffff"), "subway": ("#1d5fc4", "#ffffff"),
    "tram": ("#cc1f2f", "#ffffff"), "bus": ("#8e2f8f", "#ffffff"),
    "regional": ("#d4561c", "#ffffff"), "national": ("#e6e6e6", "#d00010"),
    "ferry": ("#0f8cbf", "#ffffff"),
}
NOW = {"en": "now", "de": "jetzt"}
GAP = 12  # pixels between the end and the start of a scrolling destination
DRIVE_OFF = 10  # seconds after its departure a vehicle can still be seen in stop_view
PAUSE = 2.5  # seconds a long destination rests at its start


def readable(fg: str, bg: str) -> str:
    """fg, or black/white when it is too close in brightness to bg to read on LEDs."""
    try:
        lum = [sum(c * k for c, k in zip(ImageColor.getrgb(x)[:3], (0.299, 0.587, 0.114), strict=True)) / 255
               for x in (fg, bg)]
    except ValueError:
        return fg
    if abs(lum[0] - lum[1]) >= 0.4:
        return fg
    return "#000000" if lum[1] > 0.5 else "#ffffff"


def short_line(name: str, product: str) -> str:
    """'Bus 100' -> '100', 'STR M10' -> 'M10', 'S 5' -> 'S5', 'ICE 1234' -> 'ICE',
    'RB55 (77365)' -> 'RB55'."""
    parts = re.sub(r"\s*\([^)]*\)", "", name).split()
    if not parts:
        return "?"
    if CATEGORY.get(product, product) == "national":
        return parts[0]
    if product in ("bus", "tram", "ferry") and len(parts) > 1 and not parts[0][-1].isdigit():
        parts = parts[1:]
    return "".join(parts)


def short_place(name: str) -> str:
    """'S+U Alexanderplatz Bhf (Berlin)' -> 'Alexanderplatz': drops the city in brackets, the
    S/U prefix and "Bhf", which only cost pixels on a small board."""
    name = re.sub(r"\s*\([^)]*\)\s*$", "", name or "")
    name = re.sub(r"^((S\+U|S|U)\s+)+", "", name)  # Hamburg: "U S Barmbek"
    return re.sub(r"\s+Bhf\.?$", "", name).strip()


def _hex(value: Any, dark_ok: bool = False) -> str | None:
    """GTFS route color 'da421e' -> '#da421e'; None if missing or too dark to see on black."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{6}", value):
        return None
    if not dark_ok and max(int(value[i:i + 2], 16) for i in (0, 2, 4)) < 64:
        return None
    return f"#{value.lower()}"


def _dicts(value: Any) -> list[dict]:
    return [d for d in value if isinstance(d, dict)] if isinstance(value, list) else []


def _keep(rows: list[dict], now: float, walk: int, hidden: frozenset[str]) -> list[dict]:
    """Rows get minutes; hidden products and departures you can't reach are dropped; by time."""
    out = []
    for row in rows:
        row["minutes"] = int((row["when"] - now) // 60)
        if row["product"] not in hidden and row["minutes"] >= walk:
            out.append(row)
    out.sort(key=lambda r: r["when"])
    return out


def still_due(old: list[dict], rows: list[dict], now: float, walk: int) -> list[dict]:
    """Departures of the last fetch that the new answer leaves out although they are about to go (or
    just went): APIs drop them early, and `walk` hides them while they are still on their way."""
    def planned(r: dict) -> float:  # stays the same when the delay changes
        return r["when"] - r["delay"] * 60

    return [{**r, "minutes": int((r["when"] - now) // 60)} for r in old
            if not r["cancelled"] and -DRIVE_OFF <= r["when"] - now <= (walk + 3) * 60
            and not any(n["line"] == r["line"] and abs(planned(n) - planned(r)) < 60 for n in rows)]


def parse_departures(payload: Any, now: float, walk: int = 0,
                     hidden: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """transport.rest departures -> rows sorted by real departure time. Departures you can't
    reach within `walk` minutes and products in `hidden` (filter names like "bus") are left out."""
    rows = []
    for d in _dicts(payload.get("departures") if isinstance(payload, dict) else payload):
        line = d.get("line") if isinstance(d.get("line"), dict) else {}
        product = str(line.get("product") or "")
        cancelled = bool(d.get("cancelled"))
        # cancelled trips have when = null; their planned time still places them on the board
        when = epoch(d.get("when")) or epoch(d.get("prognosedWhen")) or epoch(d.get("plannedWhen"))
        if when is None:
            continue
        delay = d.get("delay")
        dest = d.get("destination") if isinstance(d.get("destination"), dict) else {}
        rows.append({
            "line": short_line(str(line.get("name") or ""), product),
            "direction": short_place(str(d.get("direction") or dest.get("name") or "")),
            "delay": round(delay / 60) if isinstance(delay, int | float) and not cancelled else 0,
            "product": CATEGORY.get(product, product),
            "platform": str(d.get("platform") or d.get("plannedPlatform") or ""),
            "cancelled": cancelled, "when": when, "color": None, "text_color": None,
        })
    return _keep(rows, now, walk, hidden)


def _motis_line(st: dict, product: str) -> str:
    names = (st.get("routeShortName"), st.get("displayName"), st.get("tripShortName"))
    if product == "national":  # routeShortName may be a bare number, displayName is "IC 115"
        names = (*names[1:], names[0])
    return short_line(str(next((n for n in names if n), "")), product)


def trip_text(dest: str, minutes: int, changes: list[str]) -> str:
    """'Zoo · 12 min' or, with changes, 'Zoo · 25 min · +U2 +100'."""
    return " · ".join([dest, f"{minutes} min", *([" ".join(f"+{c}" for c in changes)] if changes else [])])


def parse_plan(payload: Any, now: float, walk: int = 0,
               hidden: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """MOTIS /plan (Transitous) connections -> rows like parse_stoptimes, one per connection, plus
    duration, transfers and arrival. Connections using a hidden product are left out."""
    to = payload.get("to") if isinstance(payload, dict) and isinstance(payload.get("to"), dict) else {}
    dest = short_place(str(to.get("name") or ""))
    rows = []
    for it in _dicts(payload.get("itineraries") if isinstance(payload, dict) else None):
        legs = [leg for leg in _dicts(it.get("legs")) if leg.get("mode") != "WALK"
                and (leg.get("routeShortName") or leg.get("displayName"))]
        products = [CATEGORY.get(str(leg.get("mode") or ""), str(leg.get("mode") or "").lower()) for leg in legs]
        if not legs or hidden & set(products):
            continue
        first, start = legs[0], legs[0].get("from") if isinstance(legs[0].get("from"), dict) else {}
        planned = epoch(first.get("scheduledStartTime"))
        when = epoch(first.get("startTime")) or planned
        arrival = epoch(it.get("endTime"))
        if when is None or arrival is None:
            continue
        cancelled = any(leg.get("cancelled") for leg in legs)
        minutes = round((arrival - when) / 60)
        rows.append({
            "line": _motis_line(first, products[0]),
            "direction": trip_text(dest, minutes, [_motis_line(leg, p) for leg, p in zip(legs[1:], products[1:], strict=True)]),
            "delay": round((when - planned) / 60) if planned and not cancelled else 0,
            "product": products[0],
            "platform": str(start.get("track") or start.get("scheduledTrack") or ""),
            "cancelled": cancelled, "when": when,
            "color": _hex(first.get("routeColor")), "text_color": _hex(first.get("routeTextColor"), True),
            "duration": minutes, "transfers": len(legs) - 1, "arrival": arrival, "destination": dest,
        })
    return _keep(rows, now, walk, hidden)


def parse_journeys(payload: Any, now: float, walk: int = 0,
                   hidden: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """transport.rest /journeys -> the same rows as parse_plan."""
    rows = []
    for j in _dicts(payload.get("journeys") if isinstance(payload, dict) else None):
        legs = [leg for leg in _dicts(j.get("legs")) if not leg.get("walking") and isinstance(leg.get("line"), dict)]
        if not legs:
            continue
        raw = [str(leg["line"].get("product") or "") for leg in legs]
        products = [CATEGORY.get(p, p) for p in raw]
        if hidden & set(products):
            continue
        first, last = legs[0], legs[-1]
        when = epoch(first.get("departure")) or epoch(first.get("plannedDeparture"))
        arrival = epoch(last.get("arrival")) or epoch(last.get("plannedArrival"))
        if when is None or arrival is None:
            continue
        cancelled = any(leg.get("cancelled") for leg in legs)
        dest_d = last.get("destination") if isinstance(last.get("destination"), dict) else {}
        dest = short_place(str(dest_d.get("name") or ""))
        delay = first.get("departureDelay")
        minutes = round((arrival - when) / 60)
        rows.append({
            "line": short_line(str(first["line"].get("name") or ""), raw[0]),
            "direction": trip_text(dest, minutes, [short_line(str(leg["line"].get("name") or ""), p)
                                                   for leg, p in zip(legs[1:], raw[1:], strict=True)]),
            "delay": round(delay / 60) if isinstance(delay, int | float) and not cancelled else 0,
            "product": products[0],
            "platform": str(first.get("departurePlatform") or first.get("plannedDeparturePlatform") or ""),
            "cancelled": cancelled, "when": when, "color": None, "text_color": None,
            "duration": minutes, "transfers": len(legs) - 1, "arrival": arrival, "destination": dest,
        })
    return _keep(rows, now, walk, hidden)


def parse_stoptimes(payload: Any, now: float, walk: int = 0,
                    hidden: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """MOTIS /stoptimes (Transitous) -> the same rows as parse_departures."""
    rows = []
    for st in _dicts(payload.get("stopTimes") if isinstance(payload, dict) else None):
        place = st.get("place") if isinstance(st.get("place"), dict) else {}
        mode = str(st.get("mode") or "")
        product = CATEGORY.get(mode, mode.lower())
        cancelled = bool(st.get("cancelled") or st.get("tripCancelled") or place.get("cancelled"))
        planned = epoch(place.get("scheduledDeparture"))
        when = epoch(place.get("departure")) or planned
        if when is None:
            continue
        trip_to = st.get("tripTo") if isinstance(st.get("tripTo"), dict) else {}
        rows.append({
            "line": _motis_line(st, product),
            "direction": short_place(str(st.get("headsign") or trip_to.get("name") or "")),
            "delay": round((when - planned) / 60) if planned and not cancelled else 0,
            "product": product,
            "platform": str(place.get("track") or place.get("scheduledTrack") or ""),
            "cancelled": cancelled, "when": when,
            "color": _hex(st.get("routeColor")), "text_color": _hex(st.get("routeTextColor"), True),
        })
    return _keep(rows, now, walk, hidden)


def station_name(payload: Any) -> str:
    if isinstance(payload, dict) and isinstance(payload.get("place"), dict):  # MOTIS
        return short_place(str(payload["place"].get("name") or ""))
    if isinstance(payload, dict) and isinstance(payload.get("from"), dict):  # MOTIS plan
        return short_place(str(payload["from"].get("name") or ""))
    if isinstance(payload, dict) and "journeys" in payload:  # transport.rest journeys
        for j in _dicts(payload["journeys"]):
            for leg in _dicts(j.get("legs")):
                if isinstance(leg.get("origin"), dict):
                    return short_place(str(leg["origin"].get("name") or ""))
        return ""
    # transport.rest names the platform of each departure ("Alexanderplatz Bhf/Gontardstr.");
    # the most frequent name is the station itself
    items = _dicts(payload.get("departures") if isinstance(payload, dict) else payload)
    names = Counter(str(d["stop"].get("name") or "") for d in items if isinstance(d.get("stop"), dict))
    return short_place(names.most_common(1)[0][0]) if names else ""


def scroll_offset(text_w: int, room: int, now: float, speed: float) -> int:
    """Offset of a destination that does not fit: rests at its start, then scrolls once around."""
    if text_w <= room:
        return 0
    t = now % (PAUSE + (text_w + GAP) / speed)
    return 0 if t < PAUSE else int((t - PAUSE) * speed)


SHELTER = ("######...", "#....#.hh", "#....#.hh", "#.pp.#..s", "#.pp.#..s", "#.bb.#..s", "#.bb.#..s", "#.bb.#..s")
AHEAD = 600  # seconds a vehicle needs through the picture
STANDS = 60  # seconds it stands at the stop: as long as the board says "now"
DRIVES_IN = 15  # seconds for the last bit


class StopView(LiveNode):
    """Your stop: the next vehicles come closer from the left as their minutes run down, drive in
    before the board says "now", wait and leave on time. Buses on wheels, everything else as a train in its line color. w/h of 0 = to the
    parent's edge."""

    service: str = "transit"

    def render(self, size, now, data):
        w, h = size
        img = Image.new("RGBA", size)
        draw = ImageDraw.Draw(img)
        ground = h - 3
        skyline(draw, w, ground)
        stop = w - 11
        sprite(draw, SHELTER, stop + 1, ground - len(SHELTER), {"#": "#5f6b80", "h": "#ffd42a", "s": "#8a96ad", "p": "#f0c8a0", "b": "#4da3ff"})
        draw.rectangle((0, ground, w, h), fill=(48, 52, 62, 255))
        clock = time.time()
        rows = [d for d in [*(data.get("_leaving") or []), *(data.get("_departures") or [])] if not d.get("cancelled")]
        near = min(16, stop // 3)  # pixels it drives in at the end
        free = 2 * w  # the picture is empty up to here; the others queue behind the one ahead
        for d in rows:
            # sample data has minutes only
            left = d["when"] - clock if d.get("when") else d.get("minutes", 0) * 60
            if left > AHEAD:
                continue
            wait = left - STANDS
            if wait > DRIVES_IN:  # front edge
                front = stop - near - (stop - near) * (wait - DRIVES_IN) / (AHEAD - STANDS - DRIVES_IN)
            elif wait > 0:  # brakes softly
                front = stop - near * (wait / DRIVES_IN) ** 2
            else:
                front = stop + 1.5 * max(0.0, -left) ** 2
            front, bus = min(round(front), free), d.get("product") == "bus"
            free = front - (15 if bus else 25) - 2
            badge = d.get("color") or BADGE.get(d.get("product"), ("#5b6475",))[0]
            self._vehicle(draw, front, ground, to_rgb(badge), bus, now)
        return img

    @staticmethod
    def _vehicle(draw: ImageDraw.ImageDraw, front: int, ground: int, color: tuple, bus: bool, now: float) -> None:
        long = 15 if bus else 25
        back, top = front - long + 1, ground - 9
        draw.rectangle((back, top, front, ground - 2), fill=(*color, 255))
        draw.line((back, top, front, top), fill=(*(min(255, c + 60) for c in color), 255))  # roof
        for x in range(back + 1, front - 1, 4):
            draw.rectangle((x, top + 2, x + 2, top + 4), fill=(255, 236, 170, 255))
        draw.rectangle((front - 1, top + 2, front, top + 4), fill=(170, 215, 255, 255))  # windscreen
        draw.point((front, ground - 3), fill=(255, 255, 220, 255))
        for i in range(1, 4):  # headlight
            draw.point((front + i, ground - 3), fill=(255, 255, 200, 130 - 35 * i + round(8 * math.sin(now * 9))))
        if bus:
            for x in (back + 2, front - 4):
                draw.rectangle((x, ground - 2, x + 2, ground - 1), fill=(20, 20, 24, 255), outline=(130, 136, 148, 255))
        else:
            draw.line((back + long // 2, top, back + long // 2, ground - 2), fill=(12, 14, 20, 255))  # two cars
            draw.line((back + 1, ground - 1, front - 1, ground - 1), fill=(110, 116, 128, 255))


def setup(api) -> None:
    api.register_node("stop_view")(StopView)

    @api.register_service("transit")
    class TransitService(api.Service):
        """Next departures of one stop: station, count, next_line, next_direction, next_minutes
        and _departures (list of {line, direction, minutes, delay, product, platform, cancelled,
        when, color, text_color}); minutes include the delay, delay is in minutes."""

        help: ClassVar = {
            "en": 'Live departures of a stop, with delays and cancellations, from '
              '[Transitous](https://transitous.org): free, no key, all of Germany and many other '
              'countries. Data: [Transitous and its sources](https://transitous.org/sources/), incl. '
              '© OpenStreetMap contributors; for non-commercial use.\n\n**Finding the station ID:** '
              'open [api.transitous.org/api/v1/geocode?text=Alexanderplatz Berlin&type=STOP]'
              '(https://api.transitous.org/api/v1/geocode?text=Alexanderplatz%20Berlin&type=STOP), '
              'with your stop instead of *Alexanderplatz Berlin*, and copy the `id` of the right '
              'entry (e.g. `de-DELFI_de:11000:900100003`) into **Station ID**.\n\n- **Walking '
              'time:** departures you cannot reach in time are hidden.\n- Untick the products you '
              'do not want; long-distance includes coaches such as Flixbus.\n- Transitous is run by '
              'volunteers: keep the interval at 2 minutes or more. The board counts down on its own '
              'in between.\n\n**Server** `transitous` is the default. A '
              '[transport.rest](https://transport.rest) address works too, e.g. '
              '`https://v6.vbb.transport.rest` for Berlin/Brandenburg; its IDs (like `900100003`) '
              'come from `https://v6.vbb.transport.rest/locations?query=Alexanderplatz`. Then '
              'create a scene from the template **Departures** or **At the stop** (vehicles drive up).\n\n**Only trips to one place:** '
              'put the ID of the destination stop (found the same way) into **Destination**. The '
              'board then lists the next connections from your station to there, with travel time '
              'and the lines you change to.',
            "de": 'Live-Abfahrten einer Haltestelle mit Verspätungen und Ausfällen, von '
              '[Transitous](https://transitous.org): kostenlos, ohne Key, für ganz Deutschland und '
              'viele andere Länder. Daten: [Transitous und seine '
              'Quellen](https://transitous.org/sources/), inkl. © OpenStreetMap-Mitwirkende; nur '
              'für nicht-kommerzielle Nutzung.\n\n**Stations-ID finden:** '
              '[api.transitous.org/api/v1/geocode?text=Alexanderplatz Berlin&type=STOP]'
              '(https://api.transitous.org/api/v1/geocode?text=Alexanderplatz%20Berlin&type=STOP) '
              'öffnen, mit deiner Haltestelle statt *Alexanderplatz Berlin*, und die `id` des '
              'passenden Eintrags (z. B. `de-DELFI_de:11000:900100003`) bei **Stations-ID** '
              'eintragen.\n\n- **Fußweg:** Abfahrten, die du nicht mehr erreichst, werden '
              'ausgeblendet.\n- Unerwünschte Verkehrsmittel abwählen; Fernverkehr umfasst auch '
              'Fernbusse wie Flixbus.\n- Transitous wird von Freiwilligen betrieben: das Intervall '
              'bei 2 Minuten oder mehr lassen. Die Tafel zählt dazwischen selbst herunter.\n\n'
              '**Server** `transitous` ist voreingestellt. Eine '
              '[transport.rest](https://transport.rest)-Adresse geht auch, z. B. '
              '`https://v6.vbb.transport.rest` für Berlin/Brandenburg; deren IDs (wie `900100003`) '
              'liefert `https://v6.vbb.transport.rest/locations?query=Alexanderplatz`. Danach eine '
              'Szene aus der Vorlage **Abfahrten** oder **An der Haltestelle** (Fahrzeuge fahren vor) anlegen.\n\n**Nur Fahrten zu einem Ziel:** die '
              'ID der Ziel-Haltestelle (genauso gefunden) bei **Ziel** eintragen. Die Tafel zeigt '
              'dann die nächsten Verbindungen von deiner Station dorthin, mit Fahrzeit und den '
              'Linien, in die du umsteigst.',
        }

        station: str = Field("de-DELFI_de:11000:900100003", min_length=1, description="station ID (see help)")
        to: str = Field("", description="destination stop ID: only connections to there (empty = all departures)")
        server: str = Field("transitous", pattern=r"^(transitous|https?://\S+)$",
                            description='"transitous" or the address of a transport.rest server')
        results: int = Field(8, ge=1, le=30, description="most departures listed")
        walk: int = Field(0, ge=0, le=60, description="minutes to the stop; earlier departures are hidden")
        bus: bool = True
        tram: bool = True
        subway: bool = True
        suburban: bool = True
        regional: bool = True
        national: bool = True
        lang: Lang = Field("en", description="language of the API texts")
        interval: float = Field(120, ge=120)  # Transitous: >720 requests/day count as heavy use

        _last: list[dict] = PrivateAttr(default_factory=list)

        def _carry(self, rows: list[dict], now: float) -> tuple[list[dict], list[dict]]:
            """Rows for the board, and those only stop_view shows: too near to walk to, or just gone."""
            due = still_due(self._last, rows, now, self.walk)
            leaving = [r for r in due if r["minutes"] < self.walk]
            rows = sorted([*rows, *(r for r in due if r["minutes"] >= self.walk)], key=lambda r: r["when"])
            rows = rows[: self.results]
            self._last = [*leaving, *rows]
            return rows, leaving

        async def fetch(self):
            hidden = frozenset(p for p in PRODUCTS if not getattr(self, p))
            station, now = self.station.strip(), time.time()
            headers = {"User-Agent": USER_AGENT}
            if self.to.strip():
                return await self._trips(station, self.to.strip(), now, hidden, headers)
            if self.server == "transitous":
                start = dt.datetime.fromtimestamp(now + self.walk * 60, dt.UTC)
                query = {
                    "stopId": station, "n": self.results * 2 + 4, "withAlerts": "false",
                    "language": self.lang,
                    # results are sorted by real time, starting when you can be at the stop
                    "time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                if hidden:
                    query["mode"] = ",".join([*(MODES[p] for p in PRODUCTS if p not in hidden), OTHER_MODES])
                data = await api.get_json(
                    f"{TRANSITOUS}/api/v6/stoptimes?{urlencode(query, safe=',:')}", headers)
                rows = parse_stoptimes(data, now, self.walk, hidden)
            else:
                # filtered here, not by the API: DB and VBB name the product parameters differently
                query = {"duration": self.walk + 60, "results": 60, "remarks": "false",
                         "language": self.lang}
                data = await api.get_json(f"{self.server.rstrip('/')}/stops/{quote(station, safe='')}"
                                          f"/departures?{urlencode(query)}", headers)
                rows = parse_departures(data, now, self.walk, hidden)
            rows, leaving = self._carry(rows, now)
            first = next((r for r in rows if not r["cancelled"]), None)
            return {
                "station": station_name(data),
                "count": len(rows),
                "next_line": first["line"] if first else "",
                "next_direction": first["direction"] if first else "",
                "next_minutes": first["minutes"] if first else None,
                "_departures": rows, "_leaving": leaving,
            }

        async def _trips(self, station, to, now, hidden, headers) -> dict:
            start = dt.datetime.fromtimestamp(now + self.walk * 60, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            if self.server == "transitous":
                query = {"fromPlace": station, "toPlace": to, "time": start, "language": self.lang,
                         "numItineraries": self.results}
                if hidden:
                    query["transitModes"] = ",".join([*(MODES[p] for p in PRODUCTS if p not in hidden), OTHER_MODES])
                data = await api.get_json(f"{TRANSITOUS}/api/v5/plan?{urlencode(query, safe=',:')}", headers)
                rows = parse_plan(data, now, self.walk, hidden)
            else:
                query = {"from": station, "to": to, "departure": start, "results": self.results,
                         "stopovers": "false", "remarks": "false", "language": self.lang}
                data = await api.get_json(f"{self.server.rstrip('/')}/journeys?{urlencode(query)}", headers)
                rows = parse_journeys(data, now, self.walk, hidden)
            rows, leaving = self._carry(rows, now)
            first = next((r for r in rows if not r["cancelled"]), None)
            return {
                "station": station_name(data),
                "destination": rows[0]["destination"] if rows else "",
                "count": len(rows),
                "next_line": first["line"] if first else "",
                "next_direction": first["direction"] if first else "",
                "next_minutes": first["minutes"] if first else None,
                "next_duration": first["duration"] if first else None,
                "next_transfers": first["transfers"] if first else None,
                "next_arrival": dt.datetime.fromtimestamp(first["arrival"]).strftime("%H:%M") if first else "",
                "_departures": rows, "_leaving": leaving,
            }

    @api.register_node("departure_board")
    class DepartureBoard(Container):
        """Departure board for the transit service: colored line badge, destination (long ones
        scroll gently), minutes until departure on the right (red when delayed), cancelled trips
        struck through. Counts down between fetches. w/h of 0 = parent size."""

        service: str = "transit"
        rows: int = Field(0, ge=0, le=20, description="0 = as many as fit")
        font: str = "4x6"
        color: str = "#ffd27a"
        time_color: str = "#ffffff"
        delay_color: str = "#ff4040"
        speed: float = Field(10, gt=0, description="pixels per second for long destinations")
        lang: Lang = "en"
        line_colors: bool = Field(True, description="official line colors when the data has them")
        number_color: str | None = Field(None, description="color of the line number; empty = automatic (readable)")
        badge_color: str = Field("#5a616c", description="line badge of unknown vehicle types without a line color")
        cancelled_color: str = Field("#6a6d72", description="destination and minutes of cancelled trips")
        strike_color: str = Field("#d83030", description="line through cancelled trips")
        update_hz: float = Field(10, ge=0)

        _size: tuple[int, int] = PrivateAttr((64, 32))
        _state: list = PrivateAttr(default_factory=list)
        _rows: list = PrivateAttr(default_factory=list)

        def tick(self, now, ctx, size):
            self._size = self.layer_size(size)
            return super().tick(now, ctx, size)

        def _layout(self, ctx, now: float) -> list[tuple[dict, str, bool, int, int, int]]:
            """Visible rows as (departure, minutes label, late, badge width, destination room,
            scroll offset)."""
            font = ctx.font(self.font)
            w, h = self._size
            fit = max(1, (h + 2) // (font.getbbox("Ag")[3] + 2))
            items = ctx.data.get(f"{self.service}._departures")
            rows, clock = [], time.time()
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                when = item.get("when")
                minutes = int((when - clock) // 60) if isinstance(when, int | float) else item.get("minutes")
                if not isinstance(minutes, int) or minutes < 0:
                    continue  # left since the last fetch
                rows.append((item, minutes))
            rows = rows[: min(fit, self.rows or fit)]
            if not rows:
                return []
            badge = max(int(font.getlength(str(r.get("line", "")))) for r, _ in rows) + 2
            out = []
            for r, minutes in rows:
                label = NOW.get(self.lang, "now") if minutes == 0 else str(minutes)
                delay = r.get("delay")
                late = isinstance(delay, int | float) and delay > 0 and not r.get("cancelled")
                room = w - badge - 6 - int(font.getlength(label))
                text_w = int(font.getlength(str(r.get("direction", ""))))
                out.append(({**r, "minutes": minutes}, label, late, badge, room,
                            scroll_offset(text_w, room, now, self.speed)))
            return out

        def update(self, now, ctx):
            rows = self._layout(ctx, now)
            state = [(r.get("line"), r.get("direction"), r.get("cancelled"), *rest) for r, *rest in rows]
            if state != self._state:  # redraw only when a minute, a row or a scroll position changes
                self._state, self._rows = state, rows
                self.mark_dirty()

        def draw_background(self, img, draw, ctx):
            font = ctx.font(self.font)
            th = font.getbbox("Ag")[3]
            w = img.width
            for i, (r, label, late, badge, room, off) in enumerate(self._rows):
                y = i * (th + 2)
                gone = bool(r.get("cancelled"))
                bg, fg = BADGE.get(str(r.get("product")), (self.badge_color, "#ffffff"))
                if self.line_colors and r.get("color"):
                    bg, fg = r["color"], r.get("text_color") or "#ffffff"
                fg = self.number_color or readable(fg, bg)
                if gone:
                    bg, fg = "#34373c", "#86898f"
                draw.rounded_rectangle((0, y, badge, y + th), radius=1, fill=bg)
                line = str(r.get("line", ""))
                draw.text(((badge + 2 - int(font.getlength(line))) // 2, y + 1), line, fill=fg, font=font)
                draw.text((w - int(font.getlength(label)), y + 1), label, font=font,
                          fill=self.cancelled_color if gone else self.delay_color if late else self.time_color)
                if room > 0:
                    text = str(r.get("direction", ""))
                    clip = Image.new("RGBA", (room, th))
                    cd = ImageDraw.Draw(clip)
                    cd.fontmode = "1"
                    for dx in (0, int(font.getlength(text)) + GAP) if off else (0,):
                        cd.text((dx - off, 1), text, font=font, fill=self.cancelled_color if gone else self.color)
                    img.alpha_composite(clip, (badge + 3, y))
                if gone:
                    draw.line((badge + 2, y + th // 2, w - 1, y + th // 2), fill=self.strike_color)
