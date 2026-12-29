"""Self-update from GitHub releases.

Runs as root in dotstage-update.service. The app (user "dotstage") never installs code itself: it drops
<data>/update-request ({"action": "check"|"apply"|"rollback"|"poweroff"}), a systemd path unit starts the
updater, and the result lands in <data>/update-status.json. A daily timer runs the same service
without a request, which then follows settings.auto_update.

Repo and token come from root-owned files (install.state, /etc/dotstage/github-token), so the
service user can't point the root updater at someone else's code.

Installs from before the rename (Pyxel, up to 0.8) still use /opt/pyxel, the user "pyxel" and the
pyxel*.service units until the first run of this updater moves them (install.sh --migrate).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import IO, Any

from . import __version__, config

log = logging.getLogger(__name__)

UNITS = Path("/etc/systemd/system")
OLD_PREFIX = Path("/opt/pyxel")


def needs_migration() -> bool:
    """Still laid out as Pyxel: /opt/pyxel is a real folder, or the old service unit is left over
    (a migration that stopped half-way). A link pyxel.service is the alias the migration leaves."""
    old_unit = UNITS / "pyxel.service"
    return (OLD_PREFIX.is_dir() and not OLD_PREFIX.is_symlink()) or (old_unit.is_file() and not old_unit.is_symlink())


def installed() -> bool:
    """The updater's systemd units are set up (install.sh does that)."""
    return any((UNITS / f"{n}-update.path").exists() for n in ("dotstage", "pyxel"))


PREFIX = OLD_PREFIX if OLD_PREFIX.is_dir() and not OLD_PREFIX.is_symlink() else Path("/opt/dotstage")
TOKEN_FILE = next((p for p in (Path("/etc/dotstage/github-token"), Path("/etc/pyxel/github-token")) if p.exists()),
                  Path("/etc/dotstage/github-token"))
REQUEST = "update-request"
ACTIONS = ("check", "apply", "rollback", "poweroff")  # what the app may request
STATUS = "update-status.json"
LOG = "update.log"  # console output of the last run, shown in the UI
MAX_LOG = 20_000
MAX_DOWNLOAD = 100 * 1024 * 1024


# --- install.state (key=value, written by install.sh and the updater) -----------------
def read_state(prefix: Path) -> dict[str, str]:
    path = prefix / "install.state"
    if not path.exists():
        return {}
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def write_state(prefix: Path, **values: str) -> None:
    state = {**read_state(prefix), **values}
    tmp = prefix / "install.state.tmp"
    tmp.write_text("".join(f"{k}={v}\n" for k, v in state.items()))
    os.replace(tmp, prefix / "install.state")


VERSION = re.compile(r"(\d+(?:\.\d+)*)(?:-([0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*))?")  # 1.2.3, 1.2.3-rc.1


def parse_version(v: str) -> tuple:
    """Sort key: 1.2.3-rc.1 < 1.2.3-rc.2 < 1.2.3 < 1.2.4; dev builds ('main-2026…', 'local-…') come
    before every release, so any release is newer."""
    m = VERSION.fullmatch(v.removeprefix("v"))
    if not m:
        return ((0,),)
    nums = tuple(int(p) for p in m[1].split("."))
    if not m[2]:
        return (nums, 1)
    return (nums, 0, tuple((int(p), "") if p.isdigit() else (-1, p) for p in m[2].split(".")))


# --- GitHub -----------------------------------------------------------------------------
def _get(url: str, token: str, accept: str = "application/vnd.github+json") -> bytes:
    headers = {"Accept": accept, "User-Agent": f"Dotstage-Updater/{__version__}"}
    req = urllib.request.Request(url, headers=headers)
    if token:  # not sent on to the storage host that GitHub redirects downloads to
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read(MAX_DOWNLOAD + 1)
    if len(body) > MAX_DOWNLOAD:
        raise ValueError("download too large")
    return body


def latest_release(repo: str, token: str = "", prereleases: bool = False) -> dict[str, Any]:
    if prereleases:  # GitHub's "latest" skips them: the highest version of the newest releases
        found = [r for r in json.loads(_get(f"https://api.github.com/repos/{repo}/releases?per_page=30", token))
                 if not r.get("draft")]
        if not found:
            raise ValueError(f"{repo} has no releases")
        data = max(found, key=lambda r: parse_version(r["tag_name"]))
    else:
        data = json.loads(_get(f"https://api.github.com/repos/{repo}/releases/latest", token))
    version = data["tag_name"].removeprefix("v")
    if not VERSION.fullmatch(version):  # it names a folder under /opt/dotstage/releases
        raise ValueError(f"release tag {data['tag_name']!r} is not a version")
    assets = {a["name"]: a["url"] for a in data.get("assets", [])}  # API urls work for private repos
    name = f"dotstage-{version}.tar.gz"
    if name not in assets or name + ".sha256" not in assets:
        raise ValueError(f"release {data['tag_name']} has no {name} (+ .sha256)")
    return {"version": version, "notes": data.get("body") or "", "url": assets[name],
            "sha_url": assets[name + ".sha256"]}


