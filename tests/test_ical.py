import asyncio
import datetime as dt

import pytest

from dotstage.app import App
from dotstage.mods_builtin import ical
from dotstage.nodes import Context, Scene, from_dict
from dotstage.services import SERVICE_TYPES
from dotstage.util import countdown

UTC = dt.UTC
NOW = dt.datetime(2026, 12, 5, 12, 0).astimezone()  # Saturday noon, local time

ICS = """BEGIN:VCALENDAR\r
VERSION:2.0\r
BEGIN:VEVENT\r
UID:weekly\r
DTSTART;TZID=Europe/Berlin:20261207T100000\r
DTEND;TZID=Europe/Berlin:20261207T110000\r
SUMMARY:Team\\, weekly sync with a long title that is fol\r
 ded\r
RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20261216T235959Z\r
EXDATE;TZID=Europe/Berlin:20261209T100000\r
BEGIN:VALARM\r
SUMMARY:not the title\r
END:VALARM\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:weekly\r
RECURRENCE-ID;TZID=Europe/Berlin:20261214T100000\r
DTSTART;TZID=Europe/Berlin:20261214T150000\r
DTEND;TZID=Europe/Berlin:20261214T160000\r
SUMMARY:Sync (moved)\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:bday\r
DTSTART;VALUE=DATE:19900107\r
DTEND;VALUE=DATE:19900108\r
SUMMARY:Grandma's birthday\r
RRULE:FREQ=YEARLY\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:now\r
DTSTART:20261205T100000\r
DTEND:20261205T130000\r
SUMMARY:Running\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:past\r
DTSTART:20261204T100000\r
DTEND:20261204T110000\r
SUMMARY:Over\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:cancelled\r
DTSTART:20261206T100000\r
SUMMARY:Cancelled\r
STATUS:CANCELLED\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:utc\r
DTSTART:20261206T080000Z\r
DURATION:PT1H30M\r
SUMMARY:Call\r
END:VEVENT\r
END:VCALENDAR\r
"""


@pytest.fixture(autouse=True)
def berlin(monkeypatch):
    # fixed UTC+1 instead of zoneinfo: Windows has no tz database without the tzdata package
    monkeypatch.setattr(ical, "_zone", lambda name: dt.timezone(dt.timedelta(hours=1)))


def test_line_helpers():
    assert ical.unfold("A:1\r\n 2\nB:3") == ["A:12", "B:3"]
    assert ical.parse_line('ATTENDEE;CN="Doe: John";ROLE=X:mailto:a@b') == (
        "ATTENDEE", {"CN": "Doe: John", "ROLE": "X"}, "mailto:a@b")
    assert ical.unescape(r"Lunch\, then\nwalk\; ok\\") == "Lunch, then walk; ok\\"
    assert ical.parse_duration("PT1H30M") == dt.timedelta(minutes=90)
    assert ical.parse_duration("P1W2D") == dt.timedelta(days=9)


def test_upcoming_events():
    events = ical.upcoming(ICS, NOW, 40, "#ff0000")
    titles = [e["title"] for e in events]
    assert titles == ["Running", "Call", "Team, weekly sync with a long title that is folded",
                      "Sync (moved)", "Team, weekly sync with a long title that is folded",
                      "Grandma's birthday"]
    running, call, mon, moved, wed, bday = events
    assert running["when"] == "Today 10:00" and running["short"] == "10:00"  # ongoing counts as current
    assert call["ts"] == dt.datetime(2026, 12, 6, 8, tzinfo=UTC).timestamp()
    assert call["end_ts"] - call["ts"] == 5400
    # TZID: 10:00 at UTC+1 = 09:00 UTC; Wed 9th is an EXDATE, Mon 14th moved, Wed 16th last (UNTIL)
    assert mon["ts"] == dt.datetime(2026, 12, 7, 9, tzinfo=UTC).timestamp()
    assert moved["ts"] == dt.datetime(2026, 12, 14, 14, tzinfo=UTC).timestamp()
    assert wed["ts"] == dt.datetime(2026, 12, 16, 9, tzinfo=UTC).timestamp()
    assert bday["all_day"] and bday["start"].startswith("2027-01-07") and bday["when"] == "Thu 01/07"
    assert bday["short"] == "01/07" and bday["color"] == "#ff0000"
    assert ical.upcoming(ICS, NOW, 40, lang="de")[-1]["when"] == "Do 07.01."


