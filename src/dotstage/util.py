"""Small helpers that several mods and services need."""

from __future__ import annotations

import base64
import datetime as dt
import io
import math
from typing import Any

from PIL import Image

from .i18n import strftime, text


def epoch(iso: Any) -> float | None:
    """ISO time text -> Unix time, None if it is none (without a zone: local time)."""
    try:
        return dt.datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return None


def clock(ts: float | None, now: float) -> str:
    """"18:30", with the date if it is not today; "" for None."""
    if ts is None:
        return ""
    d = dt.datetime.fromtimestamp(ts)
    return d.strftime("%H:%M" if d.date() == dt.datetime.fromtimestamp(now).date() else "%d.%m. %H:%M")


def price_level(price: float, lo: float, hi: float) -> str:
    """Which third between the lowest and the highest price it is in."""
    third = (hi - lo) / 3
    return "cheap" if price <= lo + third else "expensive" if price >= hi - third else "normal"


def basic_auth(user: str, password: str) -> dict[str, str]:
    """The header for HTTP basic auth."""
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def when(start: dict, now: dt.datetime, lang: str = "en") -> str:
    """Short label: "Today 14:00", "Tomorrow", "Fri 01/09 10:30" (de: "Heute 14:00", "Fr 09.01. 10:30")."""
    if "dateTime" in start:
        t = dt.datetime.fromisoformat(start["dateTime"]).astimezone()
        hours = t.strftime(" %H:%M")
    else:
        t = dt.datetime.fromisoformat(start["date"]).replace(tzinfo=now.tzinfo)
        hours = ""
    days = (t.date() - now.date()).days
    if days in (0, 1):
        day = text("today" if days == 0 else "tomorrow", lang)
    else:
        day = strftime("%a %d.%m." if lang == "de" else "%a %m/%d", lang, t.timetuple())
    return day + hours


def countdown(events: list[dict], now: float, lang: str = "en") -> str:
    """'in 2h 15m', 'in 40 min', 'Tomorrow', 'in 3 days', 'now'/'Today' while the first event runs."""
    ev = next((e for e in events if e.get("end_ts", 0) > now or e.get("ts", 0) >= now), None)
    if ev is None:
        return ""
    de = lang == "de"
    if ev["ts"] <= now:
        return text("today", lang) if ev.get("all_day") else ("jetzt" if de else "now")
    mins = math.ceil((ev["ts"] - now) / 60)
    days = (dt.date.fromtimestamp(ev["ts"]) - dt.date.fromtimestamp(now)).days
    if ev.get("all_day") or mins >= 24 * 60:
        if days <= 1:
            return text("tomorrow", lang)
        return f"in {days} Tagen" if de else f"in {days} days"
    if mins < 60:
        return f"in {mins} Min." if de else f"in {mins} min"
    h, m = divmod(mins, 60)
    return f"in {h}h {m:02d}m" if m else f"in {h}h"


EARTH_KM = 6371.0


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(min(1.0, a)))


def shrink(data: bytes, size: tuple[int, int]) -> Image.Image:
    """Decode a snapshot just big enough to cover size (JPEG: scaled while decoding, so a big frame
    never sits in RAM at full size)."""
    img = Image.open(io.BytesIO(data))
    img.draft("RGB", size)
    k = max(size[0] / img.width, size[1] / img.height)
    img = img.convert("RGB")
    if k < 1:
        img = img.resize((max(1, math.ceil(img.width * k)), max(1, math.ceil(img.height * k))),
                         Image.Resampling.LANCZOS)
    return img
