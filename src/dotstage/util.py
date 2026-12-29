"""Small helpers that several mods and services need."""

from __future__ import annotations

import base64
import datetime as dt
from typing import Any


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
