"""Built-in services."""

from __future__ import annotations

import asyncio
import os
import socket
import time
from pathlib import Path
from typing import Any, ClassVar

from pydantic import Field

from ..i18n import Lang
from .base import Service, get_json, pick, register_service


def _local_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # no packet is sent; only picks the outgoing interface
            return s.getsockname()[0]
        except OSError:
            return ""


@register_service("system")
class SystemService(Service):
    """cpu_temp (°C), load, ip, hostname, uptime_h."""

    help: ClassVar = {
        "en": 'Values of the Pi itself, no setup needed: `cpu_temp` (°C), `load` (1-minute load '
          'average), `ip`, `hostname`, `uptime_h`, `time`.\n\nUse them like '
          '`{system.cpu_temp:.0f}°C`.',
        "de": 'Werte des Pi selbst, ohne Einrichtung: `cpu_temp` (°C), `load` (Last der letzten '
          'Minute), `ip`, `hostname`, `uptime_h`, `time`.\n\nVerwendung z. B. '
          '`{system.cpu_temp:.0f}°C`.',
    }

    interval: float = Field(10, ge=1)

    async def fetch(self) -> dict[str, Any]:
        out: dict[str, Any] = {"hostname": socket.gethostname()}
        out["ip"] = await asyncio.to_thread(_local_ip)
        temp = Path("/sys/class/thermal/thermal_zone0/temp")
        if temp.exists():
            out["cpu_temp"] = int(temp.read_text()) / 1000
        if hasattr(os, "getloadavg"):
            out["load"] = os.getloadavg()[0]
        uptime = Path("/proc/uptime")
        if uptime.exists():
            out["uptime_h"] = float(uptime.read_text().split()[0]) / 3600
        out["time"] = time.time()
        return out


@register_service("http_json")
class HttpJsonService(Service):
    """Fetch JSON and expose selected fields, e.g. fields={"price": "data.0.price"}."""

    help: ClassVar = {
        "en": 'Reads any JSON API. Under **Fields**, give each value a name and its path in the JSON:'
          ' keys separated by dots, list positions as numbers.\n\n- `data.amount` reads `{"data": '
          '{"amount": "42"}}`\n- `items.0.name` reads the first entry of the list '
          '`items`\n\nExample: URL `https://api.coinbase.com/v2/prices/BTC-EUR/spot` and field '
          '`price` = `data.amount` give the placeholder `{btc.price}` (with the ID `btc`). APIs '
          'that need a key usually take it as a **Header** such as `Authorization`.',
        "de": 'Liest eine beliebige JSON-API. Unter **Felder** bekommt jeder Wert einen Namen und '
          'seinen Pfad im JSON: Schlüssel mit Punkten getrennt, Listenpositionen als Zahl.\n\n- '
          '`data.amount` liest `{"data": {"amount": "42"}}`\n- `items.0.name` liest den ersten '
          'Eintrag der Liste `items`\n\nBeispiel: URL '
          '`https://api.coinbase.com/v2/prices/BTC-EUR/spot` und Feld `price` = `data.amount` '
          'ergeben den Platzhalter `{btc.price}` (bei der ID `btc`). APIs mit Schlüssel erwarten '
          'ihn meist als **Header**, z. B. `Authorization`.',
    }

    url: str = Field("https://", pattern=r"^https?://")
    headers: dict[str, str] = {}
    fields: dict[str, str] = {}

    async def fetch(self) -> dict[str, Any]:
        data = await get_json(self.url, self.headers)
        return {key: pick(data, path) for key, path in self.fields.items()}


