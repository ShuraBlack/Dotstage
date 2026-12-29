"""iCal / ICS calendars: upcoming events from any calendar address, no sign-in.

Data (the same keys as google_calendar, so its "Events" template works with the ID "calendar"):
next_title, next_when, next_color, count, _events (list of {title, when, short, start, color,
ts, end_ts, all_day}) and _later (the events after the next one); today = how many of them run today; failed = hosts of
calendars that could not be read (only then; their last known events stay).
Element waste_pickup: the next waste collections of a city's pickup calendar, read from _events.
"""

from __future__ import annotations

import asyncio
import calendar
import datetime as dt
import functools
import math
import re
import time
import zoneinfo
from collections.abc import Iterator
from typing import Any, ClassVar, Literal
from urllib.parse import urlsplit

from PIL import Image, ImageColor
from pydantic import Field, PrivateAttr, field_validator

from dotstage.i18n import Lang, strftime, text
from dotstage.mods_builtin.google_calendar import when
from dotstage.nodes.decor import rgba
from dotstage.nodes.primitives import Text

COLORS = ["#5b9bff", "#ff7a59", "#3ddc97", "#c77dff", "#ffd166", "#4dd8e8"]  # calendars without a color
WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


# ---- parsing (RFC 5545) ------------------------------------------------------------------------
def unfold(ics: str) -> list[str]:
    """Content lines with folding undone (a line break followed by a space or tab continues a line)."""
    return re.sub(r"\r?\n[ \t]", "", ics).splitlines()


def parse_line(line: str) -> tuple[str, dict[str, str], str]:
    """'DTSTART;TZID=Europe/Berlin:20261204T100000' -> ('DTSTART', {'TZID': 'Europe/Berlin'}, '20261204T100000')."""
    quoted = False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == ":" and not quoted:
            name, *params = line[:i].split(";")  # shortcut: ';' inside quoted parameter values breaks this
            pairs = (p.partition("=") for p in params)
            return name.upper(), {k.upper(): v.strip('"') for k, _, v in pairs}, line[i + 1:]
    return line.upper(), {}, ""


def unescape(value: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: " " if m.group(1) in "nN" else m.group(1), value).strip()


def parse_events(ics: str) -> list[dict[str, list[tuple[dict[str, str], str]]]]:
    """VEVENTs as {property: [(params, value), ...]}; nested blocks (VALARM) are skipped."""
    events, cur, depth = [], None, 0
    for line in unfold(ics):
        name, params, value = parse_line(line)
        if name == "BEGIN":
            if cur is not None:
                depth += 1
            elif value.upper() == "VEVENT":
                cur, depth = {}, 0
        elif name == "END" and cur is not None:
            if depth:
                depth -= 1
            else:
                events.append(cur)
                cur = None
        elif cur is not None and not depth:
            cur.setdefault(name, []).append((params, value))
    return events


@functools.lru_cache(maxsize=64)
def _zone(tzid: str) -> dt.tzinfo | None:
    for name in (tzid, "/".join(tzid.split("/")[-2:])):  # also "/mozilla.org/20050126_1/Europe/Berlin"
        try:
            return zoneinfo.ZoneInfo(name)
        except (KeyError, ValueError, OSError):
            pass
    # shortcut: Windows names such as "W. Europe Standard Time" (Outlook) fall back to the Pi's local
    # time, which is right for most users; map them to IANA names if remote calendars need it.
    return None


def parse_time(params: dict[str, str], value: str) -> tuple[dt.datetime, bool]:
    """-> (datetime, all_day). UTC and TZID times are aware; floating times and dates stay naive
    (= local time of the Pi), so recurrences keep their wall-clock time across DST."""
    value = value.strip()
    if params.get("VALUE") == "DATE" or len(value) == 8:
        return dt.datetime.strptime(value[:8], "%Y%m%d"), True
    t = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return t.replace(tzinfo=dt.UTC), False
    return t.replace(tzinfo=_zone(params["TZID"]) if "TZID" in params else None), False


def parse_duration(value: str) -> dt.timedelta:
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip())
    if not m:
        return dt.timedelta(0)
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    delta = dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)
    return -delta if m.group(1) == "-" else delta


def local(t: dt.datetime) -> dt.datetime:
    """Aware local time; naive (floating) times are taken as local time."""
    return t.astimezone()


