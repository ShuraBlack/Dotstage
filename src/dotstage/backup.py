"""Automatic backups (System -> Export & import): the export ZIP (see transfer.py) daily or weekly
into <data>/backups, the newest settings.backup_keep are kept. With backup_url set, each backup is
also uploaded to that WebDAV folder (Nextcloud, Synology, Hetzner Storage Box …) and the ones
deleted here are deleted there too. Restoring = download one and Import it.
"""

from __future__ import annotations

import base64
import logging
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from . import transfer
from .assets import KINDS

if TYPE_CHECKING:
    from .app import App
    from .config import Settings

log = logging.getLogger(__name__)
INTERVAL = {"daily": 24 * 3600, "weekly": 7 * 24 * 3600}
NAME = re.compile(r"^dotstage-\d{4}-\d{2}-\d{2}-\d{6}\.zip$")


def folder(data_dir: Path) -> Path:
    return data_dir / "backups"


def files(data_dir: Path) -> list[Path]:
    """Oldest first (the names sort by time)."""
    d = folder(data_dir)
    return sorted(p for p in d.iterdir() if NAME.match(p.name)) if d.is_dir() else []


def due(settings: Settings, data_dir: Path, now: float) -> bool:
    if settings.backup not in INTERVAL:
        return False
    backups = files(data_dir)
    return not backups or now - backups[-1].stat().st_mtime >= INTERVAL[settings.backup] - 300  # 5 min slack


def _dav(settings: Settings, method: str, name: str, path: Path | None = None) -> None:
    url = settings.backup_url.rstrip("/") + "/" + urllib.parse.quote(name)
    req = urllib.request.Request(url, method=method)
    if settings.backup_user:
        auth = f"{settings.backup_user}:{settings.backup_password}".encode()
        req.add_header("Authorization", "Basic " + base64.b64encode(auth).decode())
    if path is None:
        with urllib.request.urlopen(req, timeout=60):
            return
    with path.open("rb") as fh:  # streamed: backups with videos can be hundreds of MB
        req.data = fh
        req.add_header("Content-Length", str(path.stat().st_size))
        req.add_header("Content-Type", "application/zip")
        with urllib.request.urlopen(req, timeout=300):
            pass


def _check_room(app: App) -> None:
    """A backup that fills the card would also stop settings and scenes from being saved."""
    folders = [app.assets.root / kind for kind in KINDS]
    if app.settings.backup_extras:
        folders += [app.data_dir / "mod-data", *(m.path for m in app.mods.mods.values() if m.removable)]
    need = sum(p.stat().st_size for d in folders if d.is_dir() for p in d.rglob("*") if p.is_file())
    if shutil.disk_usage(app.data_dir).free - need < transfer.MIN_FREE:
        raise OSError(f"not enough free space for a backup ({need // 2**20} MB): keep fewer backups or delete files")


def make(app: App) -> str:
    """Write a backup now, delete the old ones and upload; returns the upload error ("" = none).
    Errors writing the backup itself are raised."""
    s = app.settings
    _check_room(app)
    folder(app.data_dir).mkdir(parents=True, exist_ok=True)
    path = folder(app.data_dir) / f"dotstage-{time.strftime('%Y-%m-%d-%H%M%S')}.zip"
    tmp = path.with_suffix(".tmp")
    try:
        transfer.export_zip(app, tmp, s.backup_keys, s.backup_extras)
        os.chmod(tmp, 0o600)  # may hold API keys
        with tmp.open("rb+") as fh:
            os.fsync(fh.fileno())  # on the card before older backups go
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    old = files(app.data_dir)[:-s.backup_keep]
    for p in old:
        p.unlink(missing_ok=True)
    log.info("backup %s written", path.name)
    if not s.backup_url:
        return ""
    try:
        _dav(s, "PUT", path.name, path)
        for p in old:
            try:
                _dav(s, "DELETE", p.name)
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
    except Exception as exc:  # noqa: BLE001 - the local backup is there; show why the upload failed
        log.warning("backup upload failed: %s", exc)
        return f"Upload failed: {exc}"
    return ""