# WMO weather codes (open-meteo) -> short text that fits a small matrix, per language
WMO = {
    0: ("clear", "klar"), 1: ("mostly clear", "heiter"), 2: ("partly cloudy", "wolkig"),
    3: ("overcast", "bedeckt"), 45: ("fog", "Nebel"), 48: ("fog", "Nebel"),
    51: ("drizzle", "Niesel"), 53: ("drizzle", "Niesel"), 55: ("drizzle", "Niesel"),
    56: ("icy drizzle", "Eisniesel"), 57: ("icy drizzle", "Eisniesel"),
    61: ("rain", "Regen"), 63: ("rain", "Regen"), 65: ("heavy rain", "Starkregen"),
    66: ("icy rain", "Eisregen"), 67: ("icy rain", "Eisregen"),
    71: ("snow", "Schnee"), 73: ("snow", "Schnee"), 75: ("heavy snow", "Starker Schnee"), 77: ("snow", "Schnee"),
    80: ("showers", "Schauer"), 81: ("showers", "Schauer"), 82: ("heavy showers", "Starke Schauer"),
    85: ("snow showers", "Schneeschauer"), 86: ("snow showers", "Schneeschauer"),
    95: ("thunderstorm", "Gewitter"), 96: ("thunderstorm", "Gewitter"), 99: ("thunderstorm", "Gewitter"),
}


@register_service("weather")
class WeatherService(Service):
    """Current weather from open-meteo.com (no API key): temp, feels_like, humidity, wind,
    code, text, is_day, today_min, today_max, sunrise, sunset (HH:MM), sunrise_h, sunset_h."""

    help: ClassVar = {
        "en": 'Current weather from [open-meteo.com](https://open-meteo.com), free and without an API'
          ' key.\n\n**Finding your coordinates:** right-click your place in [Google '
          'Maps](https://www.google.com/maps); the first menu entry shows latitude and longitude '
          'and copies them with one click. Or search on [latlong.net](https://www.latlong.net). '
          'Dot or comma both work as decimal separator, e.g. `52.52` and `13.41` for '
          'Berlin.\n\nopen-meteo updates about every 15 minutes, so a shorter interval brings no '
          'new data. The elements `sky` and `weather_icon` use this service automatically when '
          'its ID is `weather`.',
        "de": 'Aktuelles Wetter von [open-meteo.com](https://open-meteo.com), kostenlos und ohne '
          'API-Key.\n\n**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit '
          'der rechten Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
          'Längengrad und kopiert sie mit einem Klick. Oder auf '
          '[latlong.net](https://www.latlong.net) suchen. Punkt und Komma gehen beide als '
          'Dezimaltrenner, z. B. `52.52` und `13.41` für Berlin.\n\nopen-meteo aktualisiert etwa '
          'alle 15 Minuten, ein kürzeres Intervall bringt keine neuen Daten. Die Elemente `sky` '
          'und `weather_icon` nutzen diesen Service automatisch, wenn seine ID `weather` ist.',
    }

    latitude: float = Field(52.52, ge=-90, le=90)
    longitude: float = Field(13.41, ge=-180, le=180)
    lang: Lang = Field("en", description="language of text")
    interval: float = Field(900, ge=60)

    async def fetch(self) -> dict[str, Any]:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={self.latitude}&longitude={self.longitude}"
            "&current=temperature_2m,apparent_temperature,relative_humidity_2m,"
            "wind_speed_10m,weather_code,is_day"
            "&daily=temperature_2m_min,temperature_2m_max,sunrise,sunset&forecast_days=1&timezone=auto"
        )
        data = await get_json(url)
        cur = data["current"]
        return {
            "temp": cur["temperature_2m"],
            "feels_like": cur["apparent_temperature"],
            "humidity": cur["relative_humidity_2m"],
            "wind": cur["wind_speed_10m"],
            "code": cur["weather_code"],
            "text": WMO.get(cur["weather_code"], ("?", "?"))[1 if self.lang == "de" else 0],
            "is_day": bool(cur["is_day"]),
            "today_min": pick(data, "daily.temperature_2m_min.0"),
            "today_max": pick(data, "daily.temperature_2m_max.0"),
            **_sun("sunrise", pick(data, "daily.sunrise.0")),
            **_sun("sunset", pick(data, "daily.sunset.0")),
        }


def _sun(key: str, iso: Any) -> dict[str, Any]:
    """'2026-12-04T08:05' (local time) -> {"sunrise": "08:05", "sunrise_h": 8.08}."""
    if not isinstance(iso, str) or "T" not in iso:
        return {}
    hh, mm = iso.split("T")[1][:5].split(":")
    return {key: f"{hh}:{mm}", f"{key}_h": int(hh) + int(mm) / 60}