# ---- recurrence --------------------------------------------------------------------------------
def _month_days(year: int, month: int, start_day: int, byday: list[tuple[int, int]],
                bymonthday: list[int]) -> list[int]:
    n = calendar.monthrange(year, month)[1]
    dates = sorted({d if d > 0 else n + 1 + d for d in bymonthday} & set(range(1, n + 1)))
    if byday:  # "2TU" = second Tuesday, "-1FR" = last Friday, "MO" = every Monday
        out = []
        for nth, wd in byday:
            days = [d for d in range(1, n + 1) if calendar.weekday(year, month, d) == wd]
            if not nth:
                out += days
            elif abs(nth) <= len(days):
                out.append(days[nth - 1 if nth > 0 else nth])
        return sorted(set(out) & set(dates) if bymonthday else set(out))  # both: Friday the 13th
    if bymonthday:
        return dates
    return [start_day] if start_day <= n else []  # e.g. the 31st is skipped in shorter months


def occurrences(start: dt.datetime, rule: str, limit: dt.datetime,
                since: dt.datetime | None = None) -> Iterator[dt.datetime]:
    """Starts of a recurring event in order, up to limit (aware); since: earlier ones are not
    needed and mostly left out. FREQ DAILY/WEEKLY/MONTHLY/YEARLY with INTERVAL, COUNT, UNTIL, BYDAY, BYMONTHDAY, BYMONTH."""
    # shortcut: BYSETPOS, BYWEEKNO, BYYEARDAY, BYHOUR/BYMINUTE, WKST, RDATE and HOURLY or finer
    # rules are ignored (such events show their base pattern or only the first date); add them
    # when a real calendar needs them.
    r = {k: v for k, _, v in (p.partition("=") for p in rule.upper().split(";") if p)}
    freq, step = r.get("FREQ", ""), max(1, int(r.get("INTERVAL") or 1))
    count = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else None
    until = parse_time({}, r["UNTIL"]) if r.get("UNTIL") else None
    byday = [(int(d[:-2] or 0), WEEKDAYS.index(d[-2:])) for d in r.get("BYDAY", "").split(",")
             if d[-2:] in WEEKDAYS and re.fullmatch(r"[+-]?\d*", d[:-2])]
    bymonthday = [int(d) for d in r.get("BYMONTHDAY", "").split(",") if re.fullmatch(r"-?\d+", d)]
    bymonth = [int(m) for m in r.get("BYMONTH", "").split(",") if m.isdigit()]
    d0 = start.date()

    def period(i: int) -> list[dt.date]:
        if freq == "DAILY":
            d = d0 + dt.timedelta(days=i * step)
            fits = (not byday or d.weekday() in {wd for _, wd in byday}) and (
                not bymonthday or d.day in _month_days(d.year, d.month, d.day, [], bymonthday))
            return [d] if fits else []
        if freq == "WEEKLY":
            monday = d0 - dt.timedelta(days=d0.weekday()) + dt.timedelta(weeks=i * step)
            return [monday + dt.timedelta(days=wd) for wd in sorted({wd for _, wd in byday} or {d0.weekday()})]
        if freq == "MONTHLY":
            y, m = divmod(d0.month - 1 + i * step, 12)
            months = [(d0.year + y, m + 1)]
        else:  # YEARLY
            months = [(d0.year + i * step, m) for m in sorted(bymonth or [d0.month])]
        return [dt.date(y, m, d) for y, m in months for d in _month_days(y, m, d0.day, byday, bymonthday)]

    days = {"DAILY": 1, "WEEKLY": 7, "MONTHLY": 28, "YEARLY": 365}.get(freq)  # shortest length of a period
    if days is None:
        yield start
        return
    first = 0
    if since and not count:  # old series: skip the years before it (whole periods, one to spare)
        longest = {"DAILY": 1, "WEEKLY": 7, "MONTHLY": 31, "YEARLY": 366}[freq]
        first = max(0, ((since.date() - d0).days - 2) // (step * longest) - 1)
    n = 0
    last = (limit.date() - d0).days + 31  # with room for the rest of a month
    for i in range(first, first + 100_000):  # hard stop for broken rules
        if i * step * days > last:
            return  # e.g. BYMONTHDAY=30 with BYMONTH=2 never happens
        for d in period(i):
            if bymonth and d.month not in bymonth:
                continue
            t = start.replace(year=d.year, month=d.month, day=d.day)
            if t < start:
                continue  # days of the first period before DTSTART
            if until and (t.date() > until[0].date() if until[1] else local(t) > local(until[0])):
                return
            n += 1
            if (count and n > count) or local(t) > limit:
                return
            yield t


# ---- waste collection ------------------------------------------------------------------------
# word in the event title (lower case) -> bin color; black bins are grey so they show on the LEDs
WASTE = {"rest": "#8c939e", "schwarz": "#8c939e", "bio": "#a0612b", "braun": "#a0612b",
         "papier": "#2f74ff", "pappe": "#2f74ff", "blau": "#2f74ff", "gelb": "#ffd21f",
         "wertstoff": "#ffd21f", "verpackung": "#ffd21f", "glas": "#2fbf4f", "grün": "#2fbf4f"}
BIN = ["..lll..", "lllllll", ".#####.", ".#d#d#.", ".#d#d#.", ".#d#d#.", ".#####."]


def bin_color(title: str, types: dict[str, str], fallback: str) -> str:
    """Color of the first word found in the title: custom types first, then the German defaults."""
    low = title.lower()
    return next((c for k, c in [*types.items(), *WASTE.items()] if k.strip() and k.strip().lower() in low), fallback)


@functools.lru_cache(maxsize=32)
def bin_icon(color: str, k: int) -> Image.Image:
    """7x7 wheelie bin in color (light lid, dark grooves), enlarged k times in whole pixels."""
    c = rgba(color)
    shade = {"#": c, "l": (*(v + (255 - v) * 2 // 5 for v in c[:3]), 255), "d": (*(v * 11 // 20 for v in c[:3]), 255)}
    img = Image.new("RGBA", (7, 7))
    for y, row in enumerate(BIN):
        for x, ch in enumerate(row):
            if ch in shade:
                img.putpixel((x, y), shade[ch])
    return img.resize((7 * k, 7 * k), Image.Resampling.NEAREST)


def waste_rows(events: Any, now: dt.datetime, types: dict[str, str], lang: str) -> list[tuple[str, str, str, int]]:
    """Pickups not over yet as (title, "Today"/"Tomorrow"/"Fri 01/09", bin color, days ahead)."""
    out = []
    for e in events if isinstance(events, list) else []:
        try:
            start, end = float(e["ts"]), float(e.get("end_ts", e["ts"]))
        except (TypeError, KeyError, ValueError, AttributeError):
            continue
        if end <= now.timestamp():
            continue  # over since the last fetch
        day = max(dt.datetime.fromtimestamp(start).date(), now.date())
        title = str(e.get("title") or "")
        out.append((title, when({"date": day.isoformat()}, now, lang),
                    bin_color(title, types, str(e.get("color") or COLORS[0])), (day - now.date()).days))
    return out


# ---- events ------------------------------------------------------------------------------------
def short_label(s: dt.datetime, all_day: bool, now: dt.datetime, lang: str) -> str:
    """At most 5 characters for list prefixes: "14:30", "Today", "Sat", "12/24" (de "24.12.")."""
    days = (s.date() - now.date()).days
    if days <= 0:
        return text("today", lang) if all_day or days < 0 else s.strftime("%H:%M")
    if days < 7:
        return strftime("%a", lang, s.timetuple())
    return s.strftime("%d.%m." if lang == "de" else "%m/%d")


def labels(s: dt.datetime, all_day: bool, now: dt.datetime, lang: str) -> dict[str, str]:
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    shown = max(s, midnight)  # running since yesterday: label it as today
    return {"when": when({"date": shown.date().isoformat()} if all_day or s < midnight
                         else {"dateTime": s.isoformat()}, now, lang),
            "short": short_label(s, all_day, now, lang)}


def upcoming(ics: str, now: dt.datetime, days: int, color: str = COLORS[0], lang: str = "en") -> list[dict]:
    """Events (and recurrences) that are running now or start within `days`, sorted by start."""
    horizon = now + dt.timedelta(days=days)
    raw = parse_events(ics)
    moved: dict[str, set[dt.datetime]] = {}  # UID -> RECURRENCE-IDs: single dates moved/changed
    for ev in raw:
        if "RECURRENCE-ID" in ev and "UID" in ev:
            try:
                moved.setdefault(ev["UID"][0][1], set()).add(local(parse_time(*ev["RECURRENCE-ID"][0])[0]))
            except ValueError:
                pass  # one broken date must not cost the whole calendar
    out = []
    for ev in raw:
        if "DTSTART" not in ev or (ev.get("STATUS") or [({}, "")])[0][1].upper() == "CANCELLED":
            continue
        try:
            start, all_day = parse_time(*ev["DTSTART"][0])
            if "DTEND" in ev:
                dur = parse_time(*ev["DTEND"][0])[0] - start
            elif "DURATION" in ev:
                dur = parse_duration(ev["DURATION"][0][1])
            else:
                dur = dt.timedelta(days=1 if all_day else 0)
        except (ValueError, TypeError):  # broken dates, or DTEND naive and DTSTART aware
            continue
        skip = set(moved.get(ev["UID"][0][1], ())) if "UID" in ev and "RRULE" in ev else set()
        for params, value in ev.get("EXDATE", []):
            for v in value.split(","):
                try:
                    skip.add(local(parse_time(params, v)[0]))
                except ValueError:
                    pass
        title = unescape(ev["SUMMARY"][0][1]) if "SUMMARY" in ev else ""
        try:
            since = now - max(dur, dt.timedelta(0))
            starts = list(occurrences(start, ev["RRULE"][0][1], horizon, since)) if "RRULE" in ev else [start]
        except (ValueError, TypeError):  # broken rule in someone else's calendar: its first date only
            starts = [start]
        for t in starts:
            s, e = local(t), local(t + dur)
            if s in skip or not (e > now or s >= now) or s >= horizon:
                continue
            out.append({"title": title or text("untitled", lang), **labels(s, all_day, now, lang), "start": s.isoformat(),
                        "color": color, "ts": s.timestamp(), "end_ts": e.timestamp(), "all_day": all_day})
    return sorted(out, key=lambda x: (x["ts"], not x["all_day"]))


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


def setup(api) -> None:
    @api.register_service("ical")
    class ICalService(api.Service):
        """Upcoming events of one or more iCal/ICS calendars (Google, Nextcloud, Outlook, iCloud ...)."""

        help: ClassVar = {
            "en": 'Shows the next events of any calendar that offers an **iCal address** (ending in '
              '`.ics` or starting with `webcal://`). No sign-in needed. Under **Calendars**, enter '
              'one address per row and optionally a color such as `#ff7a59` for its marker.\n\n'
              '- **Google Calendar:** [settings](https://calendar.google.com/calendar/r/settings) → '
              'click the calendar on the left → *Integrate calendar* → **Secret address in iCal '
              'format**.\n'
              '- **Nextcloud:** Calendar app → *…* next to the calendar → *Share* → **Share link** → '
              '*…* → **Copy subscription link**.\n'
              '- **Outlook / Microsoft 365:** [Outlook on the '
              'web](https://outlook.office.com/calendar/options/calendar/SharedCalendars) → Settings → '
              'Calendar → *Shared calendars* → **Publish a calendar**, choose *Can view all details* '
              'and copy the **ICS** link (outlook.com: [here](https://outlook.live.com/calendar/0/'
              'options/calendar/SharedCalendars)).\n'
              '- **iCloud:** in the Calendar app or on [icloud.com](https://www.icloud.com/calendar) '
              'share the calendar, turn on **Public Calendar** and copy the link.\n\n'
              'Anyone with such an address can read the calendar, so keep it private. Calendars often'
              ' update their feed only every few hours. Give the service the ID `calendar` to use '
              'the templates **Upcoming**, **Next event** and **Events**. Values: `{calendar.next_title}`,'
              ' `{calendar.next_when}`, the list `calendar._events`.\n\n**Waste collection:** most '
              'towns offer their pickup dates as an iCal address. Add it as a second iCal service '
              'with the ID `waste` and use the template **Bin day**.\n\n**Birthdays:** add a calendar '
              'that holds only birthdays (e.g. your own "Birthdays" calendar) as an iCal service with '
              'the ID `birthdays` and use the template **Birthday**. `{birthdays.today}` counts the '
              'events of today; show the scene in the playlist with the condition `birthdays.today` '
              '**set**.',
            "de": 'Zeigt die nächsten Termine aus jedem Kalender mit **iCal-Adresse** (endet auf '
              '`.ics` oder beginnt mit `webcal://`). Keine Anmeldung nötig. Unter **Kalender** pro '
              'Zeile eine Adresse eintragen, optional mit einer Farbe wie `#ff7a59` für die '
              'Markierung.\n\n'
              '- **Google Kalender:** [Einstellungen](https://calendar.google.com/calendar/r/settings) '
              '→ links den Kalender anklicken → *Kalender integrieren* → **Privatadresse im '
              'iCal-Format**.\n'
              '- **Nextcloud:** Kalender-App → *…* neben dem Kalender → *Teilen* → **Link teilen** → '
              '*…* → **Abonnement-Link kopieren**.\n'
              '- **Outlook / Microsoft 365:** [Outlook im '
              'Web](https://outlook.office.com/calendar/options/calendar/SharedCalendars) → '
              'Einstellungen → Kalender → *Freigegebene Kalender* → **Kalender veröffentlichen**, '
              '*Kann alle Details anzeigen* wählen und den **ICS**-Link kopieren (outlook.com: '
              '[hier](https://outlook.live.com/calendar/0/options/calendar/SharedCalendars)).\n'
              '- **iCloud:** in der Kalender-App oder auf [icloud.com](https://www.icloud.com/calendar)'
              ' den Kalender teilen, **Öffentlicher Kalender** einschalten und den Link kopieren.\n\n'
              'Wer die Adresse kennt, kann den Kalender lesen, also geheim halten. Viele Kalender '
              'aktualisieren ihren Feed nur alle paar Stunden. Mit der ID `calendar` passen die '
              'Vorlagen **Demnächst**, **Nächster Termin** und **Termine**. Werte: '
              '`{calendar.next_title}`, `{calendar.next_when}`, die Liste `calendar._events`.\n\n'
              '**Müllabfuhr:** Die meisten Städte bieten ihren Abfuhrkalender als iCal-Adresse an. '
              'Als zweiten iCal-Service mit der ID `waste` anlegen und die Vorlage **Müllabfuhr** '
              'nutzen.\n\n**Geburtstage:** Einen Kalender nur mit Geburtstagen (z. B. einen eigenen '
              'Kalender „Geburtstage“) als iCal-Service mit der ID `birthdays` anlegen und die Vorlage '
              '**Geburtstag** nutzen. `{birthdays.today}` zählt die Termine von heute; in der Playlist '
              'die Szene mit der Bedingung `birthdays.today` **gesetzt** zeigen.',
        }

        calendars: dict[str, str] = Field(
            default_factory=dict, description="iCal address -> marker color (empty = automatic)")
        days: int = Field(14, ge=1, le=366, description="look ahead this many days")
        max_events: int = Field(10, ge=1, le=50)
        lang: Lang = Field("en", description="language of the date labels")
        interval: float = Field(600, ge=60)

        _last: dict[str, list[dict]] = PrivateAttr(default_factory=dict)  # address -> its events at the last success

        @field_validator("calendars")
        @classmethod
        def _check(cls, value: dict[str, str]) -> dict[str, str]:
            out = {}
            for url, color in value.items():
                url = re.sub(r"^webcal://", "https://", url.strip(), flags=re.IGNORECASE)
                if not re.match(r"^https?://", url):  # urllib would also open file:// paths
                    raise ValueError(f"not an http(s) or webcal address: {url!r}")
                if color.strip():
                    ImageColor.getrgb(color.strip())  # ValueError for a bad color
                out[url] = color.strip()
            return out

        async def fetch(self) -> dict[str, Any]:
            now = dt.datetime.now().astimezone()
            events: list[dict] = []
            failed = []
            for i, (url, color) in enumerate(self.calendars.items()):
                try:
                    body = await api.get_bytes(url, timeout=20, limit=10 * 1024 * 1024)  # Google: years of history
                    self._last[url] = await asyncio.to_thread(  # big calendars take a moment on a Pi
                        upcoming, body.decode("utf-8", "replace"), now, self.days,
                        color or COLORS[i % len(COLORS)], self.lang)
                except Exception as exc:
                    failed.append(urlsplit(url).hostname or "?")
                    if len(failed) == len(self.calendars):
                        raise
                    api.log.warning("%s: calendar from %s failed: %s", self.id, failed[-1], exc)
                    self._last[url] = [{**e, **labels(dt.datetime.fromisoformat(e["start"]), e["all_day"], now, self.lang)}
                                       for e in self._last.get(url, []) if e["end_ts"] > now.timestamp()]
                events += self._last[url]
            events = sorted(events, key=lambda x: (x["ts"], not x["all_day"]))[: self.max_events]
            first = events[0] if events else {"title": text("no_events", self.lang), "when": "",
                                              "color": COLORS[0]}
            tomorrow = (now + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            return {"next_title": first["title"], "next_when": first["when"], "next_color": first["color"],
                    "count": len(events), "today": sum(e["ts"] < tomorrow for e in events),
                    "_events": events, "_later": events[1:], **({"failed": ", ".join(failed)} if failed else {})}

    @api.register_node("event_countdown")
    class Countdown(api.Widget):
        """Time until the next event of a calendar service: "in 2h 15m", "Tomorrow", "in 3 days",
        "now" while it runs. Counts live between fetches."""

        service: str = "calendar"
        font: str = "5x7"
        color: str = "#ffffff"
        color2: str | None = Field(None, description="second color: gradient from top to bottom")
        scale: int = Field(1, ge=1, le=4, description="enlarge the font; smoothed (EPX)")
        align: Literal["left", "center", "right"] = "center"
        shadow: str | None = Field(None, description="1px shadow color for text on images")
        lang: Lang = "en"
        update_hz: float = Field(1, ge=0)

        def build(self, ctx, size):
            x = {"left": 0, "right": size[0]}.get(self.align, size[0] // 2)
            y = max(0, (size[1] - ctx.font(self.font).getbbox("Ag")[3] * self.scale) // 2)
            return [Text(x=x, y=y, text="", font=self.font, color=self.color, color2=self.color2,
                         scale=self.scale, align=self.align, shadow=self.shadow)]

        def update(self, now, ctx):
            label = countdown(ctx.data.get(f"{self.service}._events") or [], time.time(), self.lang)
            if self._parts and self._parts[0].text != label:
                self._parts[0].text = label

    @api.register_node("waste_pickup")
    class WastePickup(api.Widget):
        """Next waste collections from an iCal service with the town's pickup calendar: a bin in
        the type's color, the title and Today / Tomorrow / weekday + date. Tomorrow is highlighted."""

        service: str = "waste"
        lines: int = Field(2, ge=1, le=6, description="pickups shown")
        types: dict[str, str] = Field(default_factory=dict, description=(
            "word in the event title -> bin color, checked before the built-in German types"))
        font: str = "5x7"
        small_font: str = "4x6"
        color: str = "#ffffff"
        label_color: str = "#9fb0c8"
        highlight_color: str = "#ffc34d"
        empty_text: str = "No pickups"
        lang: Lang = "en"
        update_hz: float = Field(1, ge=0)

        _rows: list = PrivateAttr(default_factory=list)

        def update(self, now, ctx):
            rows = waste_rows(ctx.data.get(f"{self.service}._events"), dt.datetime.now().astimezone(),
                              self.types, self.lang)[: self.lines]
            if rows != self._rows:  # new data, a field change or midnight
                self._rows = rows
                self.mark_dirty()

        def draw_background(self, img, draw, ctx):
            font, small = ctx.font(self.font), ctx.font(self.small_font)
            th, sh = font.getbbox("Ag")[3], small.getbbox("Ag")[3]
            w, h = img.size
            if not self._rows:
                draw.text((0, max(0, (h - th) // 2)), self.empty_text, font=font, fill=self.label_color)
                return
            rh = h // self.lines
            k = 2 if rh >= 18 else 1
            x = 7 * k + 2
            for i, (title, label, color, days) in enumerate(self._rows):
                y = i * rh
                if days == 1:  # put the bin out this evening
                    draw.rectangle((0, y, w - 1, y + rh - 2), fill=(*rgba(self.highlight_color)[:3], 70))
                img.alpha_composite(bin_icon(color, k), (0, y + (rh - 1 - 7 * k) // 2))
                fill = self.highlight_color if days == 1 else self.label_color
                two_lines = rh >= th + sh + 2
                lw = 0 if two_lines else int(small.getlength(label)) + 2
                while title and font.getbbox(title)[2] > w - x - lw:
                    title = title[:-1]  # shortcut: cut instead of scrolling; fine for "Restmüll", "Bio"
                if two_lines:
                    ty = y + (rh - 1 - th - sh - 1) // 2
                    draw.text((x, ty), title, font=font, fill=self.color)
                    draw.text((x, ty + th + 1), label, font=small, fill=fill)
                else:
                    draw.text((x, y + (rh - 1 - th) // 2), title, font=font, fill=self.color)
                    draw.text((w - lw + 2, y + (rh - 1 - sh) // 2), label, font=small, fill=fill)
