"""Built-in services."""

from __future__ import annotations

import asyncio
import datetime
import json
import math
import os
import shutil
import socket
import time
from pathlib import Path
from typing import Any, ClassVar

from pydantic import Field

from ..config import TimeWindow
from ..i18n import Lang, strftime, text
from .base import Service, get_json, pick, register_service


def _local_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # no packet is sent; only picks the outgoing interface
            return s.getsockname()[0]
        except OSError:
            return ""


PROC = Path("/proc")  # Linux only; tests point it at fake files
HISTORY = 60  # samples kept for graphs: 10 minutes at the default interval


def _cpu_times(stat: str) -> tuple[int, int]:
    """(busy, total) jiffies from the first line of /proc/stat."""
    v = [int(x) for x in stat.split("\n", 1)[0].split()[1:9]]  # without guest: already in user/nice
    idle = v[3] + (v[4] if len(v) > 4 else 0)  # idle + iowait
    return sum(v) - idle, sum(v)


def _ram_percent(meminfo: str) -> float:
    kb = {k: int(v.split()[0]) for k, _, v in (line.partition(":") for line in meminfo.splitlines()) if v.strip()}
    return 100 * (1 - kb["MemAvailable"] / kb["MemTotal"])


@register_service("system")
class SystemService(Service):
    """cpu_temp (°C), cpu, ram, disk (% used), load, ip, hostname, uptime_h; _history_cpu,
    _history_temp, _history_ram: the last 60 samples for graphs."""

    help: ClassVar = {
        "en": 'Values of the Pi itself, no setup needed: `cpu_temp` (°C), `cpu` (CPU usage in %), '
          '`ram` (memory used in %), `disk` (SD card used in %), `load` (1-minute load average), '
          '`ip`, `hostname`, `uptime_h`, `time`.\n\nUse them like `{system.cpu_temp:.0f}°C` or '
          '`{system.ram:.0f}%`. The lists `system._history_cpu`, `system._history_temp` and '
          '`system._history_ram` hold the last 60 values (10 minutes at an interval of 10 s) for the'
          ' **Graph** element, even while the scene is not shown. Template: **System**.',
        "de": 'Werte des Pi selbst, ohne Einrichtung: `cpu_temp` (°C), `cpu` (CPU-Auslastung in %), '
          '`ram` (belegter Arbeitsspeicher in %), `disk` (belegte SD-Karte in %), `load` (Last der '
          'letzten Minute), `ip`, `hostname`, `uptime_h`, `time`.\n\nVerwendung z. B. '
          '`{system.cpu_temp:.0f}°C` oder `{system.ram:.0f}%`. Die Listen `system._history_cpu`, '
          '`system._history_temp` und `system._history_ram` enthalten die letzten 60 Werte (10 '
          'Minuten bei 10 s Intervall) für das Element **Diagramm**, auch solange die Szene nicht '
          'läuft. Vorlage: **System**.',
    }

    interval: float = Field(10, ge=1)

    _cpu: tuple[int, int] = (0, 0)  # busy/total jiffies at the last fetch; first value = since boot
    _history: dict[str, list[float]] = {}

    async def fetch(self) -> dict[str, Any]:
        out: dict[str, Any] = {"hostname": socket.gethostname()}
        out["ip"] = await asyncio.to_thread(_local_ip)
        temp = Path("/sys/class/thermal/thermal_zone0/temp")
        if temp.exists():
            out["cpu_temp"] = int(temp.read_text()) / 1000
        if hasattr(os, "getloadavg"):
            out["load"] = os.getloadavg()[0]
        if (PROC / "uptime").exists():
            out["uptime_h"] = float((PROC / "uptime").read_text().split()[0]) / 3600
        if (PROC / "stat").exists():
            busy, total = _cpu_times((PROC / "stat").read_text())
            if total > self._cpu[1]:
                out["cpu"] = 100 * (busy - self._cpu[0]) / (total - self._cpu[1])
            self._cpu = (busy, total)
        if (PROC / "meminfo").exists():
            out["ram"] = _ram_percent((PROC / "meminfo").read_text())
        disk = shutil.disk_usage("/")  # Windows: the current drive
        out["disk"] = 100 * disk.used / disk.total
        for name, key in (("cpu", "cpu"), ("temp", "cpu_temp"), ("ram", "ram")):
            if key in out:  # a new list object each time: graphs and lists notice the change
                values = [*self._history.get(name, []), round(out[key], 1)][-HISTORY:]
                self._history = {**self._history, name: values}
                out[f"_history_{name}"] = values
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


