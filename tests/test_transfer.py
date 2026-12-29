import asyncio
import io
import json
import shutil
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from dotstage import transfer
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


def test_backups_rotate_upload_and_hide_the_password(sender, monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from dotstage import backup

    got: list[tuple[str, str, str, int]] = []

    class Dav(BaseHTTPRequestHandler):
        def do_PUT(self):
            n = int(self.headers["Content-Length"])
            got.append(("PUT", self.path, self.headers.get("Authorization", ""), len(self.rfile.read(n))))
            self.send_response(201)
            self.end_headers()

        def do_DELETE(self):
            got.append(("DELETE", self.path, "", 0))
            self.send_response(404)  # already gone there: not an error
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Dav)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    app, c = sender
    s = c.get("/api/settings").json()["settings"]
    url = f"http://127.0.0.1:{server.server_port}/dav/"
    c.put("/api/settings", json={**s, "backup": "daily", "backup_keep": 2, "backup_keys": True,
                                 "backup_url": url, "backup_user": "me", "backup_password": "pw"})
    s = c.get("/api/settings").json()["settings"]
    assert "backup_password" not in s and app.settings.backup_password == "pw"
    c.put("/api/settings", json=s)  # saving without the password keeps it
    assert app.settings.backup_password == "pw"

    stamps = iter(["2026-01-01-000001", "2026-01-01-000002", "2026-01-01-000003", "2026-01-01-000004"])
    monkeypatch.setattr(backup.time, "strftime", lambda fmt: next(stamps))
    for _ in range(3):
        assert c.post("/api/backups").json() == {"error": ""}
    names = [f["name"] for f in c.get("/api/backups").json()["files"]]
    assert names == ["dotstage-2026-01-01-000003.zip", "dotstage-2026-01-01-000002.zip"]
    assert ("DELETE", "/dav/dotstage-2026-01-01-000001.zip", "", 0) in got
    puts = [g for g in got if g[0] == "PUT"]
    assert len(puts) == 3 and puts[0][2] == "Basic bWU6cHc=" and puts[0][3] > 0
    with zipfile.ZipFile(io.BytesIO(c.get(f"/api/backups/{names[0]}").content)) as zf:
        assert "s3cret" in zf.read("services.json").decode()  # backup_keys
    assert c.get("/api/backups/settings.json").status_code == 404
    assert not backup.due(app.settings, app.data_dir, time.time())
    assert backup.due(app.settings, app.data_dir, time.time() + 86400)

    server.shutdown()
    server.server_close()
    assert c.post("/api/backups").json()["error"].startswith("Upload failed")
    assert len(c.get("/api/backups").json()["files"]) == 2  # the local one is still written


def test_extras_only_when_exported_and_chosen(tmp_path):
    mod = tmp_path / "a" / "mods" / "hello"
    mod.mkdir(parents=True)
    (mod / "mod.json").write_text(json.dumps({"name": "hello", "version": "1.0.0"}))
    (mod / "__init__.py").write_text("def setup(api):\n    pass\n")
    (mod / "__pycache__").mkdir()
    (mod / "__pycache__" / "x.pyc").write_bytes(b"x")
    (tmp_path / "a" / "mod-data" / "doom").mkdir(parents=True)
    (tmp_path / "a" / "mod-data" / "doom" / "save.bin").write_bytes(b"\x01\x02")
    app_a, a = client_for(tmp_path / "a")
    app_a.secrets.set("oauth:spot", {"refresh_token": "r"})
    a.put("/api/services/home", json={"type": "weather", "latitude": 48.1, "longitude": 11.6})
    a.put("/api/settings", json={**a.get("/api/settings").json()["settings"], "latitude": 1.0, "web_port": 8080,
                                 "matrix": {**app_a.settings.matrix.model_dump(), "rows": 64, "brightness": 30}})

    plain = a.get("/api/export").content
    with zipfile.ZipFile(io.BytesIO(plain)) as zf:
        assert not [n for n in zf.namelist() if n.startswith("extra/")]
    full = a.get("/api/export?extras=true").content
    with zipfile.ZipFile(io.BytesIO(full)) as zf:
        names = zf.namelist()
        assert "extra/mods/hello.zip" in names and "extra/mod-data/doom/save.bin" in names
        assert "__pycache__" not in str(zipfile.ZipFile(io.BytesIO(zf.read("extra/mods/hello.zip"))).namelist())

    app_b, b = client_for(tmp_path / "b")
    r = do_import(b, full).json()  # nothing chosen: only reported
    assert r["extras"] == [] and r["extras_not_chosen"] == ["location", "logins", "hardware", "mods"]
    assert not r["restart_required"]  # brightness alone needs none
    assert app_b.settings.web_port != 8080 and app_b.settings.latitude != 1.0
    assert app_b.secrets.get("oauth:spot") is None and not (tmp_path / "b" / "mods" / "hello").exists()
    assert app_b.services.services["home"].latitude is None

    r = b.post("/api/import?extras=location,logins,hardware,mods,bogus",
               files={"file": ("d.zip", full, "application/zip")}).json()
    assert r["extras"] == ["hardware", "location", "logins", "mods"] and r["restart_required"]
    assert app_b.settings.web_port == 8080 and app_b.settings.matrix.rows == 64 and app_b.settings.latitude == 1.0
    assert app_b.settings.password_hash == json.loads((tmp_path / "b" / "settings.json").read_text())["password_hash"]
    assert app_b.secrets.get("oauth:spot") == {"refresh_token": "r"}
    assert app_b.services.services["home"].latitude == 48.1
    assert (tmp_path / "b" / "mods" / "hello" / "__init__.py").is_file()
    assert (tmp_path / "b" / "mod-data" / "doom" / "save.bin").read_bytes() == b"\x01\x02"


