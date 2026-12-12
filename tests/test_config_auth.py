import time

import pytest
from pydantic import ValidationError

from dotstage import config
from dotstage.web.auth import hash_password, verify_password


def test_set_value_and_save(tmp_path):
    s = config.set_value(config.Settings(), "matrix.rows", "16")
    s = config.set_value(s, "matrix.hardware_mapping", "adafruit-hat")
    config.save(tmp_path, s)
    loaded = config.load(tmp_path)
    assert loaded.matrix.rows == 16 and loaded.matrix.hardware_mapping == "adafruit-hat"
    with pytest.raises(ValidationError):
        config.set_value(s, "matrix.rows", "many")
    with pytest.raises(KeyError):
        config.set_value(s, "matrix.nope", "1")


def test_password_hash():
    stored = hash_password("secret123")
    assert verify_password("secret123", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("secret123", "garbage")


def test_schedule_brightness_windows():
    s = config.Settings.model_validate({"matrix": {"brightness": 80}, "schedule": [
        {"start": "23:00", "end": "08:00", "brightness": 0},
        {"start": "18:00", "end": "23:00", "brightness": 30},
    ]})
    def at(hhmm, day="2026-12-07"):  # a Monday
        return time.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M")

    times = ("22:59", "23:00", "03:00", "07:59", "08:00", "12:00", "18:00")
    assert [s.brightness_at(at(t)) for t in times] == [30, 0, 0, 0, 80, 80, 30]
    assert s.brightness_at(at("03:00"), web_open=True) == 0  # web_brightness 0 = unchanged
    s.web_brightness = 40
    assert [s.brightness_at(at(t), web_open=True) for t in ("03:00", "12:00")] == [40, 40]
    assert s.brightness_at(at("03:00")) == 0
    with pytest.raises(ValidationError):
        config.Settings.model_validate({"schedule": [{"start": "24:00"}]})
    with pytest.raises(ValidationError):
        config.Settings.model_validate({"schedule": [{"days": [7]}]})

    weekend = config.TimeWindow(start="23:00", end="10:00", days=[4, 5])  # Fri + Sat nights
    assert weekend.active(at("23:30", "2026-12-11"))  # Friday evening
    assert weekend.active(at("09:00", "2026-12-12"))  # Saturday morning, still Friday night
    assert weekend.active(at("09:00", "2026-12-13"))  # Sunday morning, still Saturday night
    assert not weekend.active(at("09:00", "2026-12-14"))  # Monday morning, Sunday night
    assert not weekend.active(at("23:30", "2026-12-13"))  # Sunday evening


def test_a_short_session_key_is_replaced(tmp_path):
    from dotstage.web.auth import Sessions

    (tmp_path / "session.key").write_bytes(b"")  # e.g. a power cut right after it was created
    s = Sessions(tmp_path / "session.key")
    assert len(s.key) == 32 and (tmp_path / "session.key").read_bytes() == s.key
    forged = "9999999999." + __import__("hmac").new(b"", b"9999999999", "sha256").hexdigest()
    assert not s.valid(forged, 0)


def test_write_atomic_never_follows_a_planted_link(tmp_path):
    victim = tmp_path / "passwd"
    victim.write_text("root:x:0:0")
    try:
        (tmp_path / "settings.json.tmp").symlink_to(victim)
    except OSError:
        pytest.skip("no symlinks here (Windows without developer mode)")
    config.save(tmp_path, config.Settings())  # as root (CLI, installer) into the service user's folder
    assert victim.read_text() == "root:x:0:0"
    assert config.load(tmp_path) == config.Settings()


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="POSIX file modes")
def test_settings_file_is_only_for_the_service_user(tmp_path):
    config.save(tmp_path, config.Settings())
    assert (tmp_path / "settings.json").stat().st_mode & 0o777 == 0o600


def test_privileges_are_always_dropped_to_the_service_user(monkeypatch):
    import sys
    import types

    from dotstage import display

    s = config.Settings.model_validate({"matrix": {"drop_priv_user": "root", "drop_priv_group": "root"}})
    assert "drop_priv_user" not in s.matrix.model_dump()

    class Matrix:
        def __init__(self, options):
            self.options, self.width, self.height = options, 64, 32

        def CreateFrameCanvas(self):
            return None

    fake = types.SimpleNamespace(RGBMatrix=Matrix, RGBMatrixOptions=types.SimpleNamespace)
    monkeypatch.setitem(sys.modules, "rgbmatrix", fake)
    opts = display.RGBMatrixDisplay(s.matrix).matrix.options
    assert opts.drop_priv_user == opts.drop_priv_group == config.service_user()


def test_set_password_logs_everyone_out(tmp_path, monkeypatch, capsys):
    import io

    from dotstage.__main__ import main
    from dotstage.web.auth import Sessions

    old = Sessions(tmp_path / "session.key")
    token = old.issue(time.time())
    monkeypatch.setattr("sys.stdin", io.StringIO("newsecret\n"))
    assert main(["--data", str(tmp_path), "set-password"]) == 0
    assert verify_password("newsecret", config.load(tmp_path).password_hash)
    assert not Sessions(tmp_path / "session.key").valid(token, time.time())  # the app's next start
    assert "restart" in capsys.readouterr().out.lower()


def test_still_root_after_the_matrix_starts_is_refused(tmp_path, monkeypatch):
    import os

    from dotstage.app import App

    monkeypatch.setattr(os, "geteuid", lambda: 0, raising=False)
    with pytest.raises(SystemExit, match="still running as root"):
        App(tmp_path, backend=None)  # web server and mods would run as root
    App(tmp_path, backend="preview")  # by hand: a warning only


def test_saving_a_scene_while_it_draws_keeps_color_placeholders():
    import sys
    import threading

    from dotstage.nodes import Context, Scene, from_dict

    scene = Scene(children=[from_dict({"type": "text", "text": "A", "color": "{global.c}"})])
    ctx = Context(data={"global.c": "#ff0000"})
    stop, lost = threading.Event(), []

    def draw():
        while not stop.is_set():
            scene.reset()
            scene.tick(0, ctx, (8, 8))

    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    t = threading.Thread(target=draw)
    t.start()
    try:
        for _ in range(3000):
            if scene.model_dump()["children"][0]["color"] != "{global.c}":
                lost.append(1)
    finally:
        stop.set()
        t.join()
        sys.setswitchinterval(old)
    assert not lost  # was: now and then saved as "#ff0000", the placeholder gone for good
