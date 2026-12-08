import hashlib
import sys
import time

import pytest
from fastapi.testclient import TestClient

from dotstage import mods
from dotstage.app import App
from dotstage.web.api import create_api


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["doom"].loaded, app.mods.mods["doom"].error
    return app


@pytest.fixture
def client(app):
    c = TestClient(create_api(app))
    assert c.post("/api/setup", json={"password": "secret123"}).status_code == 200
    return c


def test_page_is_served_and_listed(client):
    page = client.get("/ext/doom/")
    assert page.status_code == 200 and "doom.js" in page.text
    assert client.get("/ext/doom/doom.css").status_code == 200
    assert {m["name"]: m for m in client.get("/api/mods").json()}["doom"]["page"] == "/ext/doom/"


def test_engine_is_downloaded_once_and_checked(app, client, monkeypatch):
    doom = sys.modules["dotstage_mods.doom"]  # the copy the mod loader runs
    calls = []

    async def fake(url, *args, **kwargs):
        calls.append(url)
        return body

    monkeypatch.setattr(mods.ModAPI, "get_bytes", staticmethod(fake))
    body = b"tampered"
    assert client.get("/api/ext/doom/engine").status_code == 502  # wrong checksum: never stored
    assert not (app.data_dir / "mod-data" / "doom" / "doom.wasm").exists()

    body = b"\x00asm fake engine"
    monkeypatch.setattr(doom, "ENGINE_SHA256", hashlib.sha256(body).hexdigest())
    for _ in range(2):
        r = client.get("/api/ext/doom/engine")
        assert r.content == body and r.headers["content-type"] == "application/wasm"
    assert calls == [doom.ENGINE_URL] * 2  # the failed try, then one download; the second start reads the file


def test_save_slots_round_trip(app, client):
    assert client.get("/api/ext/doom/saves").json() == []
    assert client.get("/api/ext/doom/saves/2").status_code == 404
    assert client.put("/api/ext/doom/saves/2", content=b"\x07" * 5000).json()["ok"]
    assert client.get("/api/ext/doom/saves").json() == [2]
    assert client.get("/api/ext/doom/saves/2").content == b"\x07" * 5000
    assert (app.data_dir / "mod-data" / "doom" / "saves" / "2.dsg").is_file()
    assert client.put("/api/ext/doom/saves/6", content=b"x").status_code == 404
    assert client.put("/api/ext/doom/saves/-1", content=b"x").status_code == 404
    assert client.put("/api/ext/doom/saves/0", content=b"").status_code == 400


def test_frames_show_on_the_matrix(app, client):
    w, h = app.display.width, app.display.height
    with client.websocket_connect("/api/ext/doom/stream") as ws:
        assert ws.receive_json() == {"width": w, "height": h}
        ws.send_bytes(bytes([255, 0, 0]) * (w * h))
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name == "Doom"
        ws.send_text("stop")
        ws.send_bytes(b"\x00")
        assert ws.receive_text() == "ok"
        assert app.scenes.current(time.monotonic()).name != "Doom"
