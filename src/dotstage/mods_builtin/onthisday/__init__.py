""""On this day": selected events of today's date from Wikipedia's feed API (no key).

Data: year, text, years_ago of one event that changes with every fetch, count and _items (list of
{year, text, years_ago}, newest first). Wikipedia is asked once per day.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from pydantic import Field, PrivateAttr

from dotstage.i18n import Lang

# Wikimedia asks for a descriptive User-Agent
HEADERS = {"User-Agent": "Dotstage (github.com/ShuraBlack/Dotstage)"}


def events(feed: Any, today: dt.date) -> list[dict[str, Any]]:
    """Feed answer -> [{year, text, years_ago}] in feed order; soft hyphens and extra spaces removed."""
    out = []
    for e in feed.get("selected") or [] if isinstance(feed, dict) else []:
        text = " ".join(str(e.get("text") or "").replace("\xad", "").split())
        if text and isinstance(e.get("year"), int):
            out.append({"year": e["year"], "text": text, "years_ago": today.year - e["year"]})
    return out


def setup(api) -> None:
    @api.register_service("onthisday")
    class OnThisDayService(api.Service):
        """Historic events of today's date from Wikipedia: year, text, years_ago, _items."""

        help: ClassVar = {
            "en": 'Historic events that happened on today\'s date, selected by Wikipedia editors. No key '
              'needed.\n\nEvery fetch shows the next event, so the **interval** sets how long one '
              'stays. Values: `{onthisday.year}`, `{onthisday.text}`, `{onthisday.years_ago}`, the '
              'list `onthisday._items`. Template: **On this day**.',
            "de": 'Historische Ereignisse am heutigen Datum, ausgewählt von der Wikipedia-Redaktion. '
              'Ohne Key.\n\nJeder Abruf zeigt das nächste Ereignis, das **Intervall** bestimmt also, '
              'wie lange eins stehen bleibt. Werte: `{onthisday.year}`, `{onthisday.text}`, '
              '`{onthisday.years_ago}`, die Liste `onthisday._items`. Vorlage: **An diesem Tag**.',
        }

        lang: Lang = Field("en", description="Wikipedia language")
        interval: float = Field(300, ge=30, description="seconds per event; Wikipedia is asked once per day")

        _items: list = PrivateAttr(default_factory=list)
        _key: tuple = PrivateAttr(())  # (date, lang) of _items
        _pick: int = PrivateAttr(-1)

        async def fetch(self) -> dict[str, Any]:
            today = dt.date.today()
            if self._key != (today, self.lang):
                url = (f"https://{self.lang}.wikipedia.org/api/rest_v1/feed/onthisday/selected/"
                       f"{today:%m}/{today:%d}")
                self._items = events(await api.get_json(url, HEADERS, timeout=20), today)
                self._key = (today, self.lang)
            self._pick = (self._pick + 1) % max(1, len(self._items))
            pick = self._items[self._pick] if self._items else {"year": "", "text": "", "years_ago": ""}
            return {**pick, "count": len(self._items), "_items": self._items}
