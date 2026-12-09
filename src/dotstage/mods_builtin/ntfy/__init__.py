"""Phone notifications via ntfy (https://ntfy.sh or an own server): the phone publishes to a topic,
Dotstage polls it. Works from anywhere, neither side has to reach the other. On Android an
automation app (MacroDroid, Tasker) forwards every notification, on iOS a Shortcut single events.

Convention: title = the notification's title, message = its text, first tag = the app's name.

Data: app, title, text, time, color (per app; urgent ones red), count (messages of the last `keep`
minutes), more ("+2" while older ones are kept), list _items (newest first). New messages can also
pop up as Dotstage notifications (overlay + notification_list).
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import zlib
from typing import Any, ClassVar

from pydantic import Field, PrivateAttr, SecretStr

from dotstage.i18n import Lang
from dotstage.i18n import text as i18n_text
from dotstage.nodes.base import Condition
from dotstage.nodes.decor import Gradient, Icon
from dotstage.nodes.groups import ScrollingText
from dotstage.nodes.primitives import Text
from dotstage.services import get_bytes

PALETTE = ("#25d366", "#4ea1ff", "#ffb224", "#ff5c8a", "#b48cff", "#2ad4c4", "#ff7a45")
URGENT = "#ff4444"
IDLE = "#5a616c"
MAX_KEPT = 20
MESSAGE_ID = re.compile(r"[A-Za-z0-9]{1,32}")


def color_of(app: str, priority: int = 3) -> str:
    """Same app, same color; ntfy priority 5 (urgent) red."""
    if priority >= 5:
        return URGENT
    return PALETTE[zlib.crc32(app.strip().lower().encode()) % len(PALETTE)] if app else PALETTE[1]


def parse(body: bytes) -> list[dict[str, Any]]:
    """ntfy's poll answer (one JSON object per line) -> messages, oldest first."""
    out = []
    for line in body.splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if not isinstance(m, dict) or m.get("event") != "message":
            continue
        tags = m.get("tags") if isinstance(m.get("tags"), list) else []
        app = str(tags[0]) if tags else ""
        title, text = str(m.get("title") or ""), str(m.get("message") or "")
        if not title:  # a plain "curl -d hi ntfy.sh/topic": the text is the headline
            title, text = text, ""
        at = m.get("time") if isinstance(m.get("time"), int | float) else time.time()
        prio = m.get("priority") if isinstance(m.get("priority"), int) else 3
        out.append({"id": str(m.get("id", "")), "at": at, "time": time.strftime("%H:%M", time.localtime(at)),
                    "app": app, "title": title, "text": text, "color": color_of(app, prio)})
    return out


def values(items: list[dict[str, Any]]) -> dict[str, Any]:
    last = items[0] if items else {}
    return {"app": last.get("app", ""), "title": last.get("title", ""), "text": last.get("text", ""),
            "time": last.get("time", ""), "color": last.get("color", IDLE), "count": len(items),
            "more": f"+{len(items) - 1}" if len(items) > 1 else "", "_items": items}


