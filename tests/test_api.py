import asyncio
import io
import json
import struct
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from dotstage.app import App
from dotstage.web.api import create_api


def test_setup_and_auth(app):
    c = TestClient(create_api(app))
    assert c.get("/api/status").json()["setup_needed"] is True
    assert c.get("/api/scenes").status_code == 401
    assert c.post("/api/setup", json={"password": "123"}).status_code == 400
    assert c.post("/api/setup", json={"password": "secret123"}).status_code == 200
    assert c.get("/api/scenes").status_code == 200
    assert c.post("/api/setup", json={"password": "other123"}).status_code == 409
    fresh = TestClient(create_api(app))
    assert fresh.get("/api/scenes").status_code == 401
    assert fresh.post("/api/login", json={"password": "wrong"}).status_code == 401
    assert fresh.post("/api/login", json={"password": "secret123"}).status_code == 200
    assert fresh.get("/api/status").json()["logged_in"] is True


def test_login_locks_out_an_ip_after_too_many_failures(app, client):
    c = TestClient(create_api(app))
    for _ in range(4):
        assert c.post("/api/login", json={"password": "wrong"}).status_code == 401
    assert c.post("/api/login", json={"password": "secret123"}).status_code == 200  # success resets the count
    for _ in range(5):
        assert c.post("/api/login", json={"password": "wrong"}).status_code == 401
    r = c.post("/api/login", json={"password": "secret123"})  # even the right one, until the window ends
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_session_cookie_from_before_the_rename_still_works_until_logout(app, client):
    token = client.cookies["dotstage_session"]
    old = TestClient(create_api(app), cookies={"pyxel_session": token})
    assert old.get("/api/scenes").status_code == 200
    cleared = old.post("/api/logout").headers.get_list("set-cookie")
    assert all(any(c.startswith(f'{name}=""') for c in cleared) for name in ("dotstage_session", "pyxel_session"))


def test_poweroff_goes_through_the_updater(app, client, monkeypatch):
    from dotstage import updater
    monkeypatch.setattr(updater, "installed", lambda: False)
    assert client.post("/api/poweroff").status_code == 409
    monkeypatch.setattr(updater, "installed", lambda: True)
    assert client.post("/api/poweroff").status_code == 200
    assert (app.data_dir / updater.REQUEST).read_text() == '{"action": "poweroff"}'


def test_password_change_logs_out_others(app, client):
    other = TestClient(create_api(app))
    other.post("/api/login", json={"password": "secret123"})
    r = client.post("/api/password", json={"old": "secret123", "new": "newsecret"})
    assert r.status_code == 200
    assert client.get("/api/scenes").status_code == 200
    # other client still holds a token signed with the old key; a new API instance reloads it
    assert TestClient(create_api(app), cookies=other.cookies).get("/api/scenes").status_code == 401


def test_scene_crud(client, app):
    scene = {"type": "scene", "children": [{"type": "text", "text": "hi"}]}
    assert client.put("/api/scenes/demo", json=scene).status_code == 200
    assert client.get("/api/scenes/demo").json()["children"][0]["text"] == "hi"
    assert client.put("/api/scenes/demo", json={"type": "rect"}).status_code == 400
    assert client.put("/api/scenes/demo", json={"type": "scene", "x": "a"}).status_code == 422
    assert client.put("/api/scenes/bad.id", json=scene).status_code == 400
    assert client.post("/api/scenes/demo/pin").status_code == 200
    status = client.get("/api/status").json()
    assert status["pinned"] == "demo" and status["current_name"]
    assert "current_name" not in TestClient(client.app).get("/api/status").json()  # names only when logged in
    assert client.delete("/api/scenes/demo").status_code == 200
    assert "demo" not in client.get("/api/scenes").json()


def test_types_have_schemas(client):
    types = client.get("/api/types").json()
    assert "text" in types["nodes"] and "weather" in types["services"]
    assert "update_hz" in types["nodes"]["clock"]["properties"]


def test_types_are_built_once(client, monkeypatch):
    from dotstage.nodes import REGISTRY

    first = client.get("/api/types")
    assert first.headers["content-type"] == "application/json"
    monkeypatch.setattr(REGISTRY["text"], "model_json_schema", lambda: pytest.fail("built again"))
    assert client.get("/api/types").content == first.content


def test_assets(client):
    buf = io.BytesIO()
    Image.new("RGB", (2, 2)).save(buf, "PNG")
    r = client.post("/api/assets/images", files={"file": ("dot.png", buf.getvalue())})
    assert r.status_code == 200
    assert client.get("/api/assets/images").json() == ["dot.png"]
    assert client.get("/api/assets/images/dot.png").status_code == 200
    bad = client.post("/api/assets/images", files={"file": ("x.png", b"nope")})
    assert bad.status_code == 400
    assert client.get("/api/assets/secrets").status_code == 404


