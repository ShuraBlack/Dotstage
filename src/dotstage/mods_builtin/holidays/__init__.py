"""Public holidays from Nager.Date (date.nager.at, no key) for a country or one of its regions.

Data: name (local name of the next holiday), date (ISO), when ("Today", "Fri 12/25"), days (until
it), is_today, countdown ("in 19 days"), count, _items (list of {name, date, when, short, days}) and
_later (the holidays after the next one).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from pydantic import Field, PrivateAttr, field_validator

from dotstage.i18n import Lang, text
from dotstage.mods_builtin.google_calendar import when

API = "https://date.nager.at/api/v3/PublicHolidays"


def countdown(days: int, lang: str) -> str:
    if days in (0, 1):
        return text("today" if days == 0 else "tomorrow", lang)
    return f"in {days} Tagen" if lang == "de" else f"in {days} days"


def upcoming(holidays: list[dict], region: str, today: dt.date) -> list[tuple[dt.date, str]]:
    """(date, local name) from today on, sorted. With a region like DE-BY: nationwide holidays and
    those of the region; with only a country: nationwide ones."""
    out = set()
    for h in holidays:
        try:
            day = dt.date.fromisoformat(h["date"])
        except (KeyError, TypeError, ValueError):
            continue
        if day >= today and (h.get("global", True) or region in (h.get("counties") or [])):
            out.add((day, str(h.get("localName") or h.get("name") or "")))
    return sorted(out)


def values(holidays: list[dict], region: str, today: dt.date, lang: str, max_items: int) -> dict[str, Any]:
    now = dt.datetime.combine(today, dt.time()).astimezone()
    items = [{"name": name, "date": day.isoformat(), "when": when({"date": day.isoformat()}, now, lang),
              "short": day.strftime("%d.%m." if lang == "de" else "%m/%d"), "days": (day - today).days}
             for day, name in upcoming(holidays, region, today)[:max_items]]
    first = items[0] if items else {"name": "", "date": "", "when": "", "days": -1}
    return {"name": first["name"], "date": first["date"], "when": first["when"], "days": first["days"],
            "is_today": first["days"] == 0, "countdown": countdown(first["days"], lang) if items else "",
            "count": len(items), "_items": items, "_later": items[1:]}


def setup(api) -> None:
    @api.register_service("holidays")
    class HolidaysService(api.Service):
        """Next public holidays: name, date, when, days, is_today, countdown, _items."""

        help: ClassVar = {
            "en": 'Public holidays from [Nager.Date](https://date.nager.at), no key needed.\n\n'
              '- **Region:** a country code like `DE`, `AT`, `US`, or a country with its state like '
              '`DE-BY` (Bavaria) to include regional holidays. With only a country, just the '
              'nationwide holidays are shown.\n\nValues: `{holidays.name}`, `{holidays.when}`, '
              '`{holidays.days}`, `{holidays.countdown}`, `{holidays.is_today}`, the list '
              '`holidays._items`. Template: **Next holiday**.',
            "de": 'Feiertage von [Nager.Date](https://date.nager.at), ohne Key.\n\n'
              '- **Region:** ein Ländercode wie `DE`, `AT`, `CH` oder ein Land mit Bundesland wie '
              '`DE-BY` (Bayern), damit regionale Feiertage dabei sind. Mit nur einem Land siehst du '
              'nur die bundesweiten Feiertage.\n\nWerte: `{holidays.name}`, `{holidays.when}`, '
              '`{holidays.days}`, `{holidays.countdown}`, `{holidays.is_today}`, die Liste '
              '`holidays._items`. Vorlage: **Nächster Feiertag**.',
        }

        # goes into the URL
        region: str = Field("DE", pattern=r"^[A-Z]{2}(-[A-Z0-9]{1,3})?$",
                            description="country code, optionally with its state, e.g. DE or DE-BY")
        max_holidays: int = Field(5, ge=1, le=20)
        lang: Lang = Field("en", description="language of the date labels")
        interval: float = Field(3600, ge=300)  # the holiday lists are cached per day

        _cache: dict = PrivateAttr(default_factory=dict)  # (day fetched, country, year) -> holidays

        @field_validator("region", mode="before")
        @classmethod
        def _upper(cls, value: Any) -> Any:
            return value.strip().upper() if isinstance(value, str) else value

        async def fetch(self) -> dict[str, Any]:
            today = dt.date.today()
            country = self.region[:2]
            self._cache = {k: v for k, v in self._cache.items() if k[0] == today}  # at most once a day
            holidays: list[dict] = []
            for year in (today.year, today.year + 1):  # late in the year the next ones are in January
                if year > today.year and len(upcoming(holidays, self.region, today)) >= self.max_holidays:
                    break
                if (today, country, year) not in self._cache:
                    self._cache[(today, country, year)] = await api.get_json(f"{API}/{year}/{country}", timeout=20)
                holidays += self._cache[(today, country, year)] or []
            return values(holidays, self.region, today, self.lang, self.max_holidays)
