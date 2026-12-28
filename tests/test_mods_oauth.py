import asyncio
import io
import time
import zipfile
from pathlib import Path
from typing import ClassVar
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr, ValidationError

from dotstage import auth_oauth
from dotstage.app import App
from dotstage.auth_oauth import OAuth2PKCE
from dotstage.nodes import Context, Scene, from_dict
from dotstage.secrets_store import SecretStore
from dotstage.services import SERVICE_TYPES, Service, register_service, service_from_dict
from dotstage.web.api import create_api

EXAMPLES = Path(__file__).parent.parent / "examples" / "mods"

if "oauth_test" not in SERVICE_TYPES:

    @register_service("oauth_test")
    class OAuthTest(Service):
        oauth: ClassVar = OAuth2PKCE(auth_url="https://auth.example/authorize",
                                     token_url="https://auth.example/token", scopes=("a", "b"))
        client_id: str = "cid"
        api_key: SecretStr = SecretStr("")


def make_zip(files: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


MOD_INIT = "def setup(api):\n    api.add_template('hi', {'type': 'scene'})\n"


def test_spotify_example_loads_and_renders(tmp_path):
    app = App(tmp_path, backend="preview")  # spotify ships as a built-in mod
    mod = app.mods.mods["spotify"]
    assert mod.loaded, mod.error
    assert "spotify/now-playing" in app.templates
    app.assets.put_memory("spotify_cover", Image.new("RGB", (64, 64), (255, 0, 0)))
    ctx = Context(data={"spotify.title": "Song", "spotify.artist": "Band", "spotify.track_id": "1",
                        "spotify.progress_ms": 500, "spotify.duration_ms": 1000}, assets=app.assets)
    scene = Scene(children=[from_dict({"type": "now_playing"})])
    for t in (0, 0.5, 1):
        scene.tick(t, ctx, (64, 32))
    img = scene._layer.convert("RGB")
    assert img.getpixel((5, 5)) == (255, 0, 0)  # cover
    assert img.getpixel((35 + 5, 30)) == (0x1E, 0xD7, 0x60)  # progress bar half filled
    assert img.getpixel((35 + 20, 30)) != (0x1E, 0xD7, 0x60)
    assert img.getpixel((40, 10))[0] > 0  # background tinted by the red cover
    assert img.getpixel((63, 31)) == (0, 0, 0)

    # "accent from cover": the bar takes a bright color of the cover instead of Spotify green
    cover = Image.new("RGB", (64, 64), (20, 20, 20))
    cover.paste((40, 60, 200), (0, 0, 40, 64))  # mostly blue
    app.assets.put_memory("spotify_cover", cover)
    ctx.data["spotify.track_id"] = "2"
    scene = Scene(children=[from_dict({"type": "now_playing", "cover_accent": True})])
    for t in (0, 0.5, 1):
        scene.tick(t, ctx, (64, 32))
    r, g, b = scene._layer.convert("RGB").getpixel((35 + 5, 30))
    assert b > 200 and b > r and b > g  # blue, brightened for the LEDs
    scene.reset()  # the scene comes on again with the same song: the cover's color stays
    for t in (3, 3.5):
        scene.tick(t, ctx, (64, 32))
    assert scene._layer.convert("RGB").getpixel((35 + 5, 30)) == (r, g, b)
    app.assets.put_memory("spotify_cover", Image.new("RGB", (64, 64), (128, 128, 128)))
    ctx.data["spotify.track_id"] = "3"
    for t in (4, 4.5):
        scene.tick(t, ctx, (64, 32))
    assert scene._layer.convert("RGB").getpixel((35 + 5, 30)) == (0x1E, 0xD7, 0x60)  # grey cover: own color


def test_zip_install_enable_remove(tmp_path):
    app = App(tmp_path, backend="preview")
    name = app.mods.install_zip(make_zip({
        "hello/mod.json": '{"name": "hello", "version": "1.0"}', "hello/__init__.py": MOD_INIT}))
    assert name == "hello" and (tmp_path / "mods" / "hello" / "__init__.py").exists()
    app.mods.set_enabled("hello", False)
    app2 = App(tmp_path, backend="preview")
    assert not app2.mods.mods["hello"].loaded
    app2.mods.set_enabled("hello", True)
    app3 = App(tmp_path, backend="preview")
    assert app3.mods.mods["hello"].loaded and "hello/hi" in app3.templates
    app3.mods.remove("hello")
    assert not (tmp_path / "mods" / "hello").exists()


@pytest.mark.parametrize("files", [
    {"mod.json": '{"name": "x"}', "../evil.py": "x"},
    {"a/mod.json": '{"name": "x"}', "b/mod.json": '{"name": "y"}'},
    {"mod.json": '{"name": "../x"}'},
    {"readme.txt": "no manifest"},
])
def test_bad_zips_rejected(tmp_path, files):
    app = App(tmp_path, backend="preview")
    with pytest.raises(ValueError):
        app.mods.install_zip(make_zip(files))
    assert not (tmp_path / "evil.py").exists()


def test_broken_mod_is_reported_not_fatal(tmp_path):
    mod = tmp_path / "mods" / "broken"
    mod.mkdir(parents=True)
    (mod / "mod.json").write_text('{"name": "broken"}')
    (mod / "__init__.py").write_text("def setup(api):\n    raise RuntimeError('nope')\n")
    app = App(tmp_path, backend="preview")
    assert "nope" in app.mods.mods["broken"].error


def test_overlay_via_mod_api(tmp_path):
    from dotstage.mods import Mod, ModAPI, ModInfo

    app = App(tmp_path, backend="preview")
    api = ModAPI(app, Mod(ModInfo(name="t"), tmp_path))
    api.show_overlay({"type": "scene", "name": "ring"}, 5)
    assert app.scenes.current(time.monotonic()).name == "ring"


def test_oauth_flow(tmp_path, monkeypatch):
    store = SecretStore(tmp_path / "secrets.json")
    svc = service_from_dict({"type": "oauth_test", "id": "o"})
    svc._secrets = store
    calls = []

    async def fake_post(url, data, headers=None, timeout=10):
        calls.append(data)
        return {"access_token": f"tok{len(calls)}", "refresh_token": "ref", "expires_in": 3600}

    monkeypatch.setattr(auth_oauth, "post_form", fake_post)
    url = auth_oauth.start(svc)
    q = parse_qs(urlparse(url).query)
    assert q["code_challenge_method"] == ["S256"] and q["scope"] == ["a b"]
    with pytest.raises(ValueError):
        asyncio.run(auth_oauth.finish(svc, store, "http://127.0.0.1:8888/callback?code=x&state=wrong"))
    redirect = f"http://127.0.0.1:8888/callback?code=abc&state={q['state'][0]}"
    asyncio.run(auth_oauth.finish(svc, store, redirect))
    assert calls[0]["code_verifier"] and calls[0]["code"] == "abc"
    assert asyncio.run(auth_oauth.access_token(svc)) == "tok1"
    tokens = store.get("oauth:o")
    store.set("oauth:o", {**tokens, "expires_at": 0})  # expired -> refresh
    assert asyncio.run(auth_oauth.access_token(svc)) == "tok2"
    assert calls[1]["grant_type"] == "refresh_token"
    assert (tmp_path / "secrets.json").exists()


def test_api_masks_and_keeps_secrets(tmp_path):
    app = App(tmp_path, backend="preview")
    c = TestClient(create_api(app))
    c.post("/api/setup", json={"password": "secret123"})
    assert c.put("/api/services/o", json={"type": "oauth_test", "api_key": "s3cr3t"}).status_code == 200
    listed = c.get("/api/services").json()[0]
    assert listed["api_key"] == "**********" and listed["_oauth"]["connected"] is False
    assert c.put("/api/services/o", json=listed).status_code == 200  # masked value sent back
    assert app.services.services["o"].api_key.get_secret_value() == "s3cr3t"
    assert "s3cr3t" in (tmp_path / "services.json").read_text()
    r = c.post("/api/services/o/oauth/start")
    assert r.json()["url"].startswith("https://auth.example/authorize?")
    assert c.post("/api/mods", files={"file": ("m.zip", make_zip({"mod.json": '{"name": "m"}',
                                                                  "__init__.py": MOD_INIT}))}).status_code == 200
    mods = {m["name"]: m for m in c.get("/api/mods").json()}
    assert "m" in mods and mods["spotify"]["removable"] is False
    assert mods["spotify"]["license"] == "MIT" and "music" in mods["spotify"]["tags"]
    shot = io.BytesIO()
    Image.new("RGB", (8, 4), (255, 0, 0)).save(shot, "PNG")
    c.post("/api/mods", files={"file": ("p.zip", make_zip({"mod.json": '{"name": "p", "preview": "img/shot.png"}',
                                                           "__init__.py": MOD_INIT, "img/shot.png": shot.getvalue()}))})
    assert c.get("/api/mods/p/preview").content == shot.getvalue()
    assert c.get("/api/mods/spotify/preview").status_code == 404 == c.get("/api/mods/nope/preview").status_code
    assert c.get("/api/settings").json()["restart_required"] is True
    assert "dotstage/clock-date" in c.get("/api/templates").json()


def test_builtin_and_example_mods_load(tmp_path):
    app = App(tmp_path, backend="preview", mod_paths=[EXAMPLES / "hello"])
    for name in ("spotify", "google_calendar", "hello"):
        assert app.mods.mods[name].loaded, app.mods.mods[name].error
    assert {"google_calendar/agenda", "hello/bounce"} <= set(app.templates)
    scene = from_dict(app.templates_for((64, 32))["hello/bounce"])
    ctx = Context(data={"dice.value": 4})
    positions = set()
    for f in range(20):
        scene.tick(f / 10, ctx, (64, 32))
        positions.add(scene.children[0]._parts[0].x)
    assert len(positions) > 5  # it moves


def test_calendar_when_labels():
    import datetime as dt

    from dotstage.mods_builtin.google_calendar import when

    now = dt.datetime(2026, 12, 4, 10, 0).astimezone()
    assert when({"date": "2026-12-04"}, now, "de") == "Heute"
    assert when({"date": "2026-12-05"}, now, "de") == "Morgen"
    assert when({"dateTime": now.replace(hour=14).isoformat()}, now, "de") == "Heute 14:00"
    assert when({"date": "2026-12-11"}, now, "de") == "Fr 11.12."
    assert when({"date": "2026-12-05"}, now) == "Tomorrow"
    assert when({"date": "2026-12-11"}, now) == "Fri 12/11"


def test_google_oauth_url_has_offline_access(tmp_path):
    App(tmp_path, backend="preview")  # loads the built-in mods, which register the type
    svc = SERVICE_TYPES["google_calendar"](id="cal", client_id="x")
    q = parse_qs(urlparse(auth_oauth.start(svc)).query)
    assert q["access_type"] == ["offline"] and q["prompt"] == ["consent"]


def test_google_calendar_merges_several_calendars(tmp_path, monkeypatch):
    import sys

    from dotstage import mods

    App(tmp_path, backend="preview")
    feeds = {
        "primary": [{"summary": "B", "start": {"dateTime": "2099-01-02T10:00:00+01:00"}}],
        "team%40group": [{"summary": "A", "start": {"date": "2099-01-01"}},
                         {"summary": "C", "start": {"dateTime": "2099-01-03T09:00:00Z"}}],
    }

    async def fake_token(svc):
        return "t"

    async def fake_get_json(url, headers=None, **kw):
        return {"items": feeds[url.split("/calendars/")[1].split("/")[0]]}

    cls = SERVICE_TYPES["google_calendar"]
    monkeypatch.setattr(sys.modules[cls.__module__], "access_token", fake_token)
    monkeypatch.setattr(mods.ModAPI, "get_json", staticmethod(fake_get_json))
    svc = cls(id="cal", calendar_id="primary, team@group", max_events=2)
    out = asyncio.run(svc.fetch())
    assert [e["title"] for e in out["_events"]] == ["A", "B"] and out["next_title"] == "A"


def test_data_list_widget():
    scene = Scene(children=[from_dict({"type": "data_list", "key": "x._items", "format": "{title}"})])
    items = [{"when": "Heute", "title": "Zahnarzt {evil}", "color": "#ff0000"}]
    ctx = Context(data={"x._items": items})
    scene.tick(0, ctx, (64, 32))
    scene.tick(0.1, ctx, (64, 32))
    widget = scene.children[0]
    assert [p.text for p in widget._parts] == ["Heute", "Zahnarzt (evil)"]  # prefix, then text
    assert (255, 0, 0) in {c for _, c in scene._layer.convert("RGB").getcolors()}


def test_data_list_long_text_scrolls():
    scene = Scene(children=[from_dict({"type": "data_list", "key": "x._items", "prefix": ""})])
    ctx = Context(data={"x._items": [{"title": "Kurz"}, {"title": "Ein sehr langer Termin, der nicht passt"}]})
    scene.tick(0, ctx, (64, 32))
    short, long = scene.children[0]._parts
    assert short.type == "text" and long.type == "scrolling_text"
    xs = set()
    for f in range(1, 20):
        scene.tick(f / 10, ctx, (64, 32))
        xs.add(scene.children[0]._parts[1]._parts[0].x)  # the list rebuilds once after its first data
    assert len(xs) > 5  # it moves


def test_templates_are_localized(tmp_path):
    app = App(tmp_path, backend="preview")
    en = app.templates_for((64, 32))
    de = app.templates_for((64, 32), "de")
    assert en["dotstage/clock-date"]["name"] == "Clock & date" and de["dotstage/clock-date"]["name"] == "Uhr & Datum"
    assert "i18n" not in de["dotstage/clock-date"]
    clocks = [c for c in de["dotstage/clock-date"]["children"] if c["type"] in ("clock", "date")]
    assert clocks and all(c["lang"] == "de" for c in clocks)
    assert de["google_calendar/agenda"]["children"][-1]["empty_text"] == "Keine Termine"
    assert app.templates_for((64, 64), "de")["dotstage/weather"]["children"][-1]["text"] == "{weather.sunset}"
    for tpl in [*en.values(), *de.values()]:
        app.scenes.parse_dict(tpl)  # every template is a valid scene in both languages


def test_now_playing_colors(tmp_path):
    App(tmp_path, backend="preview")
    ctx = Context(data={"spotify.progress_ms": 500, "spotify.duration_ms": 1000})
    scene = Scene(children=[from_dict({"type": "now_playing", "track": "#ff00ff", "time_color": "#00ff00"})])
    scene.tick(0, ctx, (64, 32))
    img = scene._layer.convert("RGB")
    assert img.getpixel((35 + 20, 30)) == (255, 0, 255)  # empty part of the progress bar
    assert (0, 255, 0) in {c for _, c in img.getcolors()}


def test_mod_json_sharing_fields():
    from dotstage.mods import ModInfo

    info = ModInfo.model_validate({
        "name": "printer_status", "version": "1.2.0", "min_dotstage": "0.12.0", "author": "someone",
        "homepage": "https://github.com/someone/dotstage-printer-status", "license": "MIT",
        "tags": ["3d-printing", "home"], "sizes": ["64x64", "64x32"], "preview": "preview.png"})
    assert info.sizes == ["64x64", "64x32"] and info.preview == "preview.png"
    for bad in ({"homepage": "javascript:alert(1)"}, {"tags": ["Home Lab"]}, {"sizes": ["64*32"]},
                {"preview": "../../etc/passwd.png"}, {"preview": "/abs.png"}, {"preview": "notes.txt"}):
        with pytest.raises(ValidationError):
            ModInfo.model_validate({"name": "m", **bad})


def test_a_revoked_login_asks_to_connect_again(tmp_path, monkeypatch):
    store = SecretStore(tmp_path / "secrets.json")
    svc = service_from_dict({"type": "oauth_test", "id": "o"})
    svc._secrets = store
    answer = [503]

    async def fake_post(url, data, headers=None, timeout=10):
        raise HTTPError(url, answer[0], "no", {}, None)

    monkeypatch.setattr(auth_oauth, "post_form", fake_post)
    store.set("oauth:o", {"access_token": "a", "refresh_token": "r", "expires_at": 0})
    with pytest.raises(HTTPError):
        asyncio.run(auth_oauth.access_token(svc))
    assert auth_oauth.connected(svc, store)  # server trouble: tried again next time
    answer[0] = 400  # invalid_grant: revoked or expired for good
    with pytest.raises(auth_oauth.NotConnected):
        asyncio.run(auth_oauth.access_token(svc))
    assert not auth_oauth.connected(svc, store)  # no more requests, the UI offers "Connect"


def test_one_refresh_for_all_that_survives_a_stop_and_a_rename(tmp_path, monkeypatch):
    store = SecretStore(tmp_path / "secrets.json")
    svc = service_from_dict({"type": "oauth_test", "id": "o"})
    svc._secrets = store
    calls = []

    async def run(code=None):
        calls.clear()
        gate = asyncio.Event()

        async def fake_post(url, data, headers=None, timeout=10):
            calls.append(data)
            await gate.wait()
            if code:
                raise HTTPError(url, code, "no", {}, None)
            return {"access_token": "new", "refresh_token": "r2"}

        monkeypatch.setattr(auth_oauth, "post_form", fake_post)
        store.set("oauth:o", {"access_token": "a", "refresh_token": "r1", "expires_at": 0})
        first, second = (asyncio.create_task(auth_oauth.access_token(svc)) for _ in range(2))
        await asyncio.sleep(0.01)
        first.cancel()  # its service was stopped
        if code:  # logged in again meanwhile
            store.set("oauth:o", {"access_token": "b", "refresh_token": "other", "expires_at": 0})
        else:  # renamed meanwhile
            store.set("oauth:p", store.get("oauth:o"))
            store.delete("oauth:o")
        gate.set()
        return await second

    assert asyncio.run(run()) == "new"
    assert len(calls) == 1 and store.get("oauth:p")["refresh_token"] == "r2" and store.get("oauth:o") is None
    with pytest.raises(auth_oauth.NotConnected):
        asyncio.run(run(400))
    assert store.get("oauth:o")["refresh_token"] == "other"  # the new login stays


def test_min_dotstage_with_prereleases(tmp_path, monkeypatch):
    mod = tmp_path / "mods" / "m"
    mod.mkdir(parents=True)
    (mod / "__init__.py").write_text(MOD_INIT)
    for version, needs, ok in (("0.15.5-rc.1", "0.15.5", True), ("0.15.4", "0.15.5", False), ("0.16.0", "0.15", True)):
        monkeypatch.setattr("dotstage.mods.__version__", version)
        (mod / "mod.json").write_text(f'{{"name": "m", "min_dotstage": "{needs}"}}')
        assert App(tmp_path, backend="preview").mods.mods["m"].loaded is ok
