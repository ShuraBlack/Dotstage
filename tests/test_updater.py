import asyncio
import hashlib
import io
import json
import os
import tarfile
import time

import pytest

from dotstage import updater
from dotstage.updater import Updater, parse_version, safe_extract


def tarball(entries: dict[str, bytes], symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if symlink:
            info = tarfile.TarInfo(symlink)
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
    return buf.getvalue()


def test_parse_version():
    assert parse_version("v1.10.0") > parse_version("1.9.9")
    assert parse_version("0.1.0") > parse_version("main-202612041200") == parse_version("local-abc")
    order = ["0.0.1", "1.0.0-beta", "1.0.0-rc.1", "1.0.0-rc.2", "1.0.0-rc.10", "1.0.0", "1.0.1-rc.1", "1.0.1"]
    assert sorted(["1.0.1", "1.0.0-rc.10", "1.0.0", "0.0.1", "1.0.0-rc.2", "1.0.1-rc.1", "1.0.0-beta", "1.0.0-rc.1"],
                  key=parse_version) == order


def test_pre_releases_only_when_asked_for(tmp_path, monkeypatch):
    import json

    releases = [{"tag_name": tag, "draft": tag == "v2.0.0", "body": "",
                 "assets": [{"name": f"dotstage-{tag[1:]}.tar.gz{ext}", "url": tag + ext} for ext in ("", ".sha256")]}
                for tag in ("v2.0.0", "v1.1.0-rc.2", "v1.1.0-rc.1", "v1.0.0")]
    urls = []

    def get(url, token, accept=""):
        urls.append(url)
        return json.dumps(releases[3] if url.endswith("/latest") else releases).encode()

    monkeypatch.setattr(updater, "_get", get)
    assert updater.latest_release("me/d")["version"] == "1.0.0"
    assert updater.latest_release("me/d", "", True)["version"] == "1.1.0-rc.2"  # never the draft
    assert urls[0].endswith("/releases/latest") and "/releases?" in urls[1]

    releases[1]["tag_name"] = "v9.0.0-../../../etc"  # not a version: sorts last, never picked
    assert updater.latest_release("me/d", "", True)["version"] == "1.1.0-rc.1"
    releases[3]["tag_name"] = "v../../etc"
    with pytest.raises(ValueError):  # the version names a folder under /opt/dotstage/releases
        updater.latest_release("me/d")

    asked = []
    monkeypatch.setattr(updater, "latest_release", lambda repo, token, pre: asked.append(pre) or {"version": "0.1.0", "notes": ""})
    updater.write_state(tmp_path, repo="me/d")
    Updater(tmp_path, tmp_path).check()
    (tmp_path / "settings.json").write_text('{"update_prereleases": true}')
    Updater(tmp_path, tmp_path).check()
    assert asked == [False, True]


def test_safe_extract(tmp_path):
    good = tmp_path / "good.tar.gz"
    good.write_bytes(tarball({"pyxel-1.0/pyproject.toml": b"x", "pyxel-1.0/src/a.py": b"y"}))
    safe_extract(good, tmp_path / "out")
    assert (tmp_path / "out" / "src" / "a.py").read_bytes() == b"y"
    for i, bad in enumerate([tarball({"pyxel-1.0/../../evil": b"x"}),
                             tarball({}, symlink="pyxel-1.0/link")]):
        path = tmp_path / f"bad{i}.tar.gz"
        path.write_bytes(bad)
        with pytest.raises(ValueError):
            safe_extract(path, tmp_path / f"bad_out{i}")
    assert not (tmp_path / "evil").exists()


def can_symlink(tmp_path):
    try:
        os.symlink(tmp_path, tmp_path / "probe")
        return True
    except OSError:
        return False


def test_apply_and_rollback(tmp_path, monkeypatch):
    if not can_symlink(tmp_path):
        pytest.skip("symlinks need developer mode on Windows")
    prefix, data = tmp_path / "opt", tmp_path / "data"
    (prefix / "releases" / "0.1.0").mkdir(parents=True)
    data.mkdir()
    os.symlink(prefix / "releases" / "0.1.0", prefix / "current")
    updater.write_state(prefix, repo="me/pyxel")
    archive = tarball({"pyxel-0.2.0/pyproject.toml": b"x"})
    files = {"T": archive, "S": f"{hashlib.sha256(archive).hexdigest()}  f\n".encode()}
    monkeypatch.setattr(updater, "latest_release", lambda repo, token, pre: {
        "version": "0.2.0", "notes": "n", "url": "T", "sha_url": "S"})
    monkeypatch.setattr(updater, "_get", lambda url, token, accept="": files[url])
    monkeypatch.setattr(Updater, "install_venv", lambda self, target: None)
    monkeypatch.setattr(Updater, "restart", lambda self: None)

    updater.request(data, "apply")
    Updater(data, prefix).run()
    assert os.readlink(prefix / "current").endswith("0.2.0")
    assert not (data / updater.REQUEST).exists()
    assert updater.read_status(data)["state"] == "done"
    assert "downloading dotstage-0.2.0.tar.gz" in updater.read_log(data)

    updater.request(data, "rollback")
    Updater(data, prefix).run()
    assert os.readlink(prefix / "current").endswith("0.1.0")

    files["S"] = b"0" * 64  # tampered download
    updater.request(data, "apply")
    with pytest.raises(ValueError):
        Updater(data, prefix).run()
    assert updater.read_status(data)["state"] == "error"
    assert os.readlink(prefix / "current").endswith("0.1.0")


def test_request_validation(tmp_path):
    with pytest.raises(ValueError):
        updater.request(tmp_path, "rm -rf")
    updater.request(tmp_path, "check")
    assert json.loads((tmp_path / updater.REQUEST).read_text()) == {"action": "check"}


def test_poweroff_request_and_only_known_actions_run(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "needs_migration", lambda: False)
    monkeypatch.setattr(updater.subprocess, "run", lambda cmd, check: calls.append(cmd))
    updater.request(tmp_path, "poweroff")
    Updater(tmp_path, tmp_path / "opt").run()
    assert calls == [["systemctl", "--no-block", "poweroff"]] and not (tmp_path / updater.REQUEST).exists()
    (tmp_path / updater.REQUEST).write_text(json.dumps({"action": "install_venv"}))  # written by the service user
    monkeypatch.setattr(Updater, "install_venv", lambda self, *a: pytest.fail("not an action"))
    Updater(tmp_path, tmp_path / "opt").run()


def test_pip_is_retried_without_pip_conf(tmp_path, monkeypatch):
    envs = []

    def run(cmd, check, stdout, stderr, env=None):
        envs.append(env)
        if len(envs) == 2:  # 1: python3 -m venv, 2: pip install fails (e.g. piwheels drops the connection)
            raise updater.subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(updater.subprocess, "run", run)
    Updater(tmp_path, tmp_path / "opt").install_venv(tmp_path / "rel")
    assert len(envs) == 3 and envs[1] is None and envs[2]["PIP_CONFIG_FILE"] == os.devnull


def test_install_from_before_the_rename_is_migrated_first(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "needs_migration", lambda: True)
    monkeypatch.setattr(Updater, "sh", lambda self, *cmd, env=None: calls.append(cmd))
    monkeypatch.setattr(Updater, "apply", lambda self: pytest.fail("migrate instead of the request"))
    updater.request(tmp_path, "apply")
    Updater(tmp_path, tmp_path / "opt").run()
    (cmd,) = calls
    assert cmd[0] == "bash" and cmd[1].endswith("install.sh") and cmd[2] == "--migrate"
    assert updater.read_status(tmp_path)["state"] == "done"
    assert not (tmp_path / updater.REQUEST).exists()


def test_alias_unit_left_by_the_migration_is_not_an_old_install(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "OLD_PREFIX", tmp_path / "opt-pyxel")  # absent: /opt already moved
    monkeypatch.setattr(updater, "UNITS", tmp_path)
    (tmp_path / "dotstage.service").write_text("[Unit]\n")
    assert not updater.needs_migration()
    if can_symlink(tmp_path):
        os.symlink(tmp_path / "dotstage.service", tmp_path / "pyxel.service")
        assert not updater.needs_migration()  # the alias for 0.8.x after a rollback
        os.unlink(tmp_path / "pyxel.service")
    (tmp_path / "pyxel.service").write_text("[Unit]\n")
    assert updater.needs_migration()  # a real old unit: a migration that stopped half-way


def test_status_written_as_root_never_follows_a_planted_link(tmp_path):
    victim = tmp_path / "passwd"
    victim.write_text("root:x:0:0")
    try:
        (tmp_path / (updater.STATUS + ".tmp")).symlink_to(victim)
    except OSError:
        pytest.skip("no symlinks here (Windows without developer mode)")
    updater._status(tmp_path, state="idle")
    assert victim.read_text() == "root:x:0:0" and updater.read_status(tmp_path)["state"] == "idle"


def test_service_does_not_import_from_the_data_folder():
    from pathlib import Path

    unit = (Path(__file__).parent.parent / "packaging" / "dotstage.service").read_text()
    assert "WorkingDirectory=/\n" in unit and "PYTHONSAFEPATH=1" in unit


def test_service_is_hardened_without_breaking_the_matrix():
    from pathlib import Path

    unit = (Path(__file__).parent.parent / "packaging" / "dotstage.service").read_text()
    keys = dict(line.split("=", 1) for line in unit.splitlines() if "=" in line and not line.startswith("#"))
    for key in ("NoNewPrivileges", "PrivateTmp", "ProtectHome", "ProtectKernelModules", "RestrictNamespaces",
                "RestrictSUIDSGID", "ProtectHostname"):
        assert keys.get(key) == "yes", key
    assert keys["NotifyAccess"] == "main"  # the app switches the watchdog on itself, so a rollback is safe
    assert "WatchdogSec" not in keys
    assert keys["ProtectSystem"] == "strict"
    assert keys["SystemCallArchitectures"] == "native"
    assert keys["ProtectProc"] == "invisible"  # /proc/stat and /proc/uptime stay readable
    # @system-service keeps real-time scheduling and setuid (the drop to the service user)
    assert keys["SystemCallFilter"] == "@system-service"
    assert keys["SystemCallErrorNumber"] == "EPERM"  # an unexpected call fails instead of killing the matrix
    # D-Bus (Wi-Fi), HTTP, interface addresses; no raw/packet sockets
    assert set(keys["RestrictAddressFamilies"].split()) == {"AF_UNIX", "AF_INET", "AF_INET6", "AF_NETLINK"}
    data = keys["ExecStart"].split("--data ")[1].split()[0]
    assert data in keys["ReadWritePaths"].split()  # the only place it writes to
    # the matrix needs /dev/mem, /dev/gpiomem, real-time threads and /proc/sys writes
    for key in ("PrivateDevices", "DeviceAllow", "DevicePolicy", "ProtectClock", "RestrictRealtime",
                "ProtectKernelTunables", "MemoryDenyWriteExecute", "CapabilityBoundingSet", "User"):
        assert key not in keys, key


def test_a_changed_service_unit_reaches_existing_installs(tmp_path, monkeypatch):
    release = tmp_path / "releases" / "1.0"
    (release / "src" / "packaging").mkdir(parents=True)
    (release / "src" / "packaging" / "dotstage.service").write_text("new")
    units = tmp_path / "units"
    units.mkdir()
    (units / "dotstage.service").write_text("old")
    calls = []
    monkeypatch.setattr(updater.sys, "prefix", str(release / "venv"))
    monkeypatch.setattr(updater, "UNITS", units)
    monkeypatch.setattr(updater, "needs_migration", lambda: False)
    monkeypatch.setattr(updater.shutil, "which", lambda cmd: cmd)
    monkeypatch.setattr(updater.subprocess, "run", lambda cmd, check: calls.append(cmd))
    data = tmp_path / "data"
    updater.config.save(data, updater.config.Settings(auto_update="off"))
    Updater(data, tmp_path / "opt").run()  # the daily timer: no request, auto_update off
    assert (units / "dotstage.service").read_text() == "new"
    assert calls == [["systemctl", "daemon-reload"], ["systemctl", "restart", "--no-block", "dotstage.service"]]
    Updater(data, tmp_path / "opt").run()
    assert len(calls) == 2  # unchanged: nothing to do

    (release / "src" / "packaging" / "dotstage-update.timer").write_text("new")
    (release / "src" / "packaging" / "dotstage-update.path").write_text("new")
    (units / "dotstage-update.timer").write_text("old")  # .path is not installed: stays that way
    calls.clear()
    Updater(data, tmp_path / "opt").run()
    assert (units / "dotstage-update.timer").read_text() == "new" and not (units / "dotstage-update.path").exists()
    assert calls == [["systemctl", "daemon-reload"], ["systemctl", "restart", "dotstage-update.timer"]]  # not Dotstage


def test_an_update_installs_the_units_of_the_new_release(tmp_path, monkeypatch):
    prefix, units = tmp_path / "opt", tmp_path / "units"
    target = prefix / "releases" / "2.0"
    (target / "src" / "packaging").mkdir(parents=True)
    (target / "src" / "packaging" / "dotstage-update.service").write_text("new")
    units.mkdir()
    (units / "dotstage-update.service").write_text("old")
    monkeypatch.setattr(updater, "UNITS", units)
    monkeypatch.setattr(updater.shutil, "which", lambda cmd: None)
    monkeypatch.setattr(updater.os, "symlink", lambda src, dst: dst.touch())  # Windows needs rights for links
    Updater(tmp_path / "data", prefix).switch(target)
    assert (units / "dotstage-update.service").read_text() == "new"


def fake_release(monkeypatch, version="0.2.0"):
    archive = tarball({f"dotstage-{version}/pyproject.toml": b"x"})
    files = {"T": archive, "S": hashlib.sha256(archive).hexdigest().encode()}
    monkeypatch.setattr(updater, "needs_migration", lambda: False)
    monkeypatch.setattr(updater, "latest_release", lambda repo, token, pre: {
        "version": version, "notes": "", "url": "T", "sha_url": "S"})
    monkeypatch.setattr(updater, "_get", lambda url, token, accept="": files[url])
    monkeypatch.setattr(Updater, "restart", lambda self: None)


def test_no_rollback_to_a_version_whose_reinstall_failed(tmp_path, monkeypatch):
    fake_release(monkeypatch)
    old = tmp_path / "releases" / "0.2.0"  # rolled back from it
    old.mkdir(parents=True)
    updater.write_state(tmp_path, repo="me/d", previous=str(old))

    def offline(self, target):
        raise updater.subprocess.CalledProcessError(1, "pip")

    monkeypatch.setattr(Updater, "install_venv", offline)
    monkeypatch.setattr(Updater, "current_version", lambda self: "0.1.0")
    monkeypatch.setattr(Updater, "switch", lambda self, target: pytest.fail("switched to a broken version"))
    with pytest.raises(updater.subprocess.CalledProcessError):
        Updater(tmp_path, tmp_path).apply()
    with pytest.raises(ValueError, match="no previous version"):
        Updater(tmp_path, tmp_path).rollback()


def test_the_daily_run_does_not_undo_a_rollback(tmp_path, monkeypatch):
    fake_release(monkeypatch)
    previous = tmp_path / "releases" / "0.1.0"
    previous.mkdir(parents=True)
    updater.write_state(tmp_path, repo="me/d", previous=str(previous))
    installed, version = [], ["0.2.0"]
    monkeypatch.setattr(Updater, "current_version", lambda self: version[0])
    monkeypatch.setattr(Updater, "switch", lambda self, target: installed.append(target.name))
    monkeypatch.setattr(Updater, "install_venv", lambda self, target: None)
    updater.config.save(tmp_path, updater.config.Settings(auto_update="install"))

    updater.request(tmp_path, "rollback")
    Updater(tmp_path, tmp_path).run()
    version[0] = "0.1.0"
    Updater(tmp_path, tmp_path).run()  # the timer: no request
    assert installed == ["0.1.0"] and updater.read_status(tmp_path)["state"] == "idle"
    updater.request(tmp_path, "apply")  # by hand it still works
    Updater(tmp_path, tmp_path).run()
    assert installed == ["0.1.0", "0.2.0"]


def test_the_token_is_not_sent_on_to_the_download_host(monkeypatch):
    import http.server
    import threading

    seen = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen[self.path] = self.headers.get("Authorization")
            self.send_response(302 if self.path == "/asset" else 200)
            if self.path == "/asset":
                self.send_header("Location", f"http://localhost:{self.server.server_port}/storage")
            self.end_headers()
            self.wfile.write(b"x")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert updater._get(f"http://127.0.0.1:{server.server_port}/asset", "s3cret") == b"x"
    finally:
        server.shutdown()
        server.server_close()
    assert seen == {"/asset": "Bearer s3cret", "/storage": None}


def test_no_update_screen_while_only_checking(tmp_path, monkeypatch):
    fake_release(monkeypatch, "0.1.0")
    monkeypatch.setattr(Updater, "current_version", lambda self: "0.1.0")
    updater.write_state(tmp_path, repo="me/d")
    states = []
    real = updater._status
    monkeypatch.setattr(updater, "_status", lambda d, **v: (states.append(v.get("state")), real(d, **v)))
    updater.request(tmp_path, "apply")
    Updater(tmp_path, tmp_path).run()
    assert "installing" not in states and states[-1] == "idle"


def test_update_screen_while_installing(app, monkeypatch):
    """The matrix plays the "update" screen during an install and goes back to the scenes after it."""
    status = {"state": "installing", "updated_at": time.time()}
    monkeypatch.setattr(updater, "read_status", lambda _: status)
    shown = []
    app.display.show = shown.append

    async def run():
        task = asyncio.create_task(app._update_screen())

        async def wait_for(done):  # the first picture takes its time on a busy computer
            deadline = time.monotonic() + 10
            while not done() and time.monotonic() < deadline:
                await asyncio.sleep(0.02)
            assert done()

        await wait_for(lambda: app.engine.hold and shown and shown[-1].getbbox())
        status["state"] = "idle"
        await wait_for(lambda: not app.engine.hold)
        task.cancel()

    asyncio.run(run())