def _test_value(text: str) -> Any:
    """'21.5' -> 21.5, 'true' -> True, '[...]' -> list; anything that isn't JSON stays text."""
    try:
        return json.loads(text)
    except ValueError:
        return text


@register_service("testdata")
class TestDataService(Service):
    """Fixed values for trying out a scene, e.g. values={"temp": "-12"} -> {<id>.temp} = -12."""

    help: ClassVar = {
        "en": 'Fixed values for trying out a scene. Enter each value under **Values**: name → '
          'value. Numbers, `true`/`false` and JSON lists like `[{"hour": "14", "temp": 3}]` are read '
          'as such, everything else is text. Saving shows the new values right away.\n\n- **Replaces '
          'service**: the ID of a real service, e.g. `weather`. While this service is on, its values '
          'go to `{weather.…}` instead and the real service pauses; values you don\'t set keep their '
          'real value. Turn it off or delete it and the real values come back.\n- Without it the '
          'values appear under this service\'s own ID, e.g. for a scene whose service you don\'t '
          'have yet.',
        "de": 'Feste Werte zum Ausprobieren einer Szene. Trag unter **Werte** jeden Wert ein: Name '
          '→ Wert. Zahlen, `true`/`false` und JSON-Listen wie `[{"hour": "14", "temp": 3}]` werden '
          'als solche gelesen, alles andere ist Text. Nach dem Speichern siehst du die neuen Werte '
          'sofort.\n\n- **Ersetzt Dienst**: die ID eines echten Dienstes, z. B. `weather`. Solange '
          'dieser Dienst an ist, landen seine Werte stattdessen unter `{weather.…}` und der echte '
          'Dienst pausiert; Werte, die du nicht setzt, behalten ihren echten Wert. Schalte ihn aus '
          'oder lösche ihn, dann kommen die echten Werte zurück.\n- Ohne das erscheinen die Werte '
          'unter der eigenen ID dieses Dienstes, z. B. für eine Szene, deren Dienst du noch nicht hast.',
    }

    values: dict[str, str] = {}
    replaces: str = Field("", pattern=r"^[A-Za-z0-9_-]{0,64}$",
                          description="ID of a real service to stand in for while this one is on")
    interval: float = Field(3600, ge=1, description="seconds between fetches")

    def renamed_refs(self, old: str, new: str) -> dict[str, Any]:
        return {"replaces": new} if self.replaces == old else {}

    async def fetch(self) -> dict[str, Any]:
        return {key: _test_value(value) for key, value in self.values.items()}


class NamedWindow(TimeWindow):
    name: str = Field(pattern=r"^\w+$", description="data key: true inside the window, false outside")