def test_extra_mod_data_cannot_leave_its_folder(tmp_path):
    _, c = client_for(tmp_path / "b")
    data = zip_of({"manifest.json": json.dumps({"dotstage_export": 1, "extras": ["mods"]}),
                   "extra/mod-data/x/../../evil.txt": "x"})
    r = c.post("/api/import?extras=mods", files={"file": ("d.zip", data, "application/zip")}).json()
    assert not (tmp_path / "b" / "evil.txt").exists() and "unsafe path" in str(r["skipped"])


def test_import_stops_before_the_sd_card_is_full(tmp_path, monkeypatch):
    from collections import namedtuple

    from dotstage import transfer

    _, c = client_for(tmp_path)
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(transfer.shutil, "disk_usage", lambda p: usage(0, 0, transfer.MIN_FREE + 1000))
    report = do_import(c, zip_of({"manifest.json": json.dumps({"dotstage_export": 1}),
                                  "assets/videos/a.mp4": b"\0" * 2000,  # zeros pack to almost nothing
                                  "assets/images/small.png": png()})).json()
    assert report["skipped"] == {"assets/videos/a.mp4": "not enough free space"}
    assert report["assets"] == ["images/small.png"]


def test_huge_zip_directories_are_refused_before_reading_them(tmp_path, monkeypatch):
    from dotstage import mods, transfer

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in range(30):
            zf.writestr(f"f{i}", "")
    (tmp_path / "x.zip").write_bytes(buf.getvalue())
    monkeypatch.setattr(transfer, "MAX_FILES", 10)
    monkeypatch.setattr(mods, "MAX_ZIP_FILES", 10)

    def read_all(self):
        raise AssertionError("read the whole directory into RAM first")

    monkeypatch.setattr(zipfile.ZipFile, "_RealGetContents", read_all)
    app = App(tmp_path / "data", backend="preview")
    with pytest.raises(ValueError, match="too many files"), (tmp_path / "x.zip").open("rb") as fh:
        transfer.import_zip(app, fh)
    with pytest.raises(ValueError, match="too many files"):
        app.mods.install_zip(buf.getvalue())


def test_headers_with_keys_stay_home(sender, tmp_path):
    _, a = sender
    a.put("/api/services/api", json={"type": "http_json", "headers": {"Authorization": "Bearer s3cret"}})
    export = a.get("/api/export").content
    with zipfile.ZipFile(io.BytesIO(export)) as zf:
        assert "Bearer" not in zf.read("services.json").decode()
    with zipfile.ZipFile(io.BytesIO(a.get("/api/export?keys=true").content)) as zf:
        assert "Bearer s3cret" in zf.read("services.json").decode()

    app, b = client_for(tmp_path / "b")
    do_import(b, export)
    assert app.services.services["api"].headers == {"Authorization": ""}  # the name shows what to fill in
    b.put("/api/services/api", json={"type": "http_json", "headers": {"Authorization": "mine"}})
    do_import(b, export)
    assert app.services.services["api"].headers == {"Authorization": "mine"}


def test_import_keeps_places_and_global_names(sender, tmp_path):
    _, a = sender
    a.put("/api/globals", json={"my-color": "#00ff00"})
    app, b = client_for(tmp_path / "b")
    b.put("/api/services/home", json={"type": "weather", "latitude": 1.5, "longitude": 2.5})
    do_import(b, a.get("/api/export").content)
    home = app.services.services["home"]
    assert (home.latitude, home.longitude) == (1.5, 2.5)
    assert app.globals == {"my-color": "#00ff00"}


def test_a_failed_backup_waits_and_leaves_room(tmp_path, monkeypatch):
    from dotstage import app as app_module
    from dotstage import backup

    app = App(tmp_path, backend="preview")
    app.settings.backup = "daily"
    free = shutil.disk_usage(tmp_path)._replace(free=transfer.MIN_FREE - 1)
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda p: free)
    with pytest.raises(OSError, match="free space"):
        backup.make(app)
    assert not backup.folder(tmp_path).exists()

    tries, sleeps = [], []
    make = backup.make

    async def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) > 40:
            raise asyncio.CancelledError

    monkeypatch.setattr(app_module.backup, "make", lambda a: (tries.append(len(sleeps)), make(a)))
    monkeypatch.setattr(app_module.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(app._backups())
    assert tries == [1, 37]  # 10 min after the start, then 6 hours later
    assert "free space" in app.backup_error
