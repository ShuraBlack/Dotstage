"""SD card and RAM figures for the Assets and Mods pages."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any


def dir_bytes(path: Path) -> int:
    total = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass  # vanished while walking
    return total


def storage(data_dir: Path, assets_root: Path, kinds, mods) -> dict[str, Any]:
    """Disk of the data folder (the SD card on a Pi), what assets and mods take of it."""
    disk = shutil.disk_usage(data_dir)
    return {
        "total": disk.total, "used": disk.used, "free": disk.free,
        "assets": {kind: dir_bytes(assets_root / kind) for kind in kinds},
        "mod_data": dir_bytes(data_dir / "mod-data"),  # what mods keep, e.g. games and save games
        "mods": sorted(({"name": m.info.name, "bytes": dir_bytes(m.path), "builtin": not m.removable}
                        for m in mods), key=lambda m: -m["bytes"]),
    }


def _fields(path: Path) -> dict[str, str]:
    return dict(line.split(":", 1) for line in path.read_text().splitlines() if ":" in line)


def memory(proc: Path = Path("/proc")) -> dict[str, int | None]:
    """RAM of the Pi (total, available) and what Dotstage itself uses (process), in bytes; None where
    unknown (no /proc, e.g. on Windows)."""
    out: dict[str, int | None] = {"total": None, "available": None, "process": None}
    try:
        info = _fields(proc / "meminfo")
        out["total"] = int(info["MemTotal"].split()[0]) * 1024
        out["available"] = int(info["MemAvailable"].split()[0]) * 1024
        out["process"] = int(_fields(proc / "self" / "status")["VmRSS"].split()[0]) * 1024
    except (OSError, KeyError, ValueError):
        pass
    return out
