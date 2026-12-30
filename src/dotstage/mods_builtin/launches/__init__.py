"""Next rocket launches from The Space Devs Launch Library 2 (thespacedevs.com, free, no key).

Data of the next launch: name ("Falcon 9 Block 5 | NROL-53"), rocket, mission, provider, pad,
location, status ("Go", "TBD", "Hold" ...), net (local start, "Fri 11.12. 15:00"), net_ts (Unix
time, for the countdown element; "" without a launch) and countdown ("in 2h 15m", as of the last
fetch). Also count and _launches (list of {name, rocket, mission, provider, pad, location, status,
net, net_ts, countdown}).
"""

from __future__ import annotations

import datetime as dt
import math
import time
from typing import Any, ClassVar

from PIL import Image, ImageDraw
from pydantic import Field

from dotstage.i18n import Lang, strftime
from dotstage.nodes.live import LiveNode, sprite
from dotstage.services import pick
from dotstage.util import countdown

URL = "https://ll.thespacedevs.com/2.2.0/launch/upcoming/?mode=list&hide_recent_previous=true&limit={n}"
EMPTY = dict.fromkeys(("name", "rocket", "mission", "provider", "pad", "location", "status", "net",
                       "net_ts", "countdown"), "")


def launch(row: dict, now: float, lang: str) -> dict[str, Any] | None:
    """One launch of the list mode answer; None without a start time."""
    try:
        ts = dt.datetime.fromisoformat(row["net"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None
    name = str(row.get("name") or "")
    rocket, _, mission = name.partition(" | ")  # list mode names are "<rocket> | <mission>"
    return {"name": name, "rocket": rocket, "mission": row.get("mission") or mission,
            "provider": row.get("lsp_name") or "", "pad": row.get("pad") or "",
            "location": row.get("location") or "", "status": pick(row, "status.abbrev") or "",
            "net": strftime("%a %d.%m. %H:%M", lang, time.localtime(ts)), "net_ts": ts,
            "countdown": countdown([{"ts": ts}], now, lang)}


def summarize(answer: Any, now: float, lang: str = "en") -> dict[str, Any]:
    """/launch/upcoming/?mode=list -> data keys, see the module docstring."""
    rows = [x for r in pick(answer, "results") or [] if isinstance(r, dict) and (x := launch(r, now, lang))]
    return {**(rows[0] if rows else EMPTY), "count": len(rows), "_launches": rows}


ROCKET = ("..#..", ".###.", ".###.", ".#o#.", ".###.", ".rrr.", ".###.", ".###.", ".###.", ".###.", ".rrr.",
          ".###.", "#####", "##.##")
ASCENT = 14  # seconds until the rocket has left the picture


class LaunchPad(LiveNode):
    """The next rocket on its pad at night: steam and a blinking tower while it waits, more steam in
    the last minute, and at T-0 it lifts off. w/h of 0 = to the parent's edge."""

    service: str = "launches"
    rocket_color: str = "#e8eef8"
    stripe_color: str = "#e0483e"

    def render(self, size, now, data):
        w, h = size
        img = Image.new("RGBA", size)
        draw = ImageDraw.Draw(img)
        ground, cx, tall = h - 4, w // 2, len(ROCKET)
        for i in range(w * h // 110):  # stars
            glow = 90 + round(50 * math.sin(now * 1.5 + i * 2.4))
            draw.point(((i * 53 + 7) % w, (i * 29 + 3) % max(1, ground - 4)), fill=(200, 210, 255, glow))
        draw.rectangle((0, ground + 1, w, h), fill=(38, 42, 50, 255))
        ts = data.get("net_ts")
        left = ts - time.time() if isinstance(ts, int | float) else None
        # only a confirmed launch lifts off; a late "Hold" stays on the pad
        flight = -left if left is not None and left <= 0 and data.get("status") in ("Go", "In Flight", "Success") else 0
        tower = cx + 6
        for y in range(max(0, ground - tall - 3), ground + 1):
            draw.point((tower, y), fill=(120, 128, 142, 255))
            draw.point((tower + 2, y), fill=(120, 128, 142, 255))
            draw.point((tower + 1, y), fill=(70, 76, 88, 255) if y % 3 else (120, 128, 142, 255))
        if now % 1.6 < 0.8:
            draw.point((tower + 1, max(0, ground - tall - 4)), fill=(255, 50, 40, 255))
        if left is None:
            return img  # no launch known: an empty pad
        top = ground - tall + 1 - (h + 8) * (flight / ASCENT) ** 2
        if not flight:
            draw.line((cx + 3, ground - tall + 5, tower, ground - tall + 5), fill=(120, 128, 142, 255))
        if flight < ASCENT + 2:
            if flight:
                for i in range(10):  # flame
                    x = cx + round(math.sin(now * 23 + i * 1.9) * (1.4 - i * 0.1))
                    draw.line((x, top + tall, x, top + tall + 3 + (i * 7 + int(now * 10)) % 6),
                              fill=((255, 240, 170, 255), (255, 170, 40, 255), (255, 90, 20, 230))[i % 3])
            sprite(draw, ROCKET, cx - 2, top,
                   {"#": self.rocket_color, "r": self.stripe_color, "o": "#3f7fd0"})
        # smoke: a little while it waits, more in the last minute, a lot at the start
        puffs, reach = (26, w / 2) if flight and flight < 25 else (12, 14) if left < 60 and not flight else (5, 8)
        for i in range(puffs if flight < 25 else 0):
            age = (now * 0.35 + i * 0.37) % 1
            x = cx + (1 if i % 2 else -1) * (2 + age * reach * (0.5 + (i * 13 % 10) / 20))
            r = 0.6 + age * (2.6 if flight or left < 60 else 1.6)
            y = ground - age * 3 * (i % 3) / 2
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(205, 210, 220, round(190 * (1 - age))))
        return img


def setup(api) -> None:
    api.register_node("launch_pad")(LaunchPad)

    @api.register_service("launches")
    class LaunchesService(api.Service):
        """Next rocket launches worldwide, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'The next rocket launches worldwide from [The Space Devs Launch Library 2]'
              '(https://thespacedevs.com/llapi), free and without an API key. The free API allows '
              'only 15 requests an hour, so the default interval is one hour; `{launches.countdown}` '
              'is as old as the last fetch, the countdown element in the template runs live.\n\n'
              'Values of the next launch: `{launches.name}`, `{launches.rocket}`, '
              '`{launches.mission}`, `{launches.provider}`, `{launches.pad}`, `{launches.location}`, '
              '`{launches.status}` (Go, TBD, TBC, Hold ...), `{launches.net}` (local start time), '
              '`{launches.net_ts}` (Unix time for the countdown element), `{launches.countdown}`, '
              '`{launches.count}` and the list `launches._launches` with the same fields per launch. '
              'Templates: **Next launch** and **Launch pad** (element `launch_pad`: at T-0 the rocket lifts off).',
            "de": 'Die nächsten Raketenstarts weltweit aus der [The Space Devs Launch Library 2]'
              '(https://thespacedevs.com/llapi), kostenlos und ohne API-Key. Die kostenlose API '
              'erlaubt nur 15 Anfragen pro Stunde, darum ist das Intervall standardmäßig eine '
              'Stunde; `{launches.countdown}` ist so alt wie der letzte Abruf, das Countdown-Element '
              'in der Vorlage läuft live.\n\nWerte des nächsten Starts: `{launches.name}`, '
              '`{launches.rocket}`, `{launches.mission}`, `{launches.provider}`, `{launches.pad}`, '
              '`{launches.location}`, `{launches.status}` (Go, TBD, TBC, Hold ...), `{launches.net}` '
              '(lokale Startzeit), `{launches.net_ts}` (Unix-Zeit für das Countdown-Element), '
              '`{launches.countdown}`, `{launches.count}` und die Liste `launches._launches` mit '
              'denselben Feldern pro Start. Vorlagen: **Nächster Start** und **Startrampe** '
              '(Element `launch_pad`: Bei T-0 hebt die Rakete ab).',
        }

        max_launches: int = Field(5, ge=1, le=20, description="launches in the list")
        lang: Lang = Field("en", description="language of the day names and the countdown")
        interval: float = Field(3600, ge=600)  # the free API allows 15 requests an hour

        async def fetch(self) -> dict[str, Any]:
            return summarize(await api.get_json(URL.format(n=self.max_launches)), time.time(), self.lang)
