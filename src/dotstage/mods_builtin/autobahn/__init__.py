"""Traffic jams, warnings and closures on German motorways from the official Autobahn API of Die
Autobahn GmbH (https://verkehr.autobahn.de, no key). Texts are German, as the API sends them.

Data: count (current warnings), jams (those about traffic flow: queues, slow or stationary
traffic), closures (current closures, also of exits and entries), and of the most relevant warning
(longest delay first): road, location (section, e.g. "Feuerbach - Kitzingen/Schwarzach"),
direction (e.g. "Nürnberg -> Würzburg"), event (e.g. "Im Stillstand", "Unfall"), delay (minutes,
0 if not given) and text (all of it in one line). ticker: all warning texts joined for a ticker;
_items: list of {road, location, direction, event, delay, jam, text}, most relevant first.
"""

from __future__ import annotations

import asyncio
import math
import re
from typing import Any, ClassVar

from PIL import Image, ImageDraw
from pydantic import Field, field_validator

from dotstage.nodes.live import LiveNode

URL = "https://verkehr.autobahn.de/o/autobahn"
SEPARATOR = "  +++  "


def _delay(w: dict) -> int:
    try:
        return int(w.get("delayTimeValue") or 0)
    except (TypeError, ValueError):
        return 0


def _event(description: Any) -> str:
    """First line after "Ereignismeldung:", e.g. "- Im Stillstand" -> "Im Stillstand"."""
    lines = [str(line).strip() for line in description] if isinstance(description, list) else []
    if "Ereignismeldung:" in lines:
        rest = [line for line in lines[lines.index("Ereignismeldung:") + 1:] if line]
        return rest[0].lstrip("- ") if rest else ""
    return ""


def _matches(msg: dict, needle: str) -> bool:
    return needle.casefold() in f"{msg.get('title', '')} {msg.get('subtitle', '')}".casefold()


def item(road: str, w: dict) -> dict[str, Any]:
    """One warning of the API -> {road, location, direction, event, delay, jam, text}."""
    title = str(w.get("title") or "")
    location = title.split("|", 1)[1].strip() if "|" in title else title.strip()  # "A3 | Rosenhof - Kirchroth"
    direction, event, delay = str(w.get("subtitle") or "").strip(), _event(w.get("description")), _delay(w)
    text = f"{road} {location}" + (f" ({direction})" if direction else "") + (f": {event}" if event else "")
    return {"road": road, "location": location, "direction": direction, "event": event, "delay": delay,
            "jam": bool(w.get("abnormalTrafficType")), "text": text + (f", +{delay} min" if delay else "")}


def summarize(answers: dict[str, tuple[Any, Any]], needle: str = "") -> dict[str, Any]:
    """{road: (/services/warning answer, /services/closure answer)} -> data keys, see the module
    docstring. needle: only messages whose section or direction contains it."""
    items, seen, closures = [], set(), set()
    for road, (warnings, closed) in answers.items():
        for kind, payload in (("warning", warnings), ("closure", closed)):
            msgs = payload.get(kind) if isinstance(payload, dict) else None
            for m in msgs if isinstance(msgs, list) else []:
                if not isinstance(m, dict) or m.get("future") or (needle and not _matches(m, needle)):
                    continue
                key = m.get("identifier") or id(m)  # a message on two queried roads counts once
                if kind == "closure":
                    closures.add(key)
                elif key not in seen:
                    seen.add(key)
                    items.append(item(road, m))
    items.sort(key=lambda i: (-i["delay"], not i["jam"]))  # stable: API order within equal ones
    top = items[0] if items else {"road": next(iter(answers), ""), "location": "", "direction": "", "event": "",
                                  "delay": 0, "text": ""}
    return {
        **{k: top[k] for k in ("road", "location", "direction", "event", "delay", "text")},
        "count": len(items), "jams": sum(i["jam"] for i in items), "closures": len(closures),
        "ticker": SEPARATOR.join(i["text"] for i in items), "_items": items,
    }


CAR_COLORS = ((226, 232, 240), (77, 163, 255), (224, 72, 62), (255, 209, 102), (120, 130, 148), (61, 220, 151))