@register_service("time")
class TimeService(Service):
    """Local date and time as values, and named time windows that are true/false (for conditions)."""

    help: ClassVar = {
        "en": 'Date and time as values, mainly to show or hide elements by time: give an element the '
          '**condition** `time.night` *is set*.\n\n- **Time windows**: each has a **name**, from/to and the '
          'days; its value is `true` inside the window, otherwise `false`. *To* before *from* runs over '
          'midnight (e.g. 22:00 to 06:00), the night then belongs to the evening\'s weekday. Both can also '
          'follow sunrise or sunset at your place.\n- Always there: '
          '`hour`, `minute`, `hhmm` (e.g. `1430`, so `time.hhmm > 2200` works), `time` (`14:30`), `date` '
          '(`2026-12-24`), `day`, `month`, `year`, `weekday` (1 = Monday … 7 = Sunday), `weekday_name`, '
          '`week`, `day_of_year`, `weekend` (`true` on Saturday and Sunday).\n\nWith the ID `time` the '
          'values are `{time.hour}`, `{time.night}` …; they update every few seconds.',
        "de": 'Datum und Uhrzeit als Werte, vor allem um Elemente nach Zeit ein- und auszublenden: gib '
          'einem Element die **Bedingung** `time.night` *ist gesetzt*.\n\n- **Zeitfenster**: jedes hat '
          'einen **Namen**, von/bis und die Tage; sein Wert ist `true` innerhalb des Fensters, sonst '
          '`false`. *Bis* vor *von* geht über Mitternacht (z. B. 22:00 bis 06:00), die Nacht zählt dann zum '
          'Wochentag des Abends. Beide können sich auch nach Sonnenauf- oder -untergang an deinem Ort '
          'richten.\n- Immer da: `hour`, `minute`, `hhmm` (z. B. `1430`, so klappt '
          '`time.hhmm > 2200`), `time` (`14:30`), `date` (`2026-12-24`), `day`, `month`, `year`, '
          '`weekday` (1 = Montag … 7 = Sonntag), `weekday_name`, `week`, `day_of_year`, `weekend` (`true` '
          'am Samstag und Sonntag).\n\nMit der ID `time` heißen die Werte `{time.hour}`, `{time.night}` …; '
          'sie werden alle paar Sekunden aktualisiert.',
    }

    windows: list[NamedWindow] = Field(default_factory=list)
    lang: Lang = Field("de", description="language of weekday_name")
    interval: float = Field(5, ge=1, le=60, description="seconds between updates")

    async def fetch(self) -> dict[str, Any]:
        return self.values(time.localtime())

    def values(self, t: time.struct_time) -> dict[str, Any]:
        out: dict[str, Any] = {
            "hour": t.tm_hour, "minute": t.tm_min, "hhmm": t.tm_hour * 100 + t.tm_min,
            "time": f"{t.tm_hour:02d}:{t.tm_min:02d}", "date": f"{t.tm_year}-{t.tm_mon:02d}-{t.tm_mday:02d}",
            "day": t.tm_mday, "month": t.tm_mon, "year": t.tm_year, "weekday": t.tm_wday + 1,
            "weekday_name": strftime("%A", self.lang, t),
            "week": datetime.date(t.tm_year, t.tm_mon, t.tm_mday).isocalendar().week,
            "day_of_year": t.tm_yday, "weekend": t.tm_wday >= 5,
        }
        return out | {w.name: w.active(t) for w in self.windows}


MOON = [("new moon", "Neumond"), ("waxing crescent", "zunehmende Sichel"),
        ("first quarter", "erstes Viertel"), ("waxing gibbous", "zunehmender Mond"),
        ("full moon", "Vollmond"), ("waning gibbous", "abnehmender Mond"),
        ("last quarter", "letztes Viertel"), ("waning crescent", "abnehmende Sichel")]


def moon_phase(t: float) -> float:
    """Moon age as a fraction of the synodic month for a Unix time: 0 = new, 0.5 = full moon."""
    # shortcut: mean lunation from the new moon of 2000-01-06 18:14 UTC, off by up to ~half a day
    # (phase +-0.02); add the periodic terms (Meeus ch. 49) if exact dates matter.
    return (t / 86400 - 10962.6) / 29.530588853 % 1


