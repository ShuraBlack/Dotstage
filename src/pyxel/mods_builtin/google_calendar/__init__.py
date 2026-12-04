"""Google Calendar: upcoming events.

Setup:
1. https://console.cloud.google.com -> new project -> enable "Google Calendar API".
2. OAuth consent screen: type "External", add yourself as test user.
   (In "Testing" mode Google expires the login after 7 days; publish the app to avoid that.)
3. Credentials -> OAuth client ID -> type "Desktop app". Copy client ID and client secret.
4. Pyxel -> Services -> new "google_calendar" service with id "calendar", enter both values.
5. "Verbinden", log in, copy the URL of the page that does not load (127.0.0.1) into Pyxel.

Data: calendar.next_title, calendar.next_when, calendar.count, calendar._events
(list of {title, when, start}) for the data_list widget.
"""

from __future__ import annotations

import datetime as dt
from typing import ClassVar
from urllib.parse import quote, urlencode

from pydantic import Field, SecretStr

from pyxel.auth_oauth import OAuth2PKCE, access_token
from pyxel.i18n import Lang, strftime, text


def when(start: dict, now: dt.datetime, lang: str = "en") -> str:
    """Short label: "Today 14:00", "Tomorrow", "Fri 01/09 10:30" (de: "Heute 14:00", "Fr 09.01. 10:30")."""
    if "dateTime" in start:
        t = dt.datetime.fromisoformat(start["dateTime"]).astimezone()
        clock = t.strftime(" %H:%M")
    else:
        t = dt.datetime.fromisoformat(start["date"]).replace(tzinfo=now.tzinfo)
        clock = ""
    days = (t.date() - now.date()).days
    if days in (0, 1):
        day = text("today" if days == 0 else "tomorrow", lang)
    else:
        day = strftime("%a %d.%m." if lang == "de" else "%a %m/%d", lang, t.timetuple())
    return day + clock


def setup(api) -> None:
    @api.register_service("google_calendar")
    class GoogleCalendar(api.Service):
        """Upcoming events of one calendar."""

        oauth: ClassVar = OAuth2PKCE(
            auth_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",
            scopes=("https://www.googleapis.com/auth/calendar.readonly",),
            # offline + consent: Google only returns a refresh token like this
            extra_params=(("access_type", "offline"), ("prompt", "consent")),
        )
        client_id: str = Field("", description="OAuth client ID (type: Desktop app)")
        client_secret: SecretStr = Field(SecretStr(""), description="OAuth client secret")
        calendar_id: str = Field("primary", description="'primary' or the calendar's ID")
        days: int = Field(7, ge=1, le=60, description="look ahead this many days")
        max_events: int = Field(10, ge=1, le=50)
        lang: Lang = Field("en", description="language of the date labels")
        interval: float = Field(300, ge=60)

        async def fetch(self):
            token = await access_token(self)
            now = dt.datetime.now().astimezone()
            query = urlencode({
                "timeMin": now.isoformat(), "timeMax": (now + dt.timedelta(days=self.days)).isoformat(),
                "singleEvents": "true", "orderBy": "startTime", "maxResults": self.max_events,
            })
            url = (f"https://www.googleapis.com/calendar/v3/calendars/{quote(self.calendar_id, safe='')}"
                   f"/events?{query}")
            data = await api.get_json(url, {"Authorization": f"Bearer {token}"})
            events = [
                {"title": e.get("summary") or text("untitled", self.lang), "when": when(e["start"], now, self.lang),
                 "start": e["start"].get("dateTime") or e["start"].get("date")}
                for e in (data or {}).get("items", []) if "start" in e
            ]
            first = events[0] if events else {"title": text("no_events", self.lang), "when": ""}
            return {"next_title": first["title"], "next_when": first["when"], "count": len(events),
                    "_events": events}