def setup(api) -> None:
    @api.register_service("ntfy")
    class NtfyService(api.Service):
        """Phone notifications from an ntfy topic: app, title, text, time, color, count, more, _items."""

        help: ClassVar = {
            "en": 'Shows **notifications from your phone**, sent through [ntfy](https://ntfy.sh). The phone '
              'publishes to a topic and Dotstage fetches it, so this works from anywhere.\n\n'
              '- **Topic:** on ntfy.sh anyone who knows the name can read it: pick a long random one, '
              'e.g. `dotstage-k3v9q2xh7m`. Own server with login: enter an access token.\n'
              '- **Android, every notification:** in MacroDroid a macro with the trigger *Notification '
              'received* and the action *HTTP request* (POST) to `https://ntfy.sh/<topic>`, header '
              '`Title: [notification_title]` and `Tags: [app_name]`, body `[notification]`. Tasker works '
              'the same way.\n- **iPhone:** iOS does not let apps read notifications; a Shortcut '
              'automation (e.g. *Message received*) can send single events with *Get contents of URL*.\n'
              '- **Pop-up:** each new message also appears as a Dotstage notification (0 seconds = '
              'only in the notification list); switch it off to see them only in the card.\n\n'
              'Values: `{ntfy.app}`, `{ntfy.title}`, `{ntfy.text}`, `{ntfy.time}`, `{ntfy.color}`, '
              '`{ntfy.count}`, `{ntfy.more}`. Element: `phone_card`. Template: **Phone**. '
              'Anyone in the room can read what is shown.',
            "de": 'Zeigt **Benachrichtigungen von deinem Handy**, übertragen über [ntfy](https://ntfy.sh). '
              'Das Handy sendet an ein Topic und Dotstage holt es ab, das klappt also auch unterwegs.\n\n'
              '- **Topic:** auf ntfy.sh kann jeder mitlesen, der den Namen kennt: nimm einen langen '
              'zufälligen, z. B. `dotstage-k3v9q2xh7m`. Eigener Server mit Login: Zugangstoken eintragen.\n'
              '- **Android, jede Benachrichtigung:** in MacroDroid ein Makro mit dem Auslöser '
              '*Benachrichtigung erhalten* und der Aktion *HTTP-Anfrage* (POST) an '
              '`https://ntfy.sh/<topic>`, Header `Title: [notification_title]` und `Tags: [app_name]`, '
              'Body `[notification]`. Tasker geht genauso.\n- **iPhone:** iOS lässt Apps keine '
              'Benachrichtigungen lesen; eine Kurzbefehl-Automation (z. B. *Nachricht erhalten*) kann '
              'einzelne Ereignisse mit *Inhalte von URL abrufen* senden.\n- **Pop-up:** jede neue '
              'Meldung erscheint auch als Dotstage-Benachrichtigung (0 Sekunden = nur in der Liste); '
              'aus = nur in der Karte.\n\nWerte: `{ntfy.app}`, `{ntfy.title}`, `{ntfy.text}`, '
              '`{ntfy.time}`, `{ntfy.color}`, `{ntfy.count}`, `{ntfy.more}`. Element: `phone_card`. '
              'Vorlage: **Handy**. Jeder im Raum kann lesen, was angezeigt wird.',
        }

        server: str = Field("https://ntfy.sh", pattern=r"^https?://[^\s/?#]+(/[^\s?#]*)?$")
        topic: str = Field("", pattern=r"^[A-Za-z0-9_-]{0,64}$",
                           description="on ntfy.sh readable by anyone who knows it: long and random")
        token: SecretStr = Field(SecretStr(""), description="access token of a protected topic (own server)")
        notify: bool = Field(True, description="new messages also as Dotstage notifications")
        popup: float = Field(10, ge=0, le=600, description="pop-up seconds, 0 = only in the notification list")
        keep: int = Field(60, ge=1, le=1440, description="minutes a message stays on the card")
        interval: float = Field(10, ge=5)  # ntfy.sh allows a request every 5 s per client

        _items: list = PrivateAttr(default_factory=list)
        _since: str = PrivateAttr("")
        _primed: bool = PrivateAttr(False)

        async def fetch(self) -> dict[str, Any]:
            if not self.topic:
                raise ValueError("no topic set")
            # shortcut: polling (up to `interval` late); ntfy's /json stream would be instant
            since = self._since or f"{self.keep}m"
            url = f"{self.server.rstrip('/')}/{self.topic}/json?poll=1&since={urllib.parse.quote(since)}"
            token = self.token.get_secret_value()
            new = parse(await get_bytes(url, {"Authorization": f"Bearer {token}"} if token else {}))
            new = [m for m in new if m["id"] not in {i["id"] for i in self._items}]
            if new and MESSAGE_ID.fullmatch(new[-1]["id"]):
                self._since = new[-1]["id"]
            if self._primed and self.notify:  # the first poll only fills the card, no pop-ups of old ones
                for m in new:
                    title = f"{m['app']}: {m['title']}" if m["app"] else m["title"]
                    api.notify(title[:200] or "ntfy", m["text"][:1000], m["color"], self.popup)
            self._primed = True
            cutoff = time.time() - self.keep * 60
            self._items = [m for m in [*reversed(new), *self._items] if m["at"] >= cutoff][:MAX_KEPT]
            return values(self._items)

    @api.register_node("phone_card")
    class PhoneCard(api.Widget):
        """Newest phone notification of an ntfy service: app in its color, title, text, time and
        "+N" while there are more. Tall areas (e.g. 64x64) put a phone icon on top."""

        service: str = "ntfy"
        font: str = "5x7"
        small_font: str = "4x6"
        color: str = "#ffffff"
        text_color: str = "#b8c2d6"
        time_color: str = "#7a7f88"
        speed: float = Field(14, gt=0, description="pixels per second of long lines")
        tint: bool = Field(True, description="background glow in the app's color")
        empty_text: str = Field("", description="shown when there are none; empty = 'No messages' in lang")
        lang: Lang = "en"

        def build(self, ctx, size):
            w, h = size
            s = self.service
            th, sh = ctx.font(self.font).getbbox("Ag")[3], ctx.font(self.small_font).getbbox("Ag")[3]
            right = int(ctx.font(self.small_font).getlength("00:00")) + 2
            has = Condition(key=f"{s}.count")
            parts = [Gradient(colors=[f"{{{s}.color}}30", "#00000000"], direction="diagonal")] if self.tint else []
            y = 1
            if h > w * 0.75:  # tall: phone icon on top
                parts.append(Icon(icon="lucide:smartphone", size=16, x=(w - 16) // 2, y=3, color=f"{{{s}.color}}"))
                y = 22

            def line(width: int = w - 4, **kw) -> ScrollingText:
                return ScrollingText(x=2, w=width, speed=self.speed, when=has, **kw)

            parts += [
                line(y=y, h=sh, text=f"{{{s}.app}}", font=self.small_font, color=f"{{{s}.color}}", width=w - 6 - right),
                Text(x=w - 2, y=y, align="right", text=f"{{{s}.time}}", font=self.small_font, color=self.time_color,
                     when=has),
                line(y=y + sh + 2, h=th, text=f"{{{s}.title}}", font=self.font, color=self.color),
                line(y=y + sh + th + 3, h=th, text=f"{{{s}.text}}", font=self.font, color=self.text_color),
                Text(x=w - 2, y=h - sh - 1, align="right", text=f"{{{s}.more}}", font=self.small_font,
                     color=f"{{{s}.color}}", when=has),
                Text(x=w // 2, y=(h - th) // 2, align="center", text=self.empty_text or i18n_text("no_messages", self.lang),
                     font=self.font, color=IDLE, when=Condition(key=f"{s}.count", op="unset")),
            ]
            return parts
