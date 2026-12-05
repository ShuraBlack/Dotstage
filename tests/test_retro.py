import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from pyxel.app import App
from pyxel.web.api import create_api


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["retro"].loaded, app.mods.mods["retro"].error
    return app


@pytest.fixture
def client(app):
    c = TestClient(create_api(app))
    assert c.post("/api/setup", json={"password": "secret123"}).status_code == 200
    return c


def test_page_is_served_and_listed(client):
    page = client.get("/ext/retro/")
    assert page.status_code == 200 and "retro.js" in page.text
    for vendor in ("jsnes.min.js", "binjgb.js", "binjgb.wasm", "jsnes-LICENSE.txt", "binjgb-LICENSE.txt"):
        assert client.get(f"/ext/retro/vendor/{vendor}").status_code == 200, vendor
    mods = {m["name"]: m for m in client.get("/api/mods").json()}
    assert mods["retro"]["page"] == "/ext/retro/" and mods["air"]["page"] == ""


def test_stream_needs_login(app):
    with pytest.raises(WebSocketDisconnect) as exc, TestClient(create_api(app)).websocket_connect(
            "/api/ext/retro/stream") as ws:
        ws.receive_json()
    assert exc.value.code == 4401


def test_frames_show_on_the_matrix(app, client):
    import time

    w, h = app.display.width, app.display.height
    red, blue = bytes([255, 0, 0]) * (w * h), bytes([0, 0, 255]) * (w * h)
    with client.websocket_connect("/api/ext/retro/stream") as ws:
        assert ws.receive_json() == {"width": w, "height": h}
        ws.send_bytes(b"\x00" * 10)  # wrong size: ignored, but confirmed so the page keeps sending
        assert ws.receive_text() == "ok"
        ws.send_bytes(red)
        ws.send_bytes(blue)  # the latest frame wins
        assert ws.receive_text() == ws.receive_text() == "ok"  # one answer per frame: no backlog
        now = time.monotonic()
        scene = app.scenes.current(now)
        assert scene.name == "Retro"
        scene.tick(now, app.ctx, (w, h))
        assert scene._layer.convert("RGB").getpixel((w // 2, h // 2)) == (0, 0, 255)
        assert app.scenes.current(now + 2).name == "Retro"  # a short hiccup doesn't flicker

        ws.send_text("stop")  # paused / tab hidden: back to the playlist at once
        ws.send_bytes(b"\x00" * 10)
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name != "Retro"
        ws.send_bytes(blue)  # resumed
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name == "Retro"
    assert app.scenes.current(time.monotonic()).name != "Retro"  # page closed: gone at once


def test_save_games_round_trip_on_the_pi(app, client):
    url = "/api/ext/retro/saves/0123abcd00008000/battery"
    assert client.get(url).status_code == 404  # nothing saved yet
    assert client.put(url, content=b"\x01\x02" * 4096).json()["ok"]
    got = client.get(url)
    assert got.content == b"\x01\x02" * 4096 and got.headers["cache-control"] == "no-store"
    assert (app.data_dir / "mod-data" / "retro" / "saves" / "0123abcd00008000.battery").is_file()

    assert client.put("/api/ext/retro/saves/../../evil/battery", content=b"x").status_code in (404, 405)
    assert not any(app.data_dir.rglob("evil*"))  # never reaches the save route
    assert client.put("/api/ext/retro/saves/NOT-HEX!/battery", content=b"x").status_code == 404
    assert client.put("/api/ext/retro/saves/0123abcd/settings", content=b"x").status_code == 404
    assert client.put("/api/ext/retro/saves/0123abcd/state", content=b"").status_code == 400
    assert client.put("/api/ext/retro/saves/0123abcd/state", content=b"x" * (4 * 1024 * 1024 + 1)).status_code == 413
    assert TestClient(create_api(app)).get(url).status_code == 401  # login required


def test_mod_routes_are_not_shadowed_by_the_mod_api(client):
    assert client.post("/api/mods/retro/stream").status_code == 404  # /api/mods/{name}/{action} is separate
