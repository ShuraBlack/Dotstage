import asyncio
import datetime as dt
import time

import pytest

from dotstage.mods import ModAPI
from dotstage.mods_builtin.transit import (
    parse_departures,
    parse_journeys,
    parse_plan,
    parse_stoptimes,
    short_line,
    short_place,
)
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

NOW = dt.datetime(2026, 12, 5, 14, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))


def _at(minutes: float) -> str:
    return (NOW + dt.timedelta(minutes=minutes)).isoformat()


def _dep(name, product, direction, planned, delay=0, cancelled=False, **extra):
    """One departure as transport.rest v6 returns it (trimmed)."""
    d = {
        "tripId": f"1|{name}|{planned}", "stop": {"type": "stop", "id": "8011155",
                                                   "name": "S+U Alexanderplatz Bhf (Berlin)"},
        "when": None if cancelled else _at(planned + delay), "plannedWhen": _at(planned),
        "delay": None if cancelled else delay * 60, "platform": None if cancelled else "2",
        "plannedPlatform": "2", "direction": direction,
        "line": {"type": "line", "name": name, "productName": name.split()[0], "product": product},
        "remarks": [],
    }
    if cancelled:
        d["cancelled"] = True
    return {**d, **extra}


PAYLOAD = {"departures": [
    _dep("STR M4", "tram", "S Hackescher Markt (Berlin)", 4, delay=2),
    _dep("U 2", "subway", "U Pankow (Berlin)", 1),
    _dep("S 5", "suburban", "S Westkreuz (Berlin)", 3, cancelled=True),
    _dep("Bus 100", "bus", "S+U Zoologischer Garten Bhf (Berlin)", 6),
    _dep("RE 1", "regionalExpress", "Magdeburg, Hauptbahnhof", 9),
    _dep("ICE 1601", "nationalExpress", "München Hbf", 17),
    _dep("S 7", "suburban", "Potsdam Hbf", -2),  # already gone
    {"line": None, "when": "garbage"},  # broken entries are skipped
    "nonsense",
], "realtimeDataUpdatedAt": 1796400000}


UTC = dt.UTC