class RoadView(LiveNode):
    """A motorway from above. The lower side shows your roads: free traffic without a jam, with one it
    gets denser and slower the longer the delay, up to stop-and-go with brake lights. The upper side
    always flows. w/h of 0 = to the parent's edge."""

    service: str = "autobahn"

    def render(self, size, now, data):
        w, h = size
        img = Image.new("RGBA", size, (22, 58, 34, 255))
        draw = ImageDraw.Draw(img)
        lane = max(4, min(9, (h - 6) // 4))  # two lanes each way
        half = 2 * lane
        up, down = h // 2 - 1 - half, h // 2 + 2
        for y in (up, down):
            draw.rectangle((0, y, w, y + half - 1), fill=(44, 48, 56, 255))
            for x in range(0, w, 8):
                draw.line((x, y + lane, x + 3, y + lane), fill=(150, 156, 168, 255))
        draw.line((0, h // 2, w, h // 2), fill=(140, 146, 158, 255))  # crash barrier
        for i in range(w * h // 90):  # bushes
            x, y = (i * 31 + 5) % w, (i * 17) % h
            if not up - 2 < y < down + half + 1:
                draw.rectangle((x, y, x + 1, y + 1), fill=(34, 92, 50, 255))
        jam = bool(data.get("jams"))
        delay = max([i.get("delay") or 0 for i in data.get("_items") or [] if i.get("jam")], default=0) if jam else 0
        speed = 26.0 if not jam else max(2.5, 12 - delay / 5)  # pixels per second
        for n in range(4):
            slow = jam and n >= 2
            y = (up if n < 2 else down) + n % 2 * lane + (lane - 3) // 2
            v = (speed if slow else 26.0) * (1 + 0.15 * (n in (1, 2)))  # faster on the inner lane
            # stop-and-go: the same average speed, but never backwards
            go = now + 0.95 * math.sin(now * 0.9 + n) / 0.9 if slow else now
            braking = slow and math.cos(now * 0.9 + n) < 0
            gap = 9 if slow else 22
            cars = max(1, (w + 12) // gap)
            for i in range(cars):
                x = (i * gap + (0 if slow else i * 7 % 5) + n * 5 + v * go) % (cars * gap) - 8
                self._car(draw, round(x if n >= 2 else w - 6 - x), y, CAR_COLORS[(i * 3 + n) % 6], n >= 2, braking)
        return img

    @staticmethod
    def _car(draw: ImageDraw.ImageDraw, x: int, y: int, color: tuple, right: bool, braking: bool) -> None:
        draw.rectangle((x, y, x + 5, y + 2), fill=(*color, 255))
        front, back = (x + 5, x) if right else (x, x + 5)
        draw.line((x + (3 if right else 2), y, x + (3 if right else 2), y + 2), fill=(30, 40, 60, 255))  # windscreen
        for dy in (0, 2):
            draw.point((front, y + dy), fill=(255, 250, 210, 255))
            draw.point((back, y + dy), fill=(255, 20, 10, 255) if braking else (130, 20, 20, 255))


def setup(api) -> None:
    api.register_node("road_view")(RoadView)

    @api.register_service("autobahn")
    class AutobahnService(api.Service):
        """Warnings, jams and closures on chosen German motorways, see the module docstring for the
        keys."""

        help: ClassVar = {
            "en": 'Traffic jams, warnings and closures on German motorways from the official '
              '[Autobahn API](https://autobahn.api.bund.dev) of Die Autobahn GmbH, free and without '
              'an API key. The messages are in German.\n\nUnder **Motorways**, enter the roads, '
              'e.g. `A3` and `A5`. **Filter** keeps only messages whose section or direction '
              'contains the text, e.g. `Frankfurt`. The warning with the longest delay comes '
              'first.\n\nValues: `{autobahn.count}` (warnings), `{autobahn.jams}`, '
              '`{autobahn.closures}` (also of exits and entries), of the first warning '
              '`{autobahn.road}`, `{autobahn.location}`, `{autobahn.direction}`, '
              '`{autobahn.event}`, `{autobahn.delay}` (minutes) and `{autobahn.text}`, plus '
              '`{autobahn.ticker}` (all warnings for a ticker) and the list `autobahn._items`. '
              'Give the service the ID `autobahn` to use the templates **Motorway traffic** and **On the motorway**; to show '
              'it only when there is a jam, use the playlist condition `autobahn.jams` **set**.',
            "de": 'Staus, Warnungen und Sperrungen auf deutschen Autobahnen von der offiziellen '
              '[Autobahn-API](https://autobahn.api.bund.dev) der Autobahn GmbH, kostenlos und ohne '
              'API-Key.\n\nUnter **Autobahnen** die Strecken eintragen, z. B. `A3` und `A5`. '
              '**Filter** behält nur Meldungen, deren Abschnitt oder Richtung den Text enthält, '
              'z. B. `Frankfurt`. Die Warnung mit der längsten Verzögerung kommt zuerst.\n\nWerte: '
              '`{autobahn.count}` (Warnungen), `{autobahn.jams}`, `{autobahn.closures}` (auch von '
              'Aus- und Auffahrten), von der ersten Warnung `{autobahn.road}`, '
              '`{autobahn.location}`, `{autobahn.direction}`, `{autobahn.event}`, '
              '`{autobahn.delay}` (Minuten) und `{autobahn.text}`, dazu `{autobahn.ticker}` (alle '
              'Warnungen für einen Ticker) und die Liste `autobahn._items`. Mit der ID `autobahn` '
              'passen die Vorlagen **Autobahnverkehr** und **Auf der Autobahn**; damit sie nur bei Stau erscheint, die '
              'Playlist-Bedingung `autobahn.jams` **gesetzt** nutzen.',
        }

        roads: list[str] = Field(["A3"], description="motorways, e.g. A3, A5")
        filter: str = Field("", max_length=60, description="only messages whose section or direction contains this, e.g. Frankfurt")
        interval: float = Field(300, ge=120)

        @field_validator("roads")
        @classmethod
        def _check(cls, value: list[str]) -> list[str]:
            value = [r.strip()[:1].upper() + r.strip()[1:] for r in value if r.strip()]
            for road in value:
                if not re.fullmatch(r"A\d{1,3}a?", road):  # goes into the URL path
                    raise ValueError(f"not a motorway like A3: {road!r}")
            return value

        async def fetch(self) -> dict[str, Any]:
            if not self.roads:
                raise ValueError("enter at least one motorway, e.g. A3")
            answers = await asyncio.gather(*(api.get_json(f"{URL}/{road}/services/{kind}", timeout=20)
                                             for road in self.roads for kind in ("warning", "closure")))
            pairs = {road: (answers[2 * i], answers[2 * i + 1]) for i, road in enumerate(self.roads)}
            return summarize(pairs, self.filter.strip())
