"""News headlines from RSS 2.0, RSS 1.0 and Atom feeds (stdlib XML parser, no key).

Data: rss.headlines (all titles joined for a ticker), rss.title (newest), rss.source (its feed),
rss.count and rss._items (list of {title, source, time, ts}, newest first);
rss.failed = hosts of feeds that could not be read (only then; their last known items stay).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any, ClassVar
from urllib.parse import urlsplit

from pydantic import Field, PrivateAttr, field_validator

SEPARATOR = "  +++  "
MAX_FEED = 2 * 1024 * 1024


def clean(value: str) -> str:
    """'<b>Big</b> &amp;amp;\\n news' -> 'Big & news': no tags, entities or extra whitespace."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def _local(tag: Any) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(el: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in el if _local(c.tag) == name), None)


def _text(el: ET.Element, *names: str) -> str:
    for name in names:
        child = _child(el, name)
        if child is not None:
            return "".join(child.itertext())  # Atom type="xhtml" titles are nested elements
    return ""


def _ts(value: str) -> float | None:
    """RFC 822 (RSS pubDate) or ISO 8601 (Atom, Dublin Core) -> Unix time."""
    value = value.strip()
    for parse in (parsedate_to_datetime, dt.datetime.fromisoformat):
        try:
            t = parse(value)
            return (t if t.tzinfo else t.astimezone()).timestamp()
        except (TypeError, ValueError, IndexError):
            continue
    return None


def parse_feed(body: bytes) -> list[dict[str, Any]]:
    """RSS/Atom document -> items {title, source, time, ts} in feed order; ts None if undated."""
    root = ET.fromstring(body)
    channel = _child(root, "channel")
    source = clean(_text(root if channel is None else channel, "title"))
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        title = clean(_text(el, "title"))
        if not title:
            continue
        ts = _ts(_text(el, "pubDate", "published", "updated", "date"))
        items.append({"title": title, "source": source, "ts": ts,
                      "time": dt.datetime.fromtimestamp(ts).strftime("%H:%M") if ts else ""})
    return items


def setup(api) -> None:
    @api.register_service("rss")
    class RssService(api.Service):
        """Headlines of one or more RSS/Atom feeds: headlines, title, source, count, _items."""

        help: ClassVar = {
            "en": 'Headlines from any **RSS or Atom feed**, e.g. '
              '`https://www.tagesschau.de/xml/rss2/` or `https://feeds.bbci.co.uk/news/rss.xml`. '
              'Under **Feeds**, enter one or more addresses; their newest items are merged.\n\n'
              'Then create a scene from the template **News ticker**. Values: `{rss.headlines}` '
              '(all titles for a ticker), `{rss.title}`, `{rss.source}`, the list `rss._items`.',
            "de": 'Schlagzeilen aus jedem **RSS- oder Atom-Feed**, z. B. '
              '`https://www.tagesschau.de/xml/rss2/` oder `https://feeds.bbci.co.uk/news/rss.xml`. '
              'Unter **Feeds** eine oder mehrere Adressen eintragen; die neuesten Meldungen werden '
              'zusammengeführt.\n\nDanach eine Szene aus der Vorlage **Nachrichtenticker** anlegen. '
              'Werte: `{rss.headlines}` (alle Titel für einen Ticker), `{rss.title}`, `{rss.source}`, '
              'die Liste `rss._items`.',
        }

        feeds: list[str] = Field(default_factory=list, description="RSS/Atom addresses")
        max_items: int = Field(10, ge=1, le=50)
        interval: float = Field(900, ge=60)

        _last: dict[str, list[dict]] = PrivateAttr(default_factory=dict)  # address -> its items at the last success

        @field_validator("feeds")
        @classmethod
        def _check(cls, value: list[str]) -> list[str]:
            value = [url.strip() for url in value if url.strip()]
            for url in value:
                if not re.match(r"^https?://", url, re.IGNORECASE):  # urllib would also open file:// paths
                    raise ValueError(f"not an http(s) address: {url!r}")
            return value

        async def fetch(self) -> dict[str, Any]:
            items: list[dict] = []
            failed = []
            for url in self.feeds:
                try:
                    body = await api.get_bytes(url, timeout=20, limit=MAX_FEED)
                    self._last[url] = await asyncio.to_thread(parse_feed, body)  # seconds on a Pi for a big feed
                except Exception as exc:
                    failed.append(urlsplit(url).hostname or "?")
                    if len(failed) == len(self.feeds):
                        raise
                    api.log.warning("%s: feed from %s failed: %s", self.id, failed[-1], exc)
                items += self._last.get(url, [])
            # stable sort: undated items keep their feed order after the dated ones
            items = sorted(items, key=lambda i: -(i["ts"] or 0))[: self.max_items]
            first = items[0] if items else {"title": "", "source": ""}
            return {"headlines": SEPARATOR.join(i["title"] for i in items), "title": first["title"],
                    "source": first["source"], "count": len(items), "_items": items,
                    **({"failed": ", ".join(failed)} if failed else {})}
