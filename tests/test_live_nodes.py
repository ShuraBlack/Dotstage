"""The animated pictures of live data: they move, and they cope with missing data and odd sizes."""

import json
from pathlib import Path

import pytest

import dotstage
from dotstage.nodes import Context, from_dict

MODS = Path(dotstage.__file__).parent / "mods_builtin"
NODES = {"iss_map": "iss", "iss_globe": "iss", "launch_pad": "launches", "stop_view": "transit",
         "road_view": "autobahn", "power_landscape": "gridmix", "delivery_view": "parcels", "data_flow": "fritzbox",
         "flight_sky": "flights", "quake_map": "quakes", "solar_flow": "solar",
         "water_level": "pegel", "print_view": "printer3d"}


def frames(kind, data, size=(64, 32), **fields):
    scene = from_dict({"type": "scene", "children": [{"type": kind, **fields}]})
    out = []
    for i in range(4):
        scene.tick(100 + i * 0.4, Context(data=data), size)
        out.append(scene._layer.tobytes())
    assert not scene.children[0]._broken  # errors are only logged
    return out


@pytest.mark.parametrize("kind", NODES)
def test_moves_and_survives(app, kind):
    data = json.loads((MODS / NODES[kind] / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64), (128, 64)):
        assert len(set(frames(kind, data, size))) > 1
    frames(kind, {})  # service without data yet
    frames(kind, dict.fromkeys(data))  # every value None
    for w, h in ((8, 8), (9, 40), (60, 9), (3, 3)):
        frames(kind, data, w=w, h=h)
    frames(kind, data, x=-10, y=-5, w=64, h=32)


def test_solar_flow_direction(app):
    def lit(grid, load):
        node = from_dict({"type": "solar_flow", "sun_color": "#0000ff", "grid_color": "#ff0000"})
        img = node.render((64, 32), 0, {"power": 500, "grid": grid, "load": load})
        return img.getpixel((45, 26))[:3]

    assert lit(-200, 300) == (0, 0, 255)  # surplus: solar power to the grid
    assert lit(200, 700) == (255, 0, 0)  # grid power to the house


def draw(kind, now, data, **fields):
    return from_dict({"type": kind, **fields}).render((64, 44), now, data)


def pixels(img, color):
    return [(x, y) for x in range(img.width) for y in range(img.height) if img.getpixel((x, y))[:3] == color]


def test_rocket_lifts_off_only_when_confirmed(app, monkeypatch):
    monkeypatch.setattr("time.time", lambda: 1000.0)

    def top(net_ts, status="Go"):
        found = pixels(draw("launch_pad", 0, {"net_ts": net_ts, "status": status}, stripe_color="#ff00ff"), (255, 0, 255))
        return min((y for _, y in found), default=None)

    waiting = top(1060)
    assert top(993) < waiting - 5  # 7 seconds in the air
    assert top(900) is None  # gone
    assert top(900, "Hold") == waiting


def test_vehicles_come_closer_and_leave(app, monkeypatch):
    now = 1000.0
    monkeypatch.setattr("time.time", lambda: now)
    rows = [{"when": 1300.0, "product": "bus", "color": "#ff00ff"}]

    def front():
        return max((x for x, _ in pixels(draw("stop_view", 0, {"_departures": rows}), (255, 0, 255))), default=None)

    seen = []
    for now in (1000.0, 1200.0, 1230.0, 1241.0, 1299.0, 1303.0):  # noqa: B007 - time.time reads it
        seen.append(front())
    # far, close, driving in, stands from a minute before until it leaves
    assert seen[0] < seen[1] < seen[2] < seen[3] == seen[4] < seen[5]
    now = 1330.0
    assert front() is None
    now, rows[0]["when"] = 1290.0, 1300.0
    rows.append({"when": 1310.0, "product": "bus", "color": "#00ff00"})
    second = pixels(draw("stop_view", 0, {"_departures": rows}), (0, 255, 0))
    assert second and max(x for x, _ in second) < front() - 12  # queues behind the first
    del rows[1]
    rows[0]["cancelled"], now = True, 1290.0
    assert front() is None


def test_globe_shows_the_iss_unless_it_is_behind(app):
    def seen(lon):
        # at 0 s the longitude 0 is in the middle
        img = draw("iss_globe", 0, {"latitude": 0.0, "longitude": lon}, iss_color="#ff00ff", track_color="#ff00ff")
        return len(pixels(img, (255, 0, 255)))

    assert seen(0.0) >= 9 and seen(180.0) == 0


def test_globe_places_match_the_map(app):
    size = (128, 128)
    for lat, lon, land in ((52, 20, True), (-25, 134, True), (40, -100, True), (-10, -55, True), (62, 100, True),
                           (0, -140, False), (35, -45, False), (-20, 80, False), (30, 170, False)):
        now = (-lon % 360) / 12 + 0.01  # turned until the place is in the middle
        node = from_dict({"type": "iss_globe", "home_color": "#ff00ff"})
        x, y = pixels(node.render(size, now, {"_home": [lat, lon]}), (255, 0, 255))[0]
        _, g, b, _ = node.render(size, now, {}).getpixel((x, y))
        assert abs(x - 64) <= 2 and (g > b) == land, (lat, lon)