def _utc(minutes: float) -> str:
    return (NOW + dt.timedelta(minutes=minutes)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _st(mode, route, display, trip, color, text_color, headsign, planned, delay=0, track=None,
        cancelled=False, stop="S+U Alexanderplatz Bhf (Berlin)"):
    """One MOTIS stopTime as api.transitous.org/api/v6/stoptimes returns it (trimmed real sample)."""
    return {
        "place": {"name": stop, "stopId": "de-VBB_de:11000:900100003::5",
                  "parentId": "de-VBB_de:11000:900100003", "tz": "Europe/Berlin",
                  "arrival": _utc(planned + delay), "departure": _utc(planned + delay),
                  "scheduledArrival": _utc(planned), "scheduledDeparture": _utc(planned),
                  **({"scheduledTrack": track, "track": track} if track else {}),
                  "cancelled": cancelled, "departureTimestampReason": "PREDICTED"},
        "mode": mode, "realTime": True, "headsign": headsign,
        "tripTo": {"name": headsign, "stopId": "x"}, "agencyName": "Berliner Verkehrsbetriebe",
        **({"routeColor": color, "routeTextColor": text_color} if color else {}),
        "routeShortName": route, "displayName": display, "tripShortName": trip,
        "pickupDropoffType": "NORMAL", "cancelled": cancelled, "tripCancelled": cancelled,
        "source": "de_VBB.gtfs.zip/stop_times.txt:465558:465581",
    }


STOPTIMES = {
    "place": {"name": "S+U Alexanderplatz Bhf (Berlin)", "stopId": "de-DELFI_de:11000:900100003",
              "tz": "Europe/Berlin", "modes": ["REGIONAL_RAIL", "SUBURBAN", "SUBWAY", "BUS"]},
    "stopTimes": [
        _st("SUBWAY", "U8", "U8", "", "224f86", "ffffff", "S+U Hermannstr. (Berlin)", 1, track="1 (U8)"),
        _st("SUBURBAN", "S3", "S3", "3211", "0066ad", "ffffff", "S Erkner Bhf", 3, cancelled=True),
        _st("SUBWAY", "U3", "U3", "1101496", "ffdc01", "000000", "Barmbek", 4, track="3"),
        _st("BUS", "17", "17", "1100553", "62685f", "ffffff", "U S Barmbek", 5, delay=1, track="1"),
        _st("TRAM", "M1", "M1", "", None, None, "Niederschönhausen, Schillerstr.", 7),
        _st("REGIONAL_RAIL", "RB55", "RB55 (77365)", "077365", "ff6600", "ffffff", "Schliersee", 8,
            track="32"),
        _st("LONG_DISTANCE", "62", "IC 115", "IC 115", None, None, "Salzburg Hbf", 9, delay=3,
            track="11"),
        _st("COACH", "N850", "N850", "", "73d700", "ffffff", "Hamburg ZOB", 12),
        _st("BUS", "3", "3", "1100756", "000000", "ffffff", "Kraftwerk Tiefstack", -3),  # gone
        {"place": {"name": "broken"}, "mode": "BUS"},  # no times: skipped
        "nonsense",
    ],
    "previousPageCursor": "EARLIER|1796429400", "nextPageCursor": "LATER|1796430120",
}


def test_parse_transitous_stoptimes():
    rows = parse_stoptimes(STOPTIMES, NOW.timestamp())
    assert [r["line"] for r in rows] == ["U8", "S3", "U3", "17", "M1", "RB55", "IC", "N850"]
    u8, s3, u3, bus, tram, rb, ic, coach = rows
    assert (u8["direction"], u8["minutes"], u8["platform"], u8["product"]) == ("Hermannstr.", 1, "1 (U8)", "subway")
    assert (u8["color"], u8["text_color"]) == ("#224f86", "#ffffff")
    assert (u3["color"], u3["text_color"]) == ("#ffdc01", "#000000")  # yellow badge, black text
    assert s3["cancelled"] and s3["delay"] == 0 and s3["platform"] == ""
    assert (bus["minutes"], bus["delay"], bus["product"]) == (6, 1, "bus")
    assert tram["color"] is None and tram["product"] == "tram"
    assert (rb["product"], ic["product"], ic["delay"], ic["minutes"]) == ("regional", "national", 3, 12)
    assert coach["product"] == "national"  # coaches hide together with long-distance trains
    assert parse_stoptimes(None, 0) == [] and parse_stoptimes({"error": "x"}, 0) == []
    hidden = frozenset({"national", "subway"})
    assert [r["line"] for r in parse_stoptimes(STOPTIMES, NOW.timestamp(), 5, hidden)] == ["17", "M1", "RB55"]


def test_line_and_place_names():
    assert short_line("Bus 100", "bus") == "100"
    assert short_line("STR M10", "tram") == "M10"
    assert short_line("S 5", "suburban") == "S5"
    assert short_line("ICE 1601", "nationalExpress") == "ICE"
    assert short_line("", "bus") == "?"
    assert short_line("RB55 (77365)", "regional") == "RB55"
    assert short_place("S+U Alexanderplatz Bhf (Berlin)") == "Alexanderplatz"
    assert short_place("U Turmstr.") == "Turmstr."
    assert short_place("U S Barmbek") == "Barmbek"
    assert short_place("Magdeburg, Hauptbahnhof") == "Magdeburg, Hauptbahnhof"


def test_parse_delays_cancellations_and_order():
    rows = parse_departures(PAYLOAD, NOW.timestamp())
    assert [r["line"] for r in rows] == ["U2", "S5", "M4", "100", "RE1", "ICE"]
    tram = rows[2]
    assert tram["minutes"] == 6 and tram["delay"] == 2 and tram["direction"] == "Hackescher Markt"
    s5 = rows[1]
    assert s5["cancelled"] and s5["minutes"] == 3 and s5["delay"] == 0 and s5["platform"] == "2"
    assert rows[4]["product"] == "regional" and rows[5]["product"] == "national"
    assert parse_departures([PAYLOAD["departures"][1]], NOW.timestamp())[0]["line"] == "U2"  # bare list
    assert parse_departures(None, 0) == [] and parse_departures({"error": "x"}, 0) == []


def test_walking_time_and_product_filter():
    now = NOW.timestamp()
    assert [r["line"] for r in parse_departures(PAYLOAD, now, walk=5)] == ["M4", "100", "RE1", "ICE"]
    hidden = frozenset({"bus", "national", "subway"})
    assert [r["line"] for r in parse_departures(PAYLOAD, now, 0, hidden)] == ["S5", "M4", "RE1"]


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return STOPTIMES if "transitous" in url else PAYLOAD

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: NOW.timestamp())
    svc = SERVICE_TYPES["transit"](id="transit", station=" de-DELFI_de:11000:900100003 ", walk=2,
                                   results=3, subway=False, national=False)
    assert svc.server == "transitous" and svc.interval >= 60
    out = asyncio.run(svc.fetch())
    url, headers = calls[0]
    assert url.startswith("https://api.transitous.org/api/v6/stoptimes?stopId=de-DELFI_de:11000:900100003&n=10")
    assert "time=2026-12-05T13:02:00Z" in url  # starts when you can be at the stop
    assert "mode=BUS,TRAM,SUBURBAN,REGIONAL_RAIL,REGIONAL_FAST_RAIL,RAIL,FERRY," in url
    assert headers["User-Agent"].startswith("Dotstage/") and "github.com" in headers["User-Agent"]
    assert out["station"] == "Alexanderplatz" and out["count"] == 3
    assert [r["line"] for r in out["_departures"]] == ["S3", "17", "M1"]
    # the cancelled S3 is not "next"
    assert (out["next_line"], out["next_direction"], out["next_minutes"]) == ("17", "Barmbek", 6)

    # transport.rest servers (e.g. VBB) keep working
    svc = SERVICE_TYPES["transit"](id="transit", station="900100003", walk=2, results=3, subway=False,
                                   server="https://v6.vbb.transport.rest/")
    out = asyncio.run(svc.fetch())
    assert calls[1][0].startswith("https://v6.vbb.transport.rest/stops/900100003/departures?duration=62")
    assert out["station"] == "Alexanderplatz" and out["count"] == 3
    assert [r["line"] for r in out["_departures"]] == ["S5", "M4", "100"]
    assert (out["next_line"], out["next_direction"], out["next_minutes"]) == ("M4", "Hackescher Markt", 6)
    with pytest.raises(ValueError):
        SERVICE_TYPES["transit"](id="transit", server="ftp://example.org")


