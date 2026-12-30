"""How green the German electricity is right now, from Energy-Charts by Fraunhofer ISE (no key).

Data: share (renewable share of the load now, %), signal (Energy-Charts traffic light: 2 green,
1 yellow, 0 red, -1 red because of grid congestion), level ("green", "yellow", "red"), color,
best_hour ("HH:00", local time: the hour with the highest share in the forecast, e.g. to start the
washing machine), best_share, solar and wind (their share of the load now, %; wind = on- plus
offshore), co2 (g CO2-eq per kWh now) and _hours (list of {hour: "HH", share} from the current
hour on). solar, wind and co2 are missing when Energy-Charts has no value, so templates show "--".
"""

from __future__ import annotations

import asyncio
import datetime as dt
import math
import time
from typing import Any, ClassVar

from PIL import Image, ImageDraw
from pydantic import Field

from dotstage.nodes.live import LiveNode

URL = "https://api.energy-charts.info"
LEVELS = {2: "green", 1: "yellow"}  # 0 and -1 are red
COLORS = {"green": "#3ddc97", "yellow": "#ffd166", "red": "#ff4d4d"}


def _series(payload: Any, key: str) -> list:
    v = payload.get(key) if isinstance(payload, dict) else None
    return v if isinstance(v, list) else []


def _at(values: list, i: int) -> Any:
    v = values[i] if 0 <= i < len(values) else None
    return v if isinstance(v, int | float) else None


