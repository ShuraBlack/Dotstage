"""Self-update from GitHub releases.

Runs as root in pyxel-update.service. The app (user "pyxel") never installs code itself: it drops
<data>/update-request ({"action": "check"|"apply"|"rollback"}), a systemd path unit starts the
updater, and the result lands in <data>/update-status.json. A daily timer runs the same service
without a request, which then follows settings.auto_update.

Repo and token come from root-owned files (install.state, /etc/pyxel/github-token), so the
pyxel user can't point the root updater at someone else's code.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from . import __version__, config

log = logging.getLogger(__name__)

PREFIX = Path("/opt/pyxel")
TOKEN_FILE = Path("/etc/pyxel/github-token")
REQUEST = "update-request"
STATUS = "update-status.json"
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


def parse_version(v: str) -> tuple[int, ...]:
    """'1.2.3' -> (1, 2, 3); dev builds like 'main-2026...' -> (0,) so any release is newer."""
    v = v.removeprefix("v")
    return tuple(int(p) for p in v.split(".")) if re.fullmatch(r"\d+(\.\d+)*", v) else (0,)


# --- GitHub -----------------------------------------------------------------------------
def _get(url: str, token: str, accept: str = "application/vnd.github+json") -> bytes:
    headers = {"Accept": accept, "User-Agent": f"Pyxel-Updater/{__version__}"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as resp:
        body = resp.read(MAX_DOWNLOAD + 1)
    if len(body) > MAX_DOWNLOAD:
        raise ValueError("download too large")
    return body


def latest_release(repo: str, token: str = "") -> dict[str, Any]:
    data = json.loads(_get(f"https://api.github.com/repos/{repo}/releases/latest", token))
    version = data["tag_name"].removeprefix("v")
    assets = {a["name"]: a["url"] for a in data.get("assets", [])}  # API urls work for private repos
    name = f"pyxel-{version}.tar.gz"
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
    tmp = data_dir / (STATUS + ".tmp")
    tmp.write_text(json.dumps(status, indent=2))
    os.chmod(tmp, 0o644)
    os.replace(tmp, data_dir / STATUS)


def request(data_dir: Path, action: str) -> None:
    """Called by the app (unprivileged)."""
    if action not in ("check", "apply", "rollback"):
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

    def current_version(self) -> str:
        return Path(self.current).name if self.current else __version__

    def check(self) -> dict[str, Any] | None:
        if not self.repo:
            raise ValueError("no repo in install.state (installed without install.sh?)")
        rel = latest_release(self.repo, self.token)
        available = parse_version(rel["version"]) > parse_version(self.current_version())
        _status(self.data_dir, state="idle", message="", current=self.current_version(),
                latest=rel["version"], available=available, notes=rel["notes"][:4000],
                checked_at=time.time())
        return rel if available else None

    def apply(self) -> bool:
        rel = self.check()
        if rel is None:
            return False
        _status(self.data_dir, state="installing", message=f"installing {rel['version']}")
        target = self.prefix / "releases" / rel["version"]
        with tempfile.TemporaryDirectory() as tmp:
            tarball = _get(rel["url"], self.token, "application/octet-stream")
            expected = _get(rel["sha_url"], self.token, "application/octet-stream").split()[0].decode()
            if hashlib.sha256(tarball).hexdigest() != expected:
                raise ValueError("checksum mismatch, update aborted")
            archive = Path(tmp) / "pyxel.tar.gz"
            archive.write_bytes(tarball)
            shutil.rmtree(target, ignore_errors=True)
            safe_extract(archive, target / "src")
        self.install_venv(target)
        self.switch(target)
        _status(self.data_dir, state="done", message=f"installed {rel['version']}", available=False,
                current=rel["version"])
        self.restart()
        return True

    def install_venv(self, target: Path) -> None:
        venv = target / "venv"
        # system Pillow (python3-pil): the rgbmatrix wheel was compiled against its Imaging.h
        subprocess.run(["python3", "-m", "venv", "--system-site-packages", str(venv)], check=True)
        wheels = sorted(str(p) for p in (self.prefix / "wheels").glob("rgbmatrix-*.whl"))
        subprocess.run([str(venv / "bin" / "pip"), "install", "-q", *wheels, str(target / "src")],
                       check=True)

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

    def rollback(self) -> None:
        previous = read_state(self.prefix).get("previous", "")
        if not previous or not Path(previous).is_dir():
            raise ValueError("no previous version to roll back to")
        self.switch(Path(previous))
        _status(self.data_dir, state="done", message=f"rolled back to {Path(previous).name}",
                current=Path(previous).name)
        self.restart()

    @staticmethod
    def restart() -> None:
        if shutil.which("systemctl"):
            subprocess.run(["systemctl", "restart", "--no-block", "pyxel.service"], check=False)

    def run(self) -> None:
        """Entry point of pyxel-update.service: a pending request, else the auto_update setting."""
        req_path = self.data_dir / REQUEST
        if req_path.exists():
            try:
                action = json.loads(req_path.read_text()).get("action")
            finally:
                req_path.unlink(missing_ok=True)
        else:
            action = {"check": "check", "install": "apply"}.get(config.load(self.data_dir).auto_update)
        if not action:
            return
        try:
            _status(self.data_dir, state="checking" if action == "check" else "installing", message="")
            getattr(self, action)()
            if action == "check":
                _status(self.data_dir, state="idle")
        except Exception as exc:
            log.exception("update %s failed", action)
            _status(self.data_dir, state="error", message=f"{type(exc).__name__}: {exc}")
            raise


def safe_extract(archive: Path, dest: Path) -> None:
    """Extract a release tarball, dropping its top folder; refuses links and paths outside dest."""
    dest.mkdir(parents=True)
    root = dest.resolve()
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            parts = Path(member.name).parts[1:]  # strip "pyxel-<version>/"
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