def test_board_and_templates_render(app):
    rows = parse_stoptimes(STOPTIMES, NOW.timestamp()) + parse_departures(PAYLOAD, NOW.timestamp())
    for r in rows:
        r.pop("when")  # static sample data: the board falls back to "minutes"
    data = {"transit._departures": rows, "transit.station": "Alexanderplatz"}
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("transit/")}
            assert tpls
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                for f in range(3):
                    scene.tick(f / 10, Context(data=data), size)
                assert scene._layer.convert("RGB").getbbox()
    assert app.templates_for((64, 32), "de")["transit/departures"]["name"] == "Abfahrten"


def test_board_counts_down_and_drops_departed(app, monkeypatch):
    from dotstage.nodes import from_dict

    t = NOW.timestamp()
    clock = [t]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    board = from_dict({"type": "departure_board", "lang": "de"})
    ctx = Context(data={"transit._departures": [
        {"line": "U2", "direction": "Pankow", "product": "subway", "when": t + 30},
        {"line": "S5", "direction": "Westkreuz", "product": "suburban", "when": t + 200, "delay": 3},
        {"line": "M4", "direction": "A very long destination that scrolls", "product": "tram", "when": t + 400},
    ]})
    board.tick(0, ctx, (64, 64))
    assert [(r[1], r[2]) for r in board._rows] == [("jetzt", False), ("3", True), ("6", False)]
    assert board._rows[2][5] == 0  # a long destination rests at its start first
    board.tick(5, ctx, (64, 64))
    assert board._rows[2][5] > 0  # ...then scrolls
    clock[0] = t + 60
    board.tick(5.1, ctx, (64, 64))
    assert [r[0]["line"] for r in board._rows] == ["S5", "M4"]  # U2 has left


