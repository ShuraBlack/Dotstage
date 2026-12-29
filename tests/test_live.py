import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dotstage.web.api import create_api


def test_pages_are_served_and_listed(client):
    assert "mirror.html" in client.get("/ext/live/").text and "games.html" in client.get("/ext/live/").text
    for page, script in (("mirror", "mirror.js"), ("draw", "draw.js"), ("visualizer", "visualizer.js"),
                         ("games", "games.js")):
        html = client.get(f"/ext/live/{page}.html")
        assert html.status_code == 200 and "live.js" in html.text and script in html.text, page
    games = client.get("/ext/live/games.html").text
    for name in ("snake", "duel", "stack", "dash", "blocks"):  # the picker; games.js has the same GAMES keys
        assert f'data-game="{name}"' in games, name
    for f in ("live.js", "live.css", "mirror.js", "draw.js", "visualizer.js", "games.js"):
        assert client.get(f"/ext/live/{f}").status_code == 200, f
    mods = {m["name"]: m for m in client.get("/api/mods").json()}
    assert mods["live"]["page"] == "/ext/live/"


def test_shared_page_script(client):
    r = client.get("/ext/page.js")  # shared by the pages of live, retro and doom, checked after an update
    assert "window.Page" in r.text and r.headers["cache-control"] == "no-cache"
    for page in ("live/draw.html", "live/games.html", "live/mirror.html", "live/visualizer.html", "live/", "retro/", "doom/"):
        assert 'src="/ext/page.js"' in client.get(f"/ext/{page}").text, page


def test_stream_needs_login(app):
    with pytest.raises(WebSocketDisconnect) as exc, TestClient(create_api(app)).websocket_connect(
            "/api/ext/live/stream") as ws:
        ws.receive_json()
    assert exc.value.code == 4401


def test_frames_show_on_the_matrix(app, client):
    w, h = app.display.width, app.display.height
    red, blue = bytes([255, 0, 0]) * (w * h), bytes([0, 0, 255]) * (w * h)
    with client.websocket_connect("/api/ext/live/stream") as ws:
        assert ws.receive_json() == {"width": w, "height": h}
        ws.send_bytes(b"\x00" * 10)  # wrong size: ignored, but confirmed so the page keeps sending
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name != "Live"
        ws.send_bytes(red)
        ws.send_bytes(blue)  # the latest frame wins
        assert ws.receive_text() == ws.receive_text() == "ok"  # one answer per frame: no backlog
        now = time.monotonic()
        scene = app.scenes.current(now)
        assert scene.name == "Live"
        scene.tick(now, app.ctx, (w, h))
        assert scene._layer.convert("RGB").getpixel((w // 2, h // 2)) == (0, 0, 255)
        assert app.scenes.current(now + 2).name == "Live"  # a short hiccup doesn't flicker

        ws.send_text("stop")  # e.g. the camera stopped: back to the playlist at once
        ws.send_bytes(b"\x00" * 10)
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name != "Live"
        ws.send_bytes(red)  # streaming again
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name == "Live"
    assert app.scenes.current(time.monotonic()).name != "Live"  # page closed: gone at once


def test_mod_routes_are_not_shadowed_by_the_mod_api(client):
    assert client.post("/api/mods/live/stream").status_code == 404  # /api/mods/{name}/{action} is separate
