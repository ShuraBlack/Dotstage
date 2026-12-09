import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from dotstage.app import App
from dotstage.web.api import create_api

SCENE = {"type": "scene", "name": "Mine", "children": [
    {"type": "image", "asset": "photo"}, {"type": "text", "text": "hi", "font": "5x7"}]}


def client_for(path):
    app = App(path, backend="preview")
    c = TestClient(create_api(app))
    assert c.post("/api/setup", json={"password": "secret123"}).status_code == 200
    return app, c


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def sender(tmp_path):
    app, c = client_for(tmp_path / "a")
    c.post("/api/assets/images", files={"file": ("photo.png", png(), "image/png")})
    c.put("/api/scenes/mine", json=SCENE)
    c.put("/api/playlists/evening", json={"name": "Evening", "items": [{"scene": "mine", "duration": 7}]})
    c.post("/api/playlists/evening/activate")
    c.put("/api/services/jelly", json={"type": "jellyfin", "server_url": "http://j.local", "jellyfin_key": "s3cret"})
    c.put("/api/services/home", json={"type": "weather", "latitude": 48.1, "longitude": 11.6})
    c.put("/api/globals", json={"accent": "#ff0000"})
    c.put("/api/settings", json={**c.get("/api/settings").json()["settings"], "transition_time": 1.5,
                                 "latitude": 1.0, "web_port": 8080})
    return app, c


def zip_of(files: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def do_import(c, data: bytes):
    return c.post("/api/import", files={"file": ("dotstage.zip", data, "application/zip")})


def test_round_trip_without_keys(sender, tmp_path):
    _, a = sender
    export = a.get("/api/export")
    assert export.status_code == 200 and export.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(export.content)) as zf:
        services = {s["id"]: s for s in json.loads(zf.read("services.json"))}
        assert services["jelly"]["jellyfin_key"] == ""  # no keys unless asked
        assert services["home"]["latitude"] is None  # no location: the receiver's own place
        settings = json.loads(zf.read("settings.json"))
        assert settings["transition_time"] == 1.5 and "latitude" not in settings and "web_port" not in settings
        assert "password_hash" not in zf.read("settings.json").decode() and "secrets.json" not in zf.namelist()

    app, b = client_for(tmp_path / "b")
    report = do_import(b, export.content).json()
    assert "mine" in report["scenes"] and report["playlists"] == ["default", "evening"] and "jelly" in report["services"]
    assert report["assets"] == ["images/photo.png"] and report["missing_assets"] == [] and report["skipped"] == {}
    assert app.scenes.scenes["mine"].name == "Mine" and app.scenes.active == "evening"
    assert app.assets.image("photo") is not None and app.globals == {"accent": "#ff0000"}
    assert app.settings.transition_time == 1.5 and app.settings.latitude != 1.0 and app.settings.web_port != 8080
    assert app.services.services["jelly"].jellyfin_key.get_secret_value() == ""
    assert not list((tmp_path / "a").glob("*.zip")) and not list((tmp_path / "b").glob("*.zip"))  # temp files gone


def test_keys_only_on_request_and_never_wipe_the_receivers(sender, tmp_path):
    _, a = sender
    with zipfile.ZipFile(io.BytesIO(a.get("/api/export?keys=true").content)) as zf:
        assert {s["id"]: s for s in json.loads(zf.read("services.json"))}["jelly"]["jellyfin_key"] == "s3cret"

    app, b = client_for(tmp_path / "b")
    b.put("/api/services/jelly", json={"type": "jellyfin", "jellyfin_key": "mine"})
    do_import(b, a.get("/api/export").content)  # without keys: the receiver's key stays
    assert app.services.services["jelly"].jellyfin_key.get_secret_value() == "mine"
    assert app.services.services["jelly"].server_url == "http://j.local"  # the rest is overwritten


def test_missing_mods_and_assets_are_skipped_and_reported(tmp_path):
    app, c = client_for(tmp_path)
    c.put("/api/scenes/mine", json={"type": "scene", "name": "Old", "children": []})
    manifest = {"dotstage_export": 1, "node_mods": {"zz_bouncing_text": "hello"}, "service_mods": {"zz_dice": "hello"}}
    report = do_import(c, zip_of({
        "manifest.json": json.dumps(manifest),
        "scenes/mine.json": json.dumps(SCENE),  # same id: overwritten
        "scenes/bounce.json": json.dumps({"type": "scene", "children": [
            {"type": "group", "children": [{"type": "zz_bouncing_text", "text": "x"}]}]}),
        "services.json": json.dumps([{"type": "zz_dice", "id": "dice"}]),
        "playlists/p.json": json.dumps({"items": [{"scene": "bounce"}, {"scene": "mine"}]}),
    })).json()
    assert report["skipped"] == {"scene bounce": "needs the mod 'hello'", "service dice": "needs the mod 'hello'"}
    assert report["needed_mods"] == ["hello"] and report["missing_assets"] == ["photo"]
    assert app.scenes.scenes["mine"].name == "Mine" and "bounce" not in app.scenes.scenes
    assert report["playlists"] == ["p"]  # it keeps the item; the rotation skips scenes that don't exist


def test_bad_files_are_refused(tmp_path):
    _, c = client_for(tmp_path / "data")
    assert do_import(c, b"no zip").status_code == 400
    assert do_import(c, zip_of({"scenes/x.json": "{}"})).status_code == 400  # no manifest: not an export
    report = do_import(c, zip_of({
        "manifest.json": json.dumps({"dotstage_export": 1}),
        "../evil.json": "{}", "scenes/../../evil.json": "{}", "assets/images/../../evil.png": png(),
        "assets/images/fake.png": b"not an image", "assets/scripts/x.sh": b"rm -rf /",
        "scenes/broken.json": "{not json",
    }))
    assert report.status_code == 200
    out = report.json()
    assert set(out["skipped"]) == {"assets/images/fake.png", "scene broken"} and out["assets"] == []
    assert not list(tmp_path.rglob("evil*")) and not list(tmp_path.rglob("x.sh"))


def test_filters_and_motion_are_not_mistaken_for_missing_elements(tmp_path):
    _, c = client_for(tmp_path)
    scene = {"type": "scene", "filters": [{"type": "glow"}], "children": [
        {"type": "text", "text": "x", "motion": [{"type": "ring"}], "filters": [{"type": "blur"}]}]}
    report = do_import(c, zip_of({"manifest.json": json.dumps({"dotstage_export": 1}),
                                  "scenes/boot.json": json.dumps(scene)})).json()
    assert report["scenes"] == ["boot"] and report["skipped"] == {}


def test_an_unexpected_error_skips_only_that_part(tmp_path, monkeypatch):
    app, c = client_for(tmp_path)
    real_save = app.scenes.save

    def save(sid, scene):
        if sid == "bad":
            raise PermissionError("read-only")
        real_save(sid, scene)

    monkeypatch.setattr(app.scenes, "save", save)
    empty = json.dumps({"type": "scene", "children": []})
    report = do_import(c, zip_of({"manifest.json": json.dumps({"dotstage_export": 1}),
                                  "scenes/bad.json": empty, "scenes/good.json": empty,
                                  "services.json": json.dumps([{"type": "system", "id": "sys"}])}))
    assert report.status_code == 200
    out = report.json()
    assert out["skipped"] == {"scene bad": "read-only"} and out["scenes"] == ["good"] and out["services"] == ["sys"]
    assert "sys" in app.services.services