def test_font_sample(client):
    r = client.get("/api/fonts/6x10.png")
    img = Image.open(io.BytesIO(r.content))
    assert r.status_code == 200 and img.height == 10 and img.getbbox()  # one line, something drawn
    assert client.get("/api/fonts/nope.png").status_code == 404
    assert client.get("/api/fonts/6x10.png?size=9999").status_code == 422


def test_settings_restart_flag(client, app):
    s = client.get("/api/settings").json()
    assert "password_hash" not in s["settings"]
    s["settings"]["matrix"]["brightness"] = 50
    assert client.put("/api/settings", json=s["settings"]).json()["restart_required"] is False
    assert app.display.brightness == 50
    s["settings"]["matrix"]["rows"] = 16
    assert client.put("/api/settings", json=s["settings"]).json()["restart_required"] is True
    assert app.settings.password_hash  # not wiped by the PUT


def test_services(client):
    assert client.put("/api/services/sys", json={"type": "system"}).status_code == 200
    assert client.post("/api/services/sys/refresh").status_code == 200
    assert "sys.hostname" in client.get("/api/data").json()
    assert client.put("/api/services/x", json={"type": "nope"}).status_code == 400


def test_preview_websocket(client, app):
    with client.websocket_connect("/api/preview") as ws:
        msg = ws.receive_bytes()
    w, h = struct.unpack("<HH", msg[:4])
    assert (w, h) == (app.display.width, app.display.height)
    assert len(msg) == 4 + w * h * 3


def test_update_endpoints_without_updater(client):
    status = client.get("/api/update").json()
    assert status["installed"] is False and status["running_version"]
    assert client.post("/api/update/apply").status_code == 409


def test_notify_webhook(client, app):
    anon = TestClient(create_api(app))
    note = {"title": "Tür", "text": "Es hat geklingelt", "duration": 5}
    assert anon.post("/api/notify", json=note).status_code == 401
    assert anon.post("/api/notify?token=wrong", json=note).status_code == 401
    r = anon.post("/api/notify", json=note, headers={"Authorization": f"Bearer {app.settings.notify_token}"})
    assert r.status_code == 200
    assert app.ctx.data["notify.last_title"] == "Tür"
    assert app.scenes.current(__import__("time").monotonic()).name == "Notification"
    assert client.get("/api/notifications").json()[0]["text"] == "Es hat geklingelt"
    assert client.post("/api/notify", json={"title": "x", "color": "red; rm"}).status_code == 422
    assert client.delete("/api/notifications").status_code == 200
    assert app.ctx.data["notify.count"] == 0


def test_editor_endpoints(client, app):
    scene = {"type": "scene", "children": [
        {"type": "rect", "x": 2, "y": 3, "w": 5, "h": 4, "fill": "#f00"},
        {"type": "group", "x": 10, "y": 10, "w": 20, "h": 10, "children": [{"type": "circle", "x": 5, "y": 5, "r": 2}]},
    ]}
    r = client.put("/api/editor/scene", json=scene).json()["bounds"]
    assert {"path": [0], "x": 2, "y": 3, "w": 5, "h": 4} in r
    assert {"path": [1, 0], "x": 13, "y": 13, "w": 5, "h": 5} in r  # nested: offset by the group
    png = client.post("/api/render", json=scene)
    assert png.headers["content-type"] == "image/png" and png.content[:4] == b"\x89PNG"
    assert client.put("/api/scenes/welcome", json={"type": "scene", "children": []}).status_code == 200
    assert client.get("/api/scenes/welcome/thumb.png").status_code == 200
    assert client.put("/api/editor/scene", json={"type": "rect"}).status_code == 400
    with client.websocket_connect("/api/preview?source=editor") as ws:
        msg = ws.receive_bytes()
    assert len(msg) == 4 + app.display.width * app.display.height * 3


def test_service_types_carry_help(client):
    services = client.get("/api/types").json()["services"]
    assert "open-meteo.com" in services["weather"]["x-help"]["en"]
    assert services["weather"]["x-help"]["de"]


def test_vars_webhook(app, client):
    from dotstage.web.routes.variables import var_value

    assert var_value("+25m", 1000) == 1000 + 1500 and var_value("hello", 0) == "hello"
    anon = TestClient(create_api(app))
    assert anon.post("/api/vars", json={"x": 1}).status_code == 401
    r = anon.post(f"/api/vars?token={app.settings.notify_token}", json={"mood": "happy", "end": "+1h"})
    assert r.status_code == 200 and app.ctx.data["var.mood"] == "happy" and app.ctx.data["var.end"] > 0
    assert client.post("/api/vars", json={"bad name!": 1}).status_code == 400
    client.post("/api/vars", json={"mood": None})
    assert "var.mood" not in app.ctx.data and client.get("/api/vars").json() == {"end": app.ctx.data["var.end"]}