# --- status -----------------------------------------------------------------------------
def read_status(data_dir: Path) -> dict[str, Any]:
    path = data_dir / STATUS
    return json.loads(path.read_text()) if path.exists() else {}


def _status(data_dir: Path, **values: Any) -> None:
    status = {**read_status(data_dir), **values, "updated_at": time.time()}
    config.write_atomic(data_dir / STATUS, json.dumps(status, indent=2).encode(), 0o644)  # root, user's dir


def read_log(data_dir: Path) -> str:
    path = data_dir / LOG
    return path.read_text(errors="replace")[-MAX_LOG:] if path.exists() else ""


def request(data_dir: Path, action: str) -> None:
    """Called by the app (unprivileged)."""
    if action not in ACTIONS:
        raise ValueError(action)
    (data_dir / REQUEST).write_text(json.dumps({"action": action}))


# --- actions (root) ---------------------------------------------------------------------
class Updater:
    def __init__(self, data_dir: Path, prefix: Path = PREFIX):
        self.data_dir = data_dir
        self.prefix = prefix
        state = read_state(prefix)
        self.repo = state.get("repo", "")
        self.token = TOKEN_FILE.read_text().strip() if TOKEN_FILE.exists() else ""
        current = (prefix / "current")
        self.current = os.readlink(current) if current.is_symlink() else ""
        self.auto = False  # started by the daily timer, not by a request
        self.out: IO[str] = sys.stderr  # run() swaps in <data>/update.log

    def say(self, msg: str) -> None:
        self.out.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
        self.out.flush()

    def sh(self, *cmd: str, env: dict[str, str] | None = None) -> None:
        self.say("$ " + " ".join(cmd))
        subprocess.run(cmd, check=True, stdout=self.out, stderr=subprocess.STDOUT, env=env)

    def current_version(self) -> str:
        return Path(self.current).name if self.current else __version__

    def check(self) -> dict[str, Any] | None:
        if not self.repo:
            raise ValueError("no repo in install.state (installed without install.sh?)")
        pre = config.load(self.data_dir).update_prereleases
        self.say(f"checking {self.repo} for the latest release" + (" (pre-releases included)" if pre else ""))
        rel = latest_release(self.repo, self.token, pre)
        self.say(f"installed {self.current_version()}, latest {rel['version']}")
        available = parse_version(rel["version"]) > parse_version(self.current_version())
        _status(self.data_dir, message="", current=self.current_version(),
                latest=rel["version"], available=available, notes=rel["notes"][:4000],
                checked_at=time.time())
        return rel if available else None

    def apply(self) -> bool:
        rel = self.check()
        if rel and self.auto and rel["version"] == read_state(self.prefix).get("skip"):
            self.say(f"{rel['version']} was rolled back: only installed again by hand")
            rel = None
        if rel is None:
            _status(self.data_dir, state="idle")
            return False
        _status(self.data_dir, state="installing", message=f"installing {rel['version']}")
        target = self.prefix / "releases" / rel["version"]
        with tempfile.TemporaryDirectory() as tmp:
            self.say(f"downloading dotstage-{rel['version']}.tar.gz")
            tarball = _get(rel["url"], self.token, "application/octet-stream")
            expected = _get(rel["sha_url"], self.token, "application/octet-stream").split()[0].decode()
            if hashlib.sha256(tarball).hexdigest() != expected:
                raise ValueError("checksum mismatch, update aborted")
            self.say("checksum ok, extracting")
            archive = Path(tmp) / "dotstage.tar.gz"
            archive.write_bytes(tarball)
            if Path(read_state(self.prefix).get("previous", "")) == target:
                write_state(self.prefix, previous="")  # no rollback to a half-installed version if this fails
            shutil.rmtree(target, ignore_errors=True)
            safe_extract(archive, target / "src")
        self.install_venv(target)
        self.say(f"switching to {target}")
        self.switch(target)
        self.restart()  # before "done": the app keeps its update screen until it is stopped
        _status(self.data_dir, state="done", message=f"installed {rel['version']}", available=False,
                current=rel["version"])
        return True

    def install_venv(self, target: Path) -> None:
        venv = target / "venv"
        # system Pillow (python3-pil): the rgbmatrix wheel was compiled against its Imaging.h
        self.sh("python3", "-m", "venv", "--system-site-packages", str(venv))
        wheels = sorted(str(p) for p in (self.prefix / "wheels").glob("rgbmatrix-*.whl"))
        pip = (str(venv / "bin" / "pip"), "install", "--progress-bar", "off", *wheels, str(target / "src"))
        try:
            self.sh(*pip)
        except subprocess.CalledProcessError:
            # Raspberry Pi OS adds piwheels as an extra index in /etc/pip.conf, and it sometimes drops
            # connections; PyPI alone has wheels for everything we need
            self.say("pip failed, retrying with PyPI only (ignoring /etc/pip.conf)")
            self.sh(*pip, env={**os.environ, "PIP_CONFIG_FILE": os.devnull})

    def switch(self, target: Path) -> None:
        """Point current at target atomically; keep the old one as previous, drop the rest."""
        if self.current and Path(self.current) != target:
            write_state(self.prefix, previous=self.current)
        tmp = self.prefix / "current.new"
        tmp.unlink(missing_ok=True)
        os.symlink(target, tmp)
        os.replace(tmp, self.prefix / "current")
        keep = {target.resolve(), Path(read_state(self.prefix).get("previous", target)).resolve()}
        for old in (self.prefix / "releases").iterdir():
            if old.resolve() not in keep:
                shutil.rmtree(old, ignore_errors=True)
        self.current = str(target)
        self.refresh_units(target)  # the caller restarts Dotstage

    def rollback(self) -> None:
        previous = read_state(self.prefix).get("previous", "")
        if not previous or not Path(previous).is_dir():
            raise ValueError("no previous version to roll back to")
        self.say(f"rolling back to {previous}")
        write_state(self.prefix, skip=self.current_version())  # the daily run must not bring it back
        self.switch(Path(previous))
        self.restart()
        _status(self.data_dir, state="done", message=f"rolled back to {Path(previous).name}",
                current=Path(previous).name)

    def restart(self) -> None:
        unit = "dotstage.service" if (UNITS / "dotstage.service").exists() else "pyxel.service"
        self.say(f"restarting {unit}")
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "restart", "--no-block", unit], check=False)

    def refresh_units(self, release: Path) -> set[str]:
        """Install that release's systemd units where they differ from the installed ones (only the
        installer writes units, so fixes in them would otherwise never reach existing installs)."""
        changed = set()
        for name in ("dotstage.service", "dotstage-update.service", "dotstage-update.path", "dotstage-update.timer"):
            new, unit = release / "src" / "packaging" / name, UNITS / name
            if not new.is_file() or not unit.is_file() or unit.is_symlink() or unit.read_bytes() == new.read_bytes():
                continue
            self.say(f"installing the new {name}")
            shutil.copyfile(new, unit)
            changed.add(name)
        if changed and shutil.which("systemctl"):
            subprocess.run(["systemctl", "daemon-reload"], check=False)
            for name in sorted(changed & {"dotstage-update.path", "dotstage-update.timer"}):
                subprocess.run(["systemctl", "restart", name], check=False)  # they keep the old rules otherwise
        return changed

    def migrate(self) -> None:
        """Rename an install from before the rename; the script of this release starts the service."""
        _status(self.data_dir, state="installing", message="renaming Pyxel to Dotstage")
        self.sh("bash", str(Path(sys.prefix).parent / "src" / "scripts" / "install.sh"), "--migrate")
        _status(self.data_dir, state="done", message="renamed to Dotstage")

    def run(self) -> None:
        """Entry point of the update service: a pending request, else the auto_update setting. An install
        from before the rename is migrated first, instead of the request."""
        req_path = self.data_dir / REQUEST
        if req_path.exists():
            try:
                action = json.loads(req_path.read_text()).get("action")
            finally:
                req_path.unlink(missing_ok=True)
        else:
            self.auto = True
            action = {"check": "check", "install": "apply"}.get(config.load(self.data_dir).auto_update)
        if needs_migration():
            action = "migrate"
        else:
            if "dotstage.service" in self.refresh_units(Path(sys.prefix).parent):
                self.restart()  # the new unit takes effect now, not at the next reboot
            if action not in ACTIONS:  # the request file belongs to the service user: never call anything else
                return
        if action == "poweroff":  # System -> Shut down: stops every service cleanly, then powers off
            subprocess.run(["systemctl", "--no-block", "poweroff"], check=False)
            return
        # root writes into the service user's dir: never follow a planted symlink
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.data_dir / LOG, flags, 0o644)
        with os.fdopen(fd, "w", buffering=1) as self.out:
            try:
                if action != "migrate":  # "installing" shows the update screen: apply() sets it once there is one
                    _status(self.data_dir, state="installing" if action == "rollback" else "checking", message="")
                getattr(self, action)()
                if action == "check":
                    _status(self.data_dir, state="idle")
                self.say("done")
            except Exception as exc:
                log.exception("update %s failed", action)
                self.say(f"error: {type(exc).__name__}: {exc}")
                _status(self.data_dir, state="error", message=f"{type(exc).__name__}: {exc}")
                raise
            finally:
                self.out = sys.stderr


def safe_extract(archive: Path, dest: Path) -> None:
    """Extract a release tarball, dropping its top folder; refuses links and paths outside dest."""
    dest.mkdir(parents=True)
    root = dest.resolve()
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            parts = Path(member.name).parts[1:]  # strip "dotstage-<version>/"
            if not parts:
                continue
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"unsupported entry in archive: {member.name}")
            out = (dest.joinpath(*parts)).resolve()
            if not out.is_relative_to(root):
                raise ValueError(f"unsafe path in archive: {member.name}")
            if member.isdir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