def summarize(signal: Any, ren: Any, co2: Any, now: float) -> dict[str, Any]:
    """Energy-Charts /signal, /ren_share_forecast and /co2eq (or None) -> data keys, see the module
    docstring. All three answer in 15-minute slots from midnight on."""
    times, shares, signals = _series(signal, "unix_seconds"), _series(signal, "share"), _series(signal, "signal")
    slots = [i for i, t in enumerate(times) if isinstance(t, int | float) and t <= now and _at(shares, i) is not None]
    if not slots:
        raise ValueError("no renewable share for now")
    i = slots[-1]
    hours: dict[int, list[float]] = {}
    for t, s in zip(times, shares, strict=False):
        hour = int(t // 3600) * 3600 if isinstance(t, int | float) else 0
        if isinstance(s, int | float) and hour + 3600 > now:
            hours.setdefault(hour, []).append(s)
    rows = [(ts, round(sum(s) / len(s), 1)) for ts, s in sorted(hours.items())][:24]
    best = max(rows, key=lambda r: r[1])  # first of equal hours: the sooner the better
    level = LEVELS.get(_at(signals, i), "red")

    out = {
        "share": round(shares[i]), "signal": _at(signals, i), "level": level, "color": COLORS[level],
        "best_hour": dt.datetime.fromtimestamp(best[0]).strftime("%H:00"), "best_share": round(best[1]),
        "_hours": [{"hour": dt.datetime.fromtimestamp(ts).strftime("%H"), "share": s} for ts, s in rows],
    }
    rt = _series(ren, "unix_seconds")  # its own time axis
    if times[i] in rt:
        j = rt.index(times[i])
        # the solar series ends at sunset
        out["solar"] = round(_at(_series(ren, "solar_share"), j) or 0)
        out["wind"] = round((_at(_series(ren, "wind_onshore_share"), j) or 0)
                            + (_at(_series(ren, "wind_offshore_share"), j) or 0))
    # measured values lag an hour or two behind: the latest slot with a measured or forecast value
    for k, t in enumerate(_series(co2, "unix_seconds")):
        v = _at(_series(co2, "co2eq"), k)
        v = _at(_series(co2, "co2eq_forecast"), k) if v is None else v
        if isinstance(t, int | float) and t <= now and v is not None:
            out["co2"] = round(v)
    return out


SS = 4  # rotors are drawn at 4x and scaled down, so they turn smoothly


class PowerLandscape(LiveNode):
    """The German power mix as a landscape: the wind turbines turn faster with more wind power, the
    sun grows with the solar share, the power station smokes for what is not renewable.
    w/h of 0 = to the parent's edge."""

    service: str = "gridmix"

    def render(self, size, now, data):
        w, h = size
        share, solar, wind = (v if isinstance(v := data.get(k), int | float) else 0 for k in ("share", "solar", "wind"))
        img = Image.new("RGBA", size)
        draw = ImageDraw.Draw(img)
        ground = h - max(3, h // 8)
        if solar > 0:
            r = h * (0.08 + min(solar, 60) / 60 * 0.14)
            x, y = w * 0.13 + 1, h * 0.24
            for i in range(8):  # rays
                a = i * math.pi / 4 + now * 0.2
                out = r + 2 + math.sin(now * 2 + i)
                draw.line((x + (r + 1) * math.cos(a), y + (r + 1) * math.sin(a), x + out * math.cos(a), y + out * math.sin(a)),
                          fill=(255, 190, 60, 170))
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 209, 102, 255))
        # power station at the right
        px = w - 13
        dirty = max(0, min(100, 100 - share)) if "share" in data else 0
        for i in range(round(dirty / 5)):
            age = (now * 0.18 + i * 0.618) % 1
            x, r = px + 3 + (i % 2) * 5 - age * 7, 0.7 + age * 2.4
            y = ground - 10 - age * h * 0.45
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(130, 134, 144, round(200 * (1 - age))))
        for x in (px + 2, px + 7):
            draw.rectangle((x, ground - 9, x + 2, ground), fill=(112, 118, 132, 255))
            draw.line((x, ground - 8, x + 2, ground - 8), fill=(200, 70, 60, 255))
        draw.rectangle((px, ground - 4, px + 12, ground), fill=(84, 90, 104, 255))
        draw.ellipse((-w * 0.2, ground - 2, w * 0.75, h + h * 0.3), fill=(30, 104, 58, 255))
        draw.rectangle((0, ground + 1, w, h), fill=(36, 120, 66, 255))
        blades = Image.new("L", (w * SS, h * SS))
        pen = ImageDraw.Draw(blades)
        turns = wind / 60  # turns per second: 60 % wind power = one
        for i, (at, tall) in enumerate(((0.3, 0.48), (0.48, 0.6), (0.65, 0.42))):
            x, top, r = w * at, ground - h * tall, h * tall * 0.42
            pen.line((x * SS, top * SS, x * SS, (ground + 1) * SS), fill=150, width=SS)
            for k in range(3):
                a = 2 * math.pi * (now * turns + k / 3 + i * 0.13)
                pen.line((x * SS, top * SS, (x + r * math.sin(a)) * SS, (top - r * math.cos(a)) * SS), fill=255, width=SS)
        layer = Image.new("RGBA", size, (232, 238, 246, 0))
        layer.putalpha(blades.reduce(SS).point(lambda v: min(255, v * 3 // 2)))
        img.alpha_composite(layer)
        return img


def setup(api) -> None:
    api.register_node("power_landscape")(PowerLandscape)

    @api.register_service("gridmix")
    class GridmixService(api.Service):
        """Renewable share, traffic light and greenest hour of the German power grid, see the module
        docstring for the keys."""

        help: ClassVar = {
            "en": 'How green the electricity in Germany is right now, from '
              '[Energy-Charts](https://www.energy-charts.info) by Fraunhofer ISE, free and without '
              'an API key. Germany only.\n\nThe **traffic light** of Energy-Charts says whether now '
              'is a good time to use power: green = high renewable share, yellow = average, red = '
              'low (or the grid is congested). **Best hour** is the hour with the highest renewable '
              'share in the forecast - a good time for the washing machine or to charge the car. '
              'The forecast for the next day comes out in the afternoon.\n\nValues: '
              '`{gridmix.share}` (renewable share of the load, %), `{gridmix.signal}` (2, 1, 0, '
              '-1), `{gridmix.level}` (green, yellow, red), `{gridmix.color}`, '
              '`{gridmix.best_hour}`, `{gridmix.best_share}`, `{gridmix.solar}` and '
              '`{gridmix.wind}` (% of the load), `{gridmix.co2}` (g CO2 per kWh; `--` if '
              'Energy-Charts has no value) and the list `gridmix._hours` for a `graph` (field '
              '`share`). Give the service the ID `gridmix` to use the templates **Green power** and **Power landscape** (element `power_landscape`); to show it only when '
              'the power is green, use the playlist condition `gridmix.level` **=** `green`.',
            "de": 'Wie grün der Strom in Deutschland gerade ist, von '
              '[Energy-Charts](https://www.energy-charts.info) des Fraunhofer ISE, kostenlos und '
              'ohne API-Key. Nur für Deutschland.\n\nDie **Stromampel** von Energy-Charts zeigt, ob '
              'jetzt eine gute Zeit zum Stromverbrauchen ist: grün = hoher Anteil Erneuerbarer, gelb '
              '= mittel, rot = niedrig (oder das Netz ist überlastet). **Beste Stunde** ist die '
              'Stunde mit dem höchsten Anteil Erneuerbarer in der Prognose - gut für die '
              'Waschmaschine oder zum Laden des Autos. Die Prognose für den nächsten Tag kommt am '
              'Nachmittag.\n\nWerte: `{gridmix.share}` (Anteil Erneuerbarer am Verbrauch, %), '
              '`{gridmix.signal}` (2, 1, 0, -1), `{gridmix.level}` (green, yellow, red), '
              '`{gridmix.color}`, `{gridmix.best_hour}`, `{gridmix.best_share}`, '
              '`{gridmix.solar}` und `{gridmix.wind}` (% des Verbrauchs), `{gridmix.co2}` (g CO2 '
              'pro kWh; `--`, wenn Energy-Charts keinen Wert hat) und die Liste `gridmix._hours` '
              'für einen `graph` (Feld `share`). Mit der ID `gridmix` passen die Vorlagen **Grüner Strom** und **Stromlandschaft** (Element `power_landscape`); '
              'damit sie nur bei grünem Strom erscheint, die Playlist-Bedingung `gridmix.level` '
              '**=** `green` nutzen.',
        }

        interval: float = Field(900, ge=300)

        async def fetch(self) -> dict[str, Any]:
            signal, ren = await asyncio.gather(api.get_json(f"{URL}/signal?country=de"),
                                               api.get_json(f"{URL}/ren_share_forecast?country=de"))
            try:
                co2 = await api.get_json(f"{URL}/co2eq?country=de")
            except (OSError, ValueError):
                co2 = None  # /co2eq is not in the documented API: keep the rest if it goes away
            return summarize(signal, ren, co2, time.time())