def test_rrule_variants():
    start = dt.datetime(2026, 1, 13, 9, 0)  # a Tuesday, floating time
    limit = dt.datetime(2027, 1, 1).astimezone()

    def days(rule, s=start):
        return [t.strftime("%m-%d") for t in ical.occurrences(s, rule, limit)]

    assert days("FREQ=MONTHLY;BYDAY=2TU;COUNT=3") == ["01-13", "02-10", "03-10"]
    assert days("FREQ=MONTHLY;BYMONTHDAY=-1;COUNT=2") == ["01-31", "02-28"]
    assert days("FREQ=DAILY;INTERVAL=10;COUNT=3") == ["01-13", "01-23", "02-02"]
    assert days("FREQ=WEEKLY;INTERVAL=2;BYDAY=TU,FR;UNTIL=20260131") == ["01-13", "01-16", "01-27", "01-30"]
    assert days("FREQ=YEARLY;BYMONTH=5;BYDAY=2SU") == ["05-10"]  # Mother's day
    assert days("FREQ=YEARLY", dt.datetime(2024, 2, 29)) == ["02-29"]  # only 2024: no Feb 29th in 2025/26
    assert days("FREQ=HOURLY") == ["01-13"]  # unsupported: first date only


def test_countdown_labels():
    t0 = NOW.timestamp()
    ev = [{"ts": t0 - 600, "end_ts": t0 - 60}, {"ts": t0 + 2 * 3600 + 15 * 60, "end_ts": t0 + 3 * 3600}]
    assert countdown(ev, t0) == "in 2h 15m"  # the first one is over
    assert countdown(ev, t0 + 3600 * 2) == "in 15 min"
    assert countdown(ev, t0 + 3600 * 2, "de") == "in 15 Min."
    assert countdown(ev, t0 + 3600 * 2.5) == "now"
    assert countdown([{"ts": t0 + 3 * 86400, "end_ts": t0 + 4 * 86400, "all_day": True}], t0, "de") == "in 3 Tagen"
    assert countdown([{"ts": t0 + 86400, "end_ts": t0 + 86400}], t0) == "Tomorrow"
    assert countdown([], t0) == ""