def test_global_values(tmp_path):
    from fastapi.testclient import TestClient

    from dotstage.web.api import create_api

    app = App(tmp_path, backend="preview")
    client = TestClient(create_api(app))
    assert client.get("/api/globals").status_code == 401  # login required
    client.post("/api/setup", json={"password": "secret-pass-1"})
    assert client.put("/api/globals", json={"accent": "#ff2d78", "city": "Berlin", "size": 3}).json()["city"] == "Berlin"
    assert app.ctx.data["global.accent"] == "#ff2d78" and app.ctx.data["global.size"] == 3
    assert client.put("/api/globals", json={"bad name!": 1}).status_code == 400
    assert client.put("/api/globals", json={"x": "y" * 501}).status_code == 400
    client.put("/api/globals", json={"accent": "#00ff00"})  # replaces all: city is gone
    assert "global.city" not in app.ctx.data
    assert App(tmp_path, backend="preview").ctx.data["global.accent"] == "#00ff00"  # persisted



def test_several_playlists(tmp_path):
    from fastapi.testclient import TestClient

    from dotstage.web.api import create_api

    (tmp_path / "playlist.json").write_text('{"items": [{"scene": "welcome", "duration": 7}]}')
    (tmp_path / "scenes").mkdir()
    (tmp_path / "scenes" / "welcome.json").write_text('{"type": "scene", "name": "Welcome", "children": []}')
    app = App(tmp_path, backend="preview")  # the single playlist of older versions becomes "default"
    client = TestClient(create_api(app))
    client.post("/api/setup", json={"password": "secret-pass-1"})
    listing = client.get("/api/playlists").json()
    assert listing["active"] == "default" and listing["playlists"][0]["count"] == 1

    night = {"name": "Night", "items": [{"scene": "welcome", "duration": 60}]}
    assert client.put("/api/playlists/night", json=night).json()["ok"]
    assert client.put("/api/playlists/../x", json=night).status_code in (400, 404, 405)
    assert client.post("/api/playlists/night/activate").json()["ok"]
    assert app.scenes.playlist.name == "Night" and client.get("/api/playlist").json()["name"] == "Night"
    assert client.delete("/api/playlists/night").status_code == 400  # active: pick another first
    assert App(tmp_path, backend="preview").scenes.active == "night"  # remembered

    exported = client.get("/api/playlists/night/export").json()
    assert exported["dotstage_playlist"] == 1 and "welcome" in exported["scenes"]
    exported["scenes"]["extra"] = {"type": "scene", "name": "Extra", "children": []}
    exported["items"].append({"scene": "extra"})
    out = client.post("/api/playlists/import", json=exported).json()
    assert out == {"id": "night-2", "added_scenes": ["extra"], "kept_scenes": ["welcome"]}
    assert "extra" in app.scenes.scenes and len(app.scenes.playlists["night-2"].items) == 2
    bad = {**exported, "scenes": {"../evil": {"type": "scene"}}}
    assert client.post("/api/playlists/import", json=bad).status_code == 400

    client.post("/api/playlists/default/activate")
    assert client.delete("/api/playlists/night").json()["ok"]
    assert client.get("/api/playlists/night").status_code == 404