def _moon(t: float, lang: str) -> dict[str, Any]:
    phase = moon_phase(t)
    return {"moon_phase": round(phase, 3), "moon_illumination": round(50 * (1 - math.cos(2 * math.pi * phase))),
            "moon_name": MOON[round(phase * 8) % 8][1 if lang == "de" else 0]}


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
    code, text, is_day, today_min, today_max, sunrise, sunset (HH:MM), sunrise_h, sunset_h,
    moon_phase (0 = new, 0.5 = full), moon_illumination (%), moon_name.
    Forecast lists: _daily ({day, date, code, min, max, precip} per day, today first) and _hourly
    ({hour, temp, code, precip} for the next 24 hours); precip = chance of rain in %."""

    help: ClassVar = {
        "en": 'Current weather from [open-meteo.com](https://open-meteo.com), free and without an API'
          ' key.\n\n**Finding your coordinates:** right-click your place in [Google '
          'Maps](https://www.google.com/maps); the first menu entry shows latitude and longitude '
          'and copies them with one click. Or search on [latlong.net](https://www.latlong.net). '
          'Dot or comma both work as decimal separator, e.g. `52.52` and `13.41` for '
          'Berlin.\n\nopen-meteo updates about every 15 minutes, so a shorter interval brings no '
          'new data. The elements `sky`, `weather_icon` and `forecast` use this service '
          'automatically when its ID is `weather`.\n\n**Forecast:** `_daily` holds one entry per '
          'day (today first, **Days ahead** in total) and `_hourly` the next 24 hours. The element '
          '`forecast` shows the days; a `graph` with data source `weather._hourly` and field '
          '`temp` draws the temperature curve. Templates: **Forecast**.\n\n**Sun and moon:** `sunrise`, '
          '`sunset` (HH:MM), `moon_phase` (0 = new moon, 0.5 = full moon), `moon_illumination` (%) '
          'and `moon_name`. The element `moon` draws the phase. Template: **Sun & moon**.',
        "de": 'Aktuelles Wetter von [open-meteo.com](https://open-meteo.com), kostenlos und ohne '
          'API-Key.\n\n**Koordinaten finden:** In [Google Maps](https://www.google.com/maps) mit '
          'der rechten Maustaste auf deinen Ort klicken; der erste Eintrag zeigt Breiten- und '
          'Längengrad und kopiert sie mit einem Klick. Oder auf '
          '[latlong.net](https://www.latlong.net) suchen. Punkt und Komma gehen beide als '
          'Dezimaltrenner, z. B. `52.52` und `13.41` für Berlin.\n\nopen-meteo aktualisiert etwa '
          'alle 15 Minuten, ein kürzeres Intervall bringt keine neuen Daten. Die Elemente `sky`, '
          '`weather_icon` und `forecast` nutzen diesen Service automatisch, wenn seine ID '
          '`weather` ist.\n\n**Vorhersage:** `_daily` enthält einen Eintrag pro Tag (heute zuerst, '
          'insgesamt **Tage voraus**) und `_hourly` die nächsten 24 Stunden. Das Element '
          '`forecast` zeigt die Tage; ein `graph` mit Datenquelle `weather._hourly` und Feld `temp` zeichnet die '
          'Temperaturkurve. Vorlagen: **Vorhersage**.\n\n**Sonne und Mond:** `sunrise`, `sunset` '
          '(HH:MM), `moon_phase` (0 = Neumond, 0,5 = Vollmond), `moon_illumination` (%) und '
          '`moon_name`. Das Element `moon` zeichnet die Mondphase. Vorlage: **Sonne & Mond**.',
    }

    latitude: float | None = Field(None, ge=-90, le=90, description="empty = location from the settings")
    longitude: float | None = Field(None, ge=-180, le=180, description="empty = location from the settings")
    lang: Lang = Field("en", description="language of text")
    days: int = Field(4, ge=1, le=16, description="days in the forecast list _daily, today included")
    interval: float = Field(900, ge=60)

    async def fetch(self) -> dict[str, Any]:
        lat, lon = self.place()
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,apparent_temperature,relative_humidity_2m,"
            "wind_speed_10m,weather_code,is_day"
            "&daily=temperature_2m_min,temperature_2m_max,sunrise,sunset,weather_code,"
            f"precipitation_probability_max&forecast_days={self.days}"
            "&hourly=temperature_2m,weather_code,precipitation_probability&forecast_hours=24"
            "&timezone=auto"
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
            "_daily": _daily(data.get("daily") or {}, self.lang),
            "_hourly": _hourly(data.get("hourly") or {}),
            **_moon(time.time(), self.lang),
        }


def _column(block: dict, key: str, i: int) -> Any:
    values = block.get(key) or []
    return values[i] if i < len(values) else None


def _daily(block: dict, lang: str) -> list[dict[str, Any]]:
    """open-meteo "daily" columns -> rows; day = "Today" / short weekday in lang."""
    out = []
    for i, date in enumerate(block.get("time") or []):
        try:
            day = text("today", lang) if i == 0 else strftime("%a", lang, time.strptime(date, "%Y-%m-%d"))
        except (TypeError, ValueError):
            continue
        out.append({"day": day, "date": date, "code": _column(block, "weather_code", i),
                    "min": _column(block, "temperature_2m_min", i),
                    "max": _column(block, "temperature_2m_max", i),
                    "precip": _column(block, "precipitation_probability_max", i)})
    return out


def _hourly(block: dict) -> list[dict[str, Any]]:
    """open-meteo "hourly" columns (from the current hour) -> rows with hour = "14"."""
    return [{"hour": str(t)[11:13], "temp": _column(block, "temperature_2m", i),
             "code": _column(block, "weather_code", i), "precip": _column(block, "precipitation_probability", i)}
            for i, t in enumerate(block.get("time") or [])]


def _sun(key: str, iso: Any) -> dict[str, Any]:
    """'2026-12-04T08:05' (local time) -> {"sunrise": "08:05", "sunrise_h": 8.08}."""
    if not isinstance(iso, str) or "T" not in iso:
        return {}
    hh, mm = iso.split("T")[1][:5].split(":")
    return {key: f"{hh}:{mm}", f"{key}_h": int(hh) + int(mm) / 60}