def test_service_fetch_and_validation(tmp_path, monkeypatch):
    App(tmp_path, backend="preview")  # registers the mod's service
    cls = SERVICE_TYPES["ical"]
    with pytest.raises(ValueError):
        cls(id="calendar", calendars={"file:///etc/passwd": ""})
    with pytest.raises(ValueError):
        cls(id="calendar", calendars={"https://x/a.ics": "notacolor"})
    svc = cls(id="calendar", calendars={"webcal://x/a.ics": "", "https://x/b.ics": "#00ff00"}, days=60)
    assert list(svc.calendars) == ["https://x/a.ics", "https://x/b.ics"]
    later = dt.datetime.now() + dt.timedelta(days=1)
    one = f"BEGIN:VEVENT\nDTSTART:{later:%Y%m%dT%H%M%S}\nSUMMARY:{{title}}\nEND:VEVENT\n"
    feeds = {"https://x/a.ics": one.replace("{title}", "A"), "https://x/b.ics": one.replace("{title}", "B")}

    async def fake_get_bytes(url, headers=None, timeout=10, limit=None):
        return feeds[url].encode()

    from dotstage import mods
    monkeypatch.setattr(mods.ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    out = asyncio.run(svc.fetch())
    assert out["count"] == 2 and out["next_title"] in ("A", "B")
    assert {e["color"] for e in out["_events"]} == {"#5b9bff", "#00ff00"}
    assert out["_later"] == out["_events"][1:]
    empty = asyncio.run(cls(id="calendar").fetch())
    assert empty["count"] == 0 and empty["next_title"] == "No events"


def test_templates_and_countdown_render(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["ical"].loaded, app.mods.mods["ical"].error
    t0 = dt.datetime.now().timestamp()
    events = [{"title": "Dentist", "when": "Today 14:30", "short": "14:30", "color": "#ff7a59",
               "ts": t0 + 5400, "end_ts": t0 + 9000, "all_day": False}]
    ctx = Context(data={"calendar._events": events, "calendar._later": [], "calendar.next_title": "Dentist",
                        "calendar.next_color": "#ff7a59", "calendar.next_when": "Today 14:30"})
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = app.templates_for(size, lang)
            names = [n for n in tpls if n.startswith("ical/")]
            assert len(names) >= 2
            for name in names:
                scene = app.scenes.parse_dict(tpls[name])
                for f in range(3):
                    scene.tick(f / 10, ctx, size)
                assert scene._layer.convert("RGB").getbbox()  # something is drawn
    scene = Scene(children=[from_dict({"type": "event_countdown", "lang": "de"})])
    scene.tick(0, ctx, (64, 32))
    assert scene.children[0]._parts[0].text in ("in 1h 30m", "in 1h 29m")


def test_waste_rows_and_colors():
    t0 = NOW.timestamp()
    day = lambda d, title, color="#123456": {"title": title, "ts": t0 + d * 86400, "end_ts": t0 + d * 86400 + 3600,
                                             "color": color}
    events = [day(-1, "Over"), day(0, "Restmülltonne"), day(1, "Biotonne"), day(3, "Gelber Sack"),
              day(9, "Altpapier"), day(10, "Altglas"), day(11, "Sperrmüll"), "junk", {"title": "no ts"}]
    rows = ical.waste_rows(events, NOW, {}, "de")
    assert [(r[0], r[2], r[3]) for r in rows] == [
        ("Restmülltonne", "#8c939e", 0), ("Biotonne", "#a0612b", 1), ("Gelber Sack", "#ffd21f", 3),
        ("Altpapier", "#2f74ff", 9), ("Altglas", "#2fbf4f", 10), ("Sperrmüll", "#123456", 11)]  # unknown: calendar color
    assert [r[1] for r in rows[:3]] == ["Heute", "Morgen", "Di 08.12."]
    assert ical.waste_rows(events, NOW, {}, "en")[1][1] == "Tomorrow"
    assert ical.bin_color("Biotonne", {"BIO": "#00ff00", " ": "#ff0000"}, "") == "#00ff00"  # custom types first
    assert ical.bin_icon("#ff0000", 2).size == (14, 14)


def test_waste_pickup_renders(tmp_path):
    App(tmp_path, backend="preview")  # registers the mod's node
    t0 = dt.datetime.now().timestamp()
    events = [{"title": "Biotonne", "ts": t0 + 86400, "end_ts": t0 + 2 * 86400, "color": "#5b9bff"},
              {"title": "Papier", "ts": t0 + 3 * 86400, "end_ts": t0 + 4 * 86400, "color": "#5b9bff"}]
    for size in ((64, 32), (64, 16)):  # two lines per row, and one line with the date on the right
        scene = Scene(children=[from_dict({"type": "waste_pickup", "highlight_color": "#ff0000"})])
        scene.tick(0, Context(data={"waste._events": events}), size)
        img = scene._layer.convert("RGB")
        assert (0xa0, 0x61, 0x2b) in {c for _, c in img.getcolors(4096)}  # brown bin for Bio
        assert img.getpixel((size[0] - 1, 0))[0] > 0  # tomorrow: highlighted row
    scene = Scene(children=[from_dict({"type": "waste_pickup"})])
    scene.tick(0, Context(data={}), (64, 32))
    assert scene._layer.getbbox()  # "No pickups"


def test_a_broken_rule_keeps_the_other_events():
    ics = ICS.replace("RRULE:FREQ=YEARLY\r\n", "RRULE:FREQ=YEARLY;INTERVAL=x\r\n")
    titles = [e["title"] for e in ical.upcoming(ics, NOW, 40, "#ff0000")]
    assert "Call" in titles and "Grandma's birthday" not in titles  # broken: only its first date (1990)


def _starts(rule: str, start: dt.datetime, days: int) -> list[str]:
    return [t.strftime("%a %d.%m.") for t in ical.occurrences(start, rule, (start + dt.timedelta(days=days)).astimezone())]


def test_rules_that_combine_filters():
    monday = dt.datetime(2026, 11, 30, 9)
    assert _starts("FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR", monday, 7) == [
        "Mon 30.11.", "Tue 01.12.", "Wed 02.12.", "Thu 03.12.", "Fri 04.12.", "Mon 07.12."]
    assert len(_starts("FREQ=DAILY;BYDAY=SA;COUNT=3", monday, 60)) == 3
    assert _starts("FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13", dt.datetime(2026, 2, 13, 9), 300) == [
        "Fri 13.02.", "Fri 13.03.", "Fri 13.11."]
    assert _starts("FREQ=DAILY;BYMONTH=12;COUNT=2", dt.datetime(2026, 1, 1, 9), 400) == ["Tue 01.12.", "Wed 02.12."]
    assert _starts("FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", monday, 4000) == []  # never, and it ends


def test_a_broken_recurrence_id_keeps_the_calendar():
    ics = ("BEGIN:VEVENT\nUID:1\nRECURRENCE-ID:garbage\nDTSTART:20261205T100000\nSUMMARY:A\nEND:VEVENT\n"
           "BEGIN:VEVENT\nUID:2\nDTSTART:20261205T110000\nSUMMARY:B\nEND:VEVENT\n")
    now = dt.datetime(2026, 12, 5, 9).astimezone()
    assert [e["title"] for e in ical.upcoming(ics, now, 3)] == ["A", "B"]


def test_one_dead_calendar_keeps_the_others(tmp_path, monkeypatch):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["ical"].loaded
    day = dt.date.today() + dt.timedelta(days=2)
    dead = set()

    async def fake_get_bytes(url, headers=None, timeout=10, limit=0):
        if url in dead:
            raise OSError("HTTP Error 404")
        return f"BEGIN:VEVENT\nDTSTART;VALUE=DATE:{day:%Y%m%d}\nSUMMARY:{url[8]}\nEND:VEVENT\n".encode()

    monkeypatch.setattr("dotstage.mods.ModAPI.get_bytes", staticmethod(fake_get_bytes))
    svc = SERVICE_TYPES["ical"](id="calendar", calendars={"https://a.example/s3cret.ics": "", "https://b.example/x.ics": ""})
    first = asyncio.run(svc.fetch())
    assert first["count"] == 2 and "failed" not in first
    dead.add("https://a.example/s3cret.ics")
    out = asyncio.run(svc.fetch())
    assert out["_events"] == first["_events"] and out["failed"] == "a.example"  # the last known ones stay
    dead.add("https://b.example/x.ics")
    with pytest.raises(OSError):
        asyncio.run(svc.fetch())


def test_old_series_skip_to_now_without_losing_a_date():
    limit = dt.datetime(2026, 12, 31, tzinfo=dt.UTC)
    since = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    for rule in ("FREQ=DAILY", "FREQ=DAILY;INTERVAL=3", "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,SU", "FREQ=MONTHLY;BYMONTHDAY=31",
                 "FREQ=MONTHLY;INTERVAL=5;BYDAY=-1FR", "FREQ=YEARLY;BYMONTH=11,12;BYDAY=1MO", "FREQ=YEARLY;INTERVAL=4",
                 "FREQ=DAILY;COUNT=4000"):
        for start in (dt.datetime(2016, 12, 29, 9), dt.datetime(2018, 1, 31, 23, 30), dt.datetime(2026, 10, 30, 1)):
            every = [t for t in ical.occurrences(start, rule, limit) if t.astimezone() >= since]
            fast = list(ical.occurrences(start, rule, limit, since))
            assert [t for t in fast if t.astimezone() >= since] == every, (rule, start)
            assert "COUNT" in rule or len(fast) - len(every) < 40