def test_https_redirect_and_ca_download(tmp_path):
    import shutil

    import pytest
    from fastapi.testclient import TestClient

    from dotstage import tls
    from dotstage.web.api import create_api

    app = App(tmp_path, backend="preview")
    client = TestClient(create_api(app))
    assert client.get("/api/tls/ca.crt").status_code == 404
    app.https_port = 8443  # as while the HTTPS server runs
    r = client.get("/playlist?x=1", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "https://testserver:8443/playlist?x=1"
    app.https_port = 443
    assert client.get("/", follow_redirects=False).headers["location"] == "https://testserver/"
    assert client.get("/api/status").status_code == 200  # webhooks and scripts stay on HTTP
    assert tls.san(["dotstage.local", "192.168.1.5"]) == "DNS:dotstage.local,IP:192.168.1.5"
    if not shutil.which("openssl"):
        pytest.skip("openssl not installed")
    tls.ensure(tmp_path, ["dotstage.local", "127.0.0.1"])
    r = client.get("/api/tls/ca.crt")
    assert r.status_code == 200 and b"BEGIN CERTIFICATE" in r.content


def test_next_and_previous(app, client):
    for sid in ("a", "b", "c"):
        client.put(f"/api/scenes/{sid}", json={"type": "scene", "children": []})
    client.put("/api/playlist", json={"items": [{"scene": s, "duration": 60} for s in ("a", "b", "c")]})
    app.scenes.current(0)
    for path, expected in (("next", "b"), ("previous", "a"), ("previous", "c")):
        assert client.post(f"/api/{path}").json()["ok"]
        app.scenes.current(1)
        assert app.scenes.current_id() == expected
    client.post("/api/scenes/a/pin")
    assert client.post("/api/next").status_code == 409
    assert TestClient(create_api(app)).post("/api/next").status_code == 401


def test_deleting_a_scene_removes_it_from_all_playlists(app, client):
    for sid in ("a", "b"):
        assert client.put(f"/api/scenes/{sid}", json={"type": "scene", "children": []}).json()["ok"]
    window = {"start": "20:00", "end": "23:00", "days": []}
    for pid in ("default", "night"):
        body = {"name": pid, "items": [{"scene": "a"}, {"scene": "b", "duration": 7}, {"scene": "a"}], "windows": [window]}
        assert client.put(f"/api/playlists/{pid}", json=body).json()["ok"]
    assert {p["id"]: p["scenes"] for p in client.get("/api/playlists").json()["playlists"]}["night"] == ["a", "b"]
    assert client.delete("/api/scenes/a").json()["ok"]
    for pid in ("default", "night"):
        saved = client.get(f"/api/playlists/{pid}").json()
        assert [(i["scene"], i["duration"]) for i in saved["items"]] == [("b", 7)]
        assert saved["windows"][0]["start"] == "20:00"
        assert '"a"' not in (app.data_dir / "playlists" / f"{pid}.json").read_text()


def test_rename_service_rewrites_scenes_and_playlists(tmp_path):
    from fastapi.testclient import TestClient

    from dotstage.web.api import create_api

    app = App(tmp_path, backend="preview")
    client = TestClient(create_api(app))
    client.post("/api/setup", json={"password": "secret-pass-1"})
    assert client.put("/api/services/weather", json={"type": "system", "enabled": False}).status_code == 200
    app.ctx.data.update({"weather.temp": 3, "weatherly.temp": 9})
    app.secrets.set("oauth:weather", {"token": "t"})
    scene = {"type": "scene", "name": "W", "children": [
        {"type": "text", "text": "{weather.temp:.0f}° {weatherly.temp}"},
        {"type": "weather_icon", "service": "weather"},
        {"type": "data_list", "key": "weather._daily"},
        {"type": "image", "asset": "weather_cover"},
    ]}
    assert client.put("/api/scenes/w", json=scene).status_code == 200
    client.put("/api/playlists/default", json={"items": [
        {"scene": "w", "when": {"key": "weather.temp", "op": ">", "value": "0"}}]})

    assert client.post("/api/services/missing/rename", json={"id": "other"}).status_code == 404
    client.put("/api/services/clash", json={"type": "system", "enabled": False})
    assert client.post("/api/services/weather/rename", json={"id": "clash"}).status_code == 400
    assert client.post("/api/services/weather/rename", json={"id": "bad id!"}).status_code == 422
    r = client.post("/api/services/weather/rename", json={"id": "wetter"}).json()
    assert r == {"ok": True, "scenes": ["w"], "playlists": ["default"]}

    kids = client.get("/api/scenes/w").json()["children"]
    assert kids[0]["text"] == "{wetter.temp:.0f}° {weatherly.temp}"  # a longer id that starts alike stays
    assert kids[1]["service"] == "wetter" and kids[2]["key"] == "wetter._daily" and kids[3]["asset"] == "wetter_cover"
    assert app.scenes.playlists["default"].items[0].when.key == "wetter.temp"
    assert "wetter" in app.services.services and "weather" not in app.services.services
    assert app.ctx.data["wetter.temp"] == 3 and "weather.temp" not in app.ctx.data
    assert app.secrets.get("oauth:wetter") == {"token": "t"} and app.secrets.get("oauth:weather") is None
    assert "wetter" in {s["id"] for s in client.get("/api/services").json()}


def test_rename_service_adapts_other_services(client, app):
    from dotstage.mods_builtin.history import SLOT

    slot = int(time.time() // SLOT)
    (app.data_dir / "mod-data/history/values.json").parent.mkdir(parents=True, exist_ok=True)
    for sid, body in {
        "weather": {"type": "system"},
        "fake": {"type": "testdata", "replaces": "weather", "values": {"temp": "1"}},
        "history": {"type": "history", "values": {"a": "weather.temp", "b": "{weather.wind}", "c": "weatherly.x"}},
        "calc": {"type": "formula", "formulas": [{"name": "x", "expr": "{weather.temp} + {calc.x}"}]},
    }.items():
        assert client.put(f"/api/services/{sid}", json={**body, "enabled": sid == "history"}).status_code == 200
    app.ctx.data["weather.temp"] = 7
    client.post("/api/services/history/refresh")
    assert client.post("/api/services/weather/rename", json={"id": "wetter"}).status_code == 200
    services = app.services.services
    assert services["fake"].replaces == "wetter"
    assert services["history"].values == {"a": "wetter.temp", "b": "{wetter.wind}", "c": "weatherly.x"}
    assert services["calc"].formulas[0].expr == "{wetter.temp} + {calc.x}"
    stored = json.loads((app.data_dir / "mod-data/history/values.json").read_text())
    assert stored["{wetter.temp}"][0][0] >= slot and "{weather.temp}" not in stored  # the curve goes on
    client.post("/api/services/calc/rename", json={"id": "sum"})
    assert app.services.services["sum"].formulas[0].expr == "{wetter.temp} + {sum.x}"  # also in itself


@pytest.mark.parametrize("sid", ["var", "global", "notify", "wifi"])
def test_reserved_service_ids(client, sid):
    assert client.put(f"/api/services/{sid}", json={"type": "system"}).status_code == 400
    client.put("/api/services/sys", json={"type": "system", "enabled": False})
    assert client.post("/api/services/sys/rename", json={"id": sid}).status_code == 400
    assert client.post("/api/services/sys/refresh").status_code == 400  # it is off


def test_whole_numbers_stay_whole(client):
    assert client.post("/api/vars", json={"n": 5, "f": 1.5, "b": True}).text == '{"n":5,"f":1.5,"b":true}'
    assert client.put("/api/globals", json={"n": 5, "b": False}).text == '{"n":5,"b":false}'


def test_screens_start_from_the_built_in_look(client):
    assert client.get("/api/screens").json() == [
        {"id": s, "custom": False} for s in ("boot", "notification", "update", "wifi-setup", "ip-address", "idle")]
    assert client.post("/api/screens/update").json() == {"id": "update"}
    assert client.get("/api/scenes/update").json()["name"] == "Update"
    client.put("/api/scenes/update", json={"type": "scene", "name": "Mine", "children": []})
    client.post("/api/screens/update")  # an existing one is kept
    assert client.get("/api/scenes/update").json()["name"] == "Mine"
    assert client.post("/api/screens/nope").status_code == 404


def test_storage_and_memory(client, tmp_path):
    from dotstage import sysinfo

    s = client.get("/api/system/storage").json()
    assert s["total"] >= s["used"] > 0 and s["mod_data"] >= 0 and set(s["assets"]) == {"images", "videos", "fonts"}
    assert s["mods"] and s["mods"][0]["bytes"] >= s["mods"][-1]["bytes"] > 0  # biggest first
    assert set(client.get("/api/system/memory").json()) == {"total", "available", "process", "history"}

    (tmp_path / "self").mkdir()  # a fake /proc
    (tmp_path / "meminfo").write_text("MemTotal:  948304 kB\nMemFree: 1 kB\nMemAvailable:  512000 kB\n")
    (tmp_path / "self" / "status").write_text("Name:\tpython\nVmRSS:\t   81920 kB\n")
    assert sysinfo.memory(tmp_path) == {"total": 948304 * 1024, "available": 512000 * 1024, "process": 81920 * 1024}
    assert sysinfo.memory(tmp_path / "nope") == {"total": None, "available": None, "process": None}


def test_python_runtime(client):
    import platform

    p = client.get("/api/system/python").json()
    assert p["version"] == platform.python_version() and "MainThread" in p["threads"]
    assert p["uptime"] > 0 and p["cpu_seconds"] > 0 and p["tasks"] >= 1 and p["loop_ms"] >= 0
    assert p["gc"]["runs"] and p["gc"]["uncollectable"] >= 0
    assert TestClient(client.app).get("/api/system/python").status_code == 401  # logged out


def test_status_poll_marks_web_open(app, client):
    from dotstage.app import WEB_IDLE

    assert time.monotonic() - app.web_seen >= WEB_IDLE
    TestClient(create_api(app)).get("/api/status")  # logged out: does not count
    assert time.monotonic() - app.web_seen >= WEB_IDLE
    client.get("/api/status")
    assert time.monotonic() - app.web_seen < WEB_IDLE


def test_cpu_per_core(client, tmp_path):
    from dotstage import sysinfo

    assert set(client.get("/api/system/cpu").json()) == {"isolated", "history", "undervoltage"}
    stat = "cpu  9 0 9 9 0 0 0 0\ncpu0 {} 0 0 {} 0 0 0 0\ncpu1 0 0 0 {} 0 0 0 0\nintr 1 2\n"
    (tmp_path / "stat").write_text(stat.format(10, 90, 100))
    before = sysinfo.core_jiffies(tmp_path)
    (tmp_path / "stat").write_text(stat.format(85, 115, 200))  # core 0: 75 of 100 busy, core 1 idle
    assert sysinfo.core_load(before, sysinfo.core_jiffies(tmp_path)) == [75.0, 0.0]
    assert sysinfo.core_jiffies(tmp_path / "nope") == []

    (tmp_path / "class/thermal/thermal_zone0").mkdir(parents=True)
    (tmp_path / "class/thermal/thermal_zone0/temp").write_text("52300\n")
    (tmp_path / "devices/system/cpu").mkdir(parents=True)
    (tmp_path / "devices/system/cpu/isolated").write_text("1,3-4\n")
    assert sysinfo.cpu_temp(tmp_path) == 52.3 and sysinfo.isolated_cores(tmp_path) == [1, 3, 4]
    (tmp_path / "devices/system/cpu/isolated").write_text("\n")  # isolcpus off
    assert sysinfo.isolated_cores(tmp_path) == [] and sysinfo.cpu_temp(tmp_path / "nope") is None


def test_undervoltage_is_counted_per_drop(app, tmp_path, monkeypatch):
    from dotstage import sysinfo

    assert sysinfo.undervoltage(tmp_path / "nope") is None
    for i, name in enumerate(("cpu_thermal", "rpi_volt")):
        (tmp_path / f"class/hwmon/hwmon{i}").mkdir(parents=True)
        (tmp_path / f"class/hwmon/hwmon{i}/name").write_text(name + "\n")
    alarm = tmp_path / "class/hwmon/hwmon1/in0_lcrit_alarm"
    read = sysinfo.undervoltage
    monkeypatch.setattr(sysinfo, "undervoltage", lambda: read(tmp_path))
    app._check_voltage()  # no alarm file
    assert app.undervoltage == {"now": None, "last": None, "count": 0}
    for value in "0110100":
        alarm.write_text(value + "\n")
        app._check_voltage()
    assert app.undervoltage["count"] == 2 and app.undervoltage["now"] is False and app.undervoltage["last"]


def test_lucide_icons(client):
    import io

    from PIL import Image

    names = client.get("/api/icons").json()
    assert "bell" in names["pixel"] and len(names["lucide"]) > 2000 and "gamepad-2" in names["lucide"]
    png = client.get("/api/icons/lucide:gamepad-2.png?size=16")
    assert png.status_code == 200 and Image.open(io.BytesIO(png.content)).size == (16, 16)
    assert client.get("/api/icons/lucide:nope.png").status_code == 404
    scene = {"type": "scene", "children": [{"type": "icon", "icon": "lucide:heart", "size": 20, "color": "#ff0000"}]}
    img = Image.open(io.BytesIO(client.post("/api/render", json=scene).content)).convert("RGB")
    assert img.crop((0, 0, 20, 20)).getbbox() and not img.crop((21, 0, 64, 32)).getbbox()
    scene["children"][0]["icon"] = "lucide:nope"
    assert client.post("/api/render", json=scene).status_code in (400, 422)


def test_live_edit(client, app):
    import time

    scene = {"type": "scene", "background": "#ff0000", "children": []}
    client.put("/api/editor/scene?live=true", json=scene)
    assert client.get("/api/status").json()["live_edit"] and app.engine.live is not None
    assert app.engine.live is not app.editor.scene  # each thread ticks its own copy
    app.engine.step(time.monotonic())
    assert app.engine.frame.getpixel((0, 0)) == (255, 0, 0)  # on the matrix instead of the playlist
    client.put("/api/editor/scene", json=scene)  # without live: the matrix keeps the last live scene
    assert app.engine.live is not None
    client.delete("/api/editor/live")
    assert not client.get("/api/status").json()["live_edit"]
    client.put("/api/editor/scene?live=true", json=scene)
    app.engine.live_ok = lambda: False  # the editor was closed without switching it off
    app.engine.step(time.monotonic())
    assert app.engine.live is None


def test_settings_location_is_the_services_default(client, app):
    from dotstage.services import SERVICE_TYPES

    weather = SERVICE_TYPES["weather"](id="weather")
    assert weather.latitude is None and weather.place() == (52.52, 13.41)
    s = client.get("/api/settings").json()["settings"]
    s["latitude"], s["longitude"] = 48.14, 11.58
    assert client.put("/api/settings", json=s).json()["restart_required"] is False
    assert weather.place() == (48.14, 11.58)  # applies right away, no restart
    own = SERVICE_TYPES["weather"](id="w2", latitude=50.0, longitude=8.0)
    assert own.place() == (50.0, 8.0)  # own coordinates win


def test_spa_serves_ui_files_but_not_outside(client):
    index = client.get("/")
    if "Web UI not built" in index.text:
        pytest.skip("web UI not built")
    assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg")
    assert client.get("/some/client/route").text == index.text
    assert client.get("/api/no/such/thing").status_code == 404
    # traversal out of dist falls back to index.html instead of leaking files
    assert client.get("/..%2f..%2f__init__.py").text == index.text


PUBLIC = {("GET", "/ext/page.js"), ("GET", "/api/status"), ("POST", "/api/setup"), ("POST", "/api/login"), ("POST", "/api/logout"),
          ("GET", "/api/tls/ca.crt"), ("POST", "/api/notify"), ("POST", "/api/vars"),
          ("GET", "/api/docs")}  # a static page; the API it shows needs the login


def test_every_api_route_needs_login_except_the_public_ones(app, client):
    from fastapi.routing import APIRoute

    api = create_api(app)
    anon = TestClient(api)
    # the schema also has the routes of the included routers; api.routes the ones hidden from it
    routes = {(method.upper(), path) for path, methods in api.openapi()["paths"].items() for method in methods}
    routes |= {(method, r.path) for r in api.routes if isinstance(r, APIRoute) and r.path.startswith(("/api/", "/ext/"))
               for method in r.methods - {"HEAD"}}
    for method, path in routes - PUBLIC:
        url = path.replace("{", "").replace("}", "")  # any value will do
        assert anon.request(method, url).status_code == 401, (method, path)
    assert len(routes) > 80 and routes >= PUBLIC


def test_sessions_expire_and_need_their_signature(tmp_path):
    from dotstage.web.auth import SESSION_TTL, Sessions

    s = Sessions(tmp_path / "session.key")
    token = s.issue(1000)
    assert s.valid(token, 1000 + SESSION_TTL - 1)
    assert not s.valid(token, 1000 + SESSION_TTL)  # expired
    exp, rnd, sig = token.split(".")
    assert not s.valid(f"{int(exp) + 9999}.{rnd}.{sig}", 1000)  # a longer life needs a new signature
    assert not s.valid(f"{exp}.{rnd}.{'0' * len(sig)}", 1000)
    assert not s.valid(exp, 1000) and not s.valid("", 1000) and not s.valid(None, 1000)


def test_preview_websocket_needs_login(app, client):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc, TestClient(create_api(app)).websocket_connect("/api/preview") as ws:
        ws.receive_bytes()
    assert exc.value.code == 4401


def test_webhooks_without_a_notify_token_need_login(app, client):
    app.settings.notify_token = ""
    anon = TestClient(create_api(app))
    assert anon.post("/api/notify?token=", json={"title": "x"}).status_code == 401
    assert anon.post("/api/vars", json={"a": 1}, headers={"Authorization": "Bearer "}).status_code == 401
    assert client.post("/api/vars", json={"a": 1}).status_code == 200


def test_parallel_setups_set_only_one_password(app):
    import httpx

    async def run():
        transport = httpx.ASGITransport(app=create_api(app))
        async with httpx.AsyncClient(transport=transport, base_url="http://pi") as a, \
                httpx.AsyncClient(transport=transport, base_url="http://pi") as b:
            return await asyncio.gather(a.post("/api/setup", json={"password": "owner123"}),
                                        b.post("/api/setup", json={"password": "intruder1"}))

    assert sorted(r.status_code for r in asyncio.run(run())) == [200, 409]


def test_big_bodies_without_login_are_refused_before_reading(app, client):
    anon = TestClient(create_api(app))
    big = b'{"a": "' + b"x" * (2 * 1024 * 1024) + b'"}'
    headers = {"Content-Type": "application/json"}
    assert anon.post("/api/vars", content=big, headers=headers).status_code == 413
    chunked = anon.post("/api/vars", content=iter([big[:1024 * 1024], big[1024 * 1024:]]), headers=headers)
    assert chunked.status_code == 413  # no length up front
    assert anon.post("/api/notify", json={"title": "x"}).status_code == 401  # small ones still get through
    assert client.post("/api/vars", content=big, headers=headers).status_code == 400  # logged in: the route decides


def test_session_cookie_is_secure_over_https(app, client):
    for base, secure in (("https://pi", True), ("http://pi", False)):
        r = TestClient(create_api(app), base_url=base).post("/api/login", json={"password": "secret123"})
        assert ("secure" in r.headers["set-cookie"].lower()) is secure, base


def test_preview_stops_when_the_browser_goes_away(app, client):
    api = create_api(app)
    cookie = "; ".join(f"{k}={v}" for k, v in client.cookies.items())
    scope = {"type": "websocket", "path": "/api/preview", "raw_path": b"/api/preview",
             "query_string": b"source=editor", "headers": [(b"cookie", cookie.encode())],
             "scheme": "ws", "server": ("testserver", 80), "client": ("127.0.0.1", 1), "subprotocols": []}
    messages = [{"type": "websocket.connect"}, {"type": "websocket.disconnect", "code": 1001}]

    async def receive():
        return messages.pop(0) if messages else await asyncio.Event().wait()

    async def send(message):
        pass

    async def run():
        await asyncio.wait_for(api(scope, receive, send), 3)  # ran forever before: live edit stayed on

    asyncio.run(run())


def test_logout_ends_that_session_on_the_server(app, client):
    from dotstage.web.auth import COOKIE, Sessions

    other = TestClient(create_api(app))
    assert other.post("/api/login", json={"password": "secret123"}).status_code == 200
    token = client.cookies.get(COOKIE)
    assert client.post("/api/logout").status_code == 200
    copied = TestClient(create_api(app), cookies={COOKIE: token})  # e.g. a cookie taken off the device
    assert copied.get("/api/scenes").status_code == 401
    assert other.get("/api/scenes").status_code == 200  # other browsers stay logged in
    sessions = Sessions(app.data_dir / "session.key")  # after a restart too
    assert not sessions.valid(token, time.time())
    old_style = f"{int(time.time()) + 60}.{sessions._sign(str(int(time.time()) + 60))}"
    assert sessions.valid(old_style, time.time())  # tokens from before keep working until they expire


def test_api_docs_load_only_the_checked_swagger_files(app):
    html = TestClient(create_api(app)).get("/api/docs").text
    assert "swagger-ui-dist@5.36.0/swagger-ui-bundle.js" in html and html.count('integrity="sha384-') == 2


def test_new_time_windows_must_not_be_empty(app, client):
    empty = {"start": "22:00", "end": "22:00", "days": []}
    settings = client.get("/api/settings").json()["settings"]
    r = client.put("/api/settings", json={**settings, "schedule": [{**empty, "brightness": 0}]})
    assert r.status_code == 422 and "never be active" in r.text
    r = client.put("/api/playlist", json={"name": "x", "items": [{"scene": "a", "window": empty}]})
    assert r.status_code == 422 and "never be active" in r.text
    r = client.put("/api/services/t", json={"type": "time", "windows": [{**empty, "name": "n"}]})
    assert r.status_code == 422 and "never be active" in r.text
    (app.data_dir / "settings.json").write_text(json.dumps({"schedule": [empty]}))
    from dotstage import config
    assert config.load(app.data_dir).schedule[0].start == "22:00"  # stored files load as they are


def test_the_dotstage_ca_may_only_sign_local_names(tmp_path):
    import shutil
    import subprocess

    from dotstage import tls

    if not shutil.which("openssl"):
        pytest.skip("openssl not installed")
    tls.ensure(tmp_path, ["dotstage.local", "localhost", "192.168.1.5", "8.8.8.8", "example.com"])
    d = tmp_path / "tls"

    def text(name):
        return subprocess.run(["openssl", "x509", "-noout", "-text", "-in", name], cwd=d,
                              capture_output=True, text=True, check=True).stdout

    assert "Name Constraints" in text("ca.crt")
    sans = text("server.crt")
    assert "dotstage.local" in sans and "192.168.1.5" in sans and "8.8.8.8" not in sans and "example.com" not in sans
    ok = subprocess.run(["openssl", "verify", "-CAfile", "ca.crt", "server.crt"], cwd=d, capture_output=True, text=True,
                        check=False)
    assert ok.returncode == 0, ok.stdout + ok.stderr


def test_the_system_page_shows_the_recent_log(client):
    import logging

    from dotstage import sysinfo

    logging.getLogger("dotstage.test").warning("disk almost full\n  details")
    lines = client.get("/api/system/logs").json()
    line = lines[-1]
    assert (line["level"], line["name"], line["text"]) == ("WARNING", "dotstage.test", "disk almost full\n  details")
    assert client.get(f"/api/system/logs?after={line['n']}").json() == []  # only what is new
    assert client.get(f"/api/system/logs?after={line['n'] + 999}").json() == lines  # after a restart: all again
    logging.getLogger("dotstage.test").error("x" * 10_000)
    assert len(sysinfo.LOGS.since(line["n"])[0]["text"]) == 4000  # outside error texts can't fill the RAM


def test_schedule_switch_and_playlist_windows(app, client):
    assert client.get("/api/status").json()["schedule_on"] is True
    assert set(client.get("/api/status").json()["sun"]) == {"sunrise", "sunset"}
    assert "sun" not in TestClient(create_api(app)).get("/api/status").json()  # not logged in
    assert client.post("/api/schedule", json={"on": False}).json()["ok"]
    assert client.get("/api/status").json()["schedule_on"] is False
    assert client.get("/api/settings").json()["settings"]["schedule_on"] is False
    assert TestClient(create_api(app)).post("/api/schedule", json={"on": True}).status_code == 401

    window = {"start": "sunset-30", "end": "23:00", "days": [4, 5]}
    assert client.put("/api/playlists/eve", json={"name": "Eve", "items": [], "windows": [window]}).json()["ok"]
    assert client.get("/api/playlists/eve").json()["windows"] == [window]
    listing = {p["id"]: p["timed"] for p in client.get("/api/playlists").json()["playlists"]}
    assert listing["eve"] is True and listing["default"] is False
    same = {"start": "sunset", "end": "sunset", "days": []}
    assert client.put("/api/playlists/eve", json={"windows": [same]}).status_code == 422
    exported = client.get("/api/playlists/eve/export").json()
    copy = client.post("/api/playlists/import", json=exported).json()["id"]
    assert client.get(f"/api/playlists/{copy}").json()["windows"] == []  # an import never takes over by itself


def test_a_new_address_gets_a_new_certificate(app, monkeypatch):
    from dotstage import app as app_module
    from dotstage import tls

    hosts = [["pi", "10.0.0.5"], ["pi"], ["pi", "10.0.0.9"], ["pi", "10.0.0.9"]]  # same, offline, new, same
    made, loaded = [], []
    monkeypatch.setattr(tls, "hosts", lambda: hosts.pop(0))
    monkeypatch.setattr(tls, "ensure", lambda d, names: made.append(names) or ("crt", "key"))

    async def sleep(seconds):
        if not hosts:
            raise asyncio.CancelledError

    monkeypatch.setattr(app_module.asyncio, "sleep", sleep)
    context = type("Context", (), {"load_cert_chain": lambda self, *files: loaded.append(files)})()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(app._renew_cert(context, ["pi", "10.0.0.5"]))
    assert made == [["pi", "10.0.0.9"]] and loaded == [("crt", "key")]


def test_template_thumbnails(client):
    names = list(client.get("/api/templates").json())
    r = client.get("/api/templates/thumb.png", params={"name": names[0], "lang": "de"})
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (64, 32)
    assert "max-age" in r.headers["cache-control"]
    assert client.get("/api/templates/thumb.png", params={"name": "nope"}).status_code == 404
