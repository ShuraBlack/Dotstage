import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dotstage.app import App
from dotstage.web.api import create_api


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
    for vendor in ("jsnes.min.js", "binjgb.js", "binjgb.wasm", "jsnes-LICENSE.txt", "binjgb-LICENSE.txt",
                   "mgba.js", "mgba.wasm", "mgba-LICENSE.txt", "mgba-SOURCE.txt"):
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


def test_rom_library(client):
    from dotstage.mods_builtin.retro import system_of

    gb = bytearray(0x150)
    gb[0x104:0x106] = b"\xce\xed"
    gbc = bytearray(gb)
    gbc[0x143] = 0x80
    nes = b"NES\x1a" + bytes(32)
    gba = bytearray(0xC0)
    gba[4:6], gba[0xB2] = b"\x24\xff", 0x96
    roms = (bytes(gb), bytes(gbc), nes, bytes(gba), b"nope")
    assert [system_of(r) for r in roms] == ["gb", "gbc", "nes", "gba", None]
    assert client.put("/api/ext/retro/library/0123abcd000000c0", content=bytes(gba)).json()["system"] == "gba"
    assert client.delete("/api/ext/retro/library/0123abcd000000c0").json()["ok"]

    rom = "0123abcd00000150"
    lib = "/api/ext/retro/library"
    assert client.put(f"{lib}/{rom}", content=b"not a rom").status_code == 400
    assert client.put(f"{lib}/../x", content=bytes(gb)).status_code in (404, 405)
    r = client.put(f"{lib}/{rom}", params={"name": "  My   Game "}, content=bytes(gbc)).json()
    assert r["name"] == "My Game" and r["system"] == "gbc" and r["size"] == 0x150
    client.put(f"/api/ext/retro/saves/{rom}/battery", content=b"\x01\x02")
    [item] = client.get(lib).json()
    assert item["id"] == rom and item["saves"] == ["battery"] and not item["cover"] and item["played"] == 0

    assert client.get(f"{lib}/{rom}/rom").content == bytes(gbc)
    assert client.get(lib).json()[0]["played"] > 0  # opened counts as played
    assert client.patch(f"{lib}/{rom}", json={"name": "Renamed"}).json()["name"] == "Renamed"
    assert client.put(f"{lib}/{rom}/cover", content=b"jpeg").status_code == 400
    assert client.put(f"{lib}/{rom}/cover", content=b"\x89PNG....").json()["ok"]
    assert client.get(f"{lib}/{rom}/cover").content == b"\x89PNG...."

    assert client.delete(f"{lib}/{rom}").json()["ok"]  # the save game stays by default
    assert client.get(lib).json() == [] and client.get(f"/api/ext/retro/saves/{rom}/battery").status_code == 200
    assert client.get(f"{lib}/{rom}/rom").status_code == 404