def test_line_number_stays_readable():
    from dotstage.mods_builtin.transit import readable

    assert readable("#ffffff", "#1d5fc4") == "#ffffff"  # fine as it is
    assert readable("#000000", "#ffdc01") == "#000000"
    assert readable("#ffffff", "#ffdc01") == "#000000"  # white on yellow: unreadable -> black
    assert readable("#202020", "#1a1a1a") == "#ffffff"  # dark on dark -> white
    assert readable("nonsense", "#000000") == "nonsense"  # unknown colors are left alone



def _leg(mode, route, start, end, color=None, track=None, delay=0, cancelled=False):
    """A MOTIS /plan leg (trimmed real sample)."""
    return {"mode": mode, "routeShortName": route, "displayName": route,
            "startTime": _utc(start + delay), "scheduledStartTime": _utc(start), "endTime": _utc(end),
            "from": {"name": "x", **({"track": track} if track else {})}, "to": {"name": "y"},
            **({"routeColor": color, "routeTextColor": "ffffff"} if color else {}), "cancelled": cancelled}


PLAN = {
    "from": {"name": "S+U Alexanderplatz Bhf (Berlin)"}, "to": {"name": "S+U Zoologischer Garten Bhf (Berlin)"},
    "itineraries": [
        {"endTime": _utc(16), "transfers": 0, "legs": [_leg("SUBURBAN", "S3", 4, 16, "0066ad", track="4")]},
        {"endTime": _utc(30), "transfers": 1, "legs": [
            _leg("WALK", None, 1, 2), _leg("SUBWAY", "U2", 2, 14, delay=1), _leg("BUS", "100", 18, 30)]},
        {"endTime": _utc(40), "transfers": 0, "legs": [_leg("LONG_DISTANCE", "ICE", 20, 40)]},
        {"endTime": "garbage", "legs": [_leg("BUS", "1", 3, 5)]},  # broken: skipped
        "nonsense",
    ],
}


def test_connections_to_a_destination():
    now = NOW.timestamp()
    rows = parse_plan(PLAN, now)
    assert [r["line"] for r in rows] == ["U2", "S3", "ICE"]  # by departure, walking legs skipped
    u2, s3, _ = rows
    assert (u2["minutes"], u2["delay"], u2["transfers"], u2["duration"]) == (3, 1, 1, 27)
    assert u2["direction"] == "Zoologischer Garten · 27 min · +100"
    assert (s3["direction"], s3["platform"], s3["color"]) == ("Zoologischer Garten · 12 min", "4", "#0066ad")
    assert [r["line"] for r in parse_plan(PLAN, now, 0, frozenset({"bus"}))] == ["S3", "ICE"]  # uses a bus
    assert parse_plan(None, 0) == [] and parse_plan({"error": "x"}, 0) == []

    journeys = {"journeys": [{"legs": [
        {"walking": True, "departure": _at(0), "arrival": _at(2)},
        {"departure": _at(5), "plannedDeparture": _at(4), "departureDelay": 60, "arrival": _at(17),
         "departurePlatform": "4", "line": {"name": "S 3", "product": "suburban"},
         "origin": {"name": "S+U Alexanderplatz Bhf (Berlin)"}, "destination": {"name": "S+U Zoologischer Garten Bhf (Berlin)"}},
    ]}, {"legs": []}, "nonsense"]}
    (row,) = parse_journeys(journeys, now)
    assert (row["line"], row["minutes"], row["delay"], row["platform"]) == ("S3", 5, 1, "4")
    assert row["direction"] == "Zoologischer Garten · 12 min"


def test_service_fetches_connections(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return PLAN

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(time, "time", lambda: NOW.timestamp())
    svc = SERVICE_TYPES["transit"](id="transit", station="de-DELFI_de:11000:900100003",
                                   to=" de-DELFI_de:11000:900023201 ", results=2)
    out = asyncio.run(svc.fetch())
    assert calls[0].startswith("https://api.transitous.org/api/v5/plan?fromPlace=de-DELFI_de:11000:900100003"
                               "&toPlace=de-DELFI_de:11000:900023201")
    assert (out["station"], out["destination"], out["count"]) == ("Alexanderplatz", "Zoologischer Garten", 2)
    assert (out["next_line"], out["next_minutes"], out["next_duration"], out["next_transfers"]) == ("U2", 3, 27, 1)
    assert out["next_arrival"] == dt.datetime.fromtimestamp(NOW.timestamp() + 30 * 60).strftime("%H:%M")


def test_board_cancelled_colors(app):
    from dotstage.nodes import Scene, from_dict

    t = time.time()
    scene = Scene(children=[from_dict({"type": "departure_board", "badge_color": "#00ff00",
                                       "cancelled_color": "#0000ff", "strike_color": "#ff0000"})])
    ctx = Context(data={"transit._departures": [
        {"line": "X1", "direction": "Pankow", "product": "unknown", "when": t + 300},
        {"line": "U2", "direction": "Pankow", "when": t + 300, "cancelled": True},
    ]})
    scene.tick(0, ctx, (64, 32))
    colors = {c for _, c in scene._layer.convert("RGB").getcolors()}
    assert {(0, 255, 0), (0, 0, 255), (255, 0, 0)} <= colors


def test_near_departures_stay_until_they_have_left(app, monkeypatch):
    now, answer = 0.0, []

    async def fake_get_json(url, headers=None, timeout=10):
        return {"stopTimes": [{"routeShortName": line, "mode": "BUS", "headsign": "Zoo", "place": {
            "name": "Stop", "scheduledDeparture": _iso(when - 60 * delay), "departure": _iso(when)}}
            for line, when, delay in answer]}

    def _iso(ts):
        return dt.datetime.fromtimestamp(ts, dt.UTC).isoformat()

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr("time.time", lambda: now)

    def fetch(svc):
        out = asyncio.run(svc.fetch())
        return [[(r["line"], r["minutes"]) for r in out[k]] for k in ("_departures", "_leaving")]

    now = t0 = 1_700_000_040.0
    svc = SERVICE_TYPES["transit"](id="transit")
    answer = [("4", t0 + 180, 0), ("7", t0 + 1200, 0)]
    assert fetch(svc) == [[("4", 3), ("7", 20)], []]
    now, answer = t0 + 120, [("7", t0 + 1200, 0)]  # the API drops it a minute early
    assert fetch(svc) == [[("4", 1), ("7", 18)], []]
    now = t0 + 185  # it is just leaving: no longer on the board
    assert fetch(svc) == [[("7", 16)], [("4", -1)]]
    now = t0 + 300
    assert fetch(svc) == [[("7", 15)], []]

    now, answer = t0, [("4", t0 + 180, 0)]
    fetch(svc)
    now, answer = t0 + 60, [("4", t0 + 300, 2)]  # late: the same bus, not a second one
    assert fetch(svc) == [[("4", 4)], []]

    walker = SERVICE_TYPES["transit"](id="transit", walk=5)
    now, answer = t0, [("4", t0 + 360, 0)]
    fetch(walker)
    now = t0 + 120  # too late to walk there, but the picture still shows it coming
    assert fetch(walker) == [[], [("4", 4)]]
