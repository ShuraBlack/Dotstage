"""SD card figures for the Assets and Mods pages; RAM, CPU, Python and the recent log for the System page."""

from __future__ import annotations

import gc
import logging
import os
import platform
import shutil
import socket
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

STARTED = time.monotonic()


def sd_notify(message: str) -> None:
    """Send a status message to systemd (see man sd_notify); nothing happens when it didn't start us."""
    path = os.environ.get("NOTIFY_SOCKET")
    if not path:
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message.encode(), "\0" + path[1:] if path.startswith("@") else path)
    except OSError as exc:
        logging.getLogger(__name__).warning("cannot reach systemd: %s", exc)


class LogBuffer(logging.Handler):
    """The last log lines in RAM for the web UI; gone after a restart (the journal keeps them)."""

    def __init__(self, size: int = 1000) -> None:
        super().__init__()
        self.lines: deque[dict[str, Any]] = deque(maxlen=size)
        self.seq = 0

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = self.format(record)[:4000]  # an error text from outside can be huge; 1000 of them stay small
        except Exception:  # noqa: BLE001 - logging must never raise
            self.handleError(record)
            return
        self.seq += 1  # under self.lock: Handler.handle holds it
        self.lines.append({"n": self.seq, "time": record.created, "level": record.levelname,
                           "name": record.name, "text": text})

    def since(self, n: int) -> list[dict[str, Any]]:
        with self.lock:
            if n > self.seq:  # restarted since the browser last asked: it gets all from the new start
                n = 0
            return [line for line in self.lines if line["n"] > n]


LOGS = LogBuffer()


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


def python() -> dict[str, Any]:
    """The interpreter and how it behaves right now; works on every system."""
    stats = gc.get_stats()  # one entry per generation, youngest first
    return {
        "version": platform.python_version(), "implementation": platform.python_implementation(),
        "platform": platform.platform(), "machine": platform.machine(), "executable": sys.executable,
        "uptime": time.monotonic() - STARTED,
        "cpu_seconds": time.process_time(),  # all threads together
        "threads": sorted(th.name for th in threading.enumerate()),
        "gc": {"enabled": gc.isenabled(), "runs": [s["collections"] for s in stats],
               "collected": sum(s["collected"] for s in stats),
               "uncollectable": sum(s["uncollectable"] for s in stats)},
    }


def core_jiffies(proc: Path = Path("/proc")) -> list[tuple[int, int]]:
    """(busy, total) jiffies per CPU core from /proc/stat; [] where unknown."""
    from .services.builtin import _cpu_times  # the same sum as the system service's "cpu"

    try:
        lines = (proc / "stat").read_text().splitlines()
    except OSError:
        return []
    return [_cpu_times(line) for line in lines if line.startswith("cpu") and line[3:4].isdigit()]


def core_load(before: list[tuple[int, int]], now: list[tuple[int, int]]) -> list[float]:
    """% busy per core between two core_jiffies() readings."""
    return [round(100 * (b - b0) / (t - t0), 1) if t > t0 else 0.0
            for (b, t), (b0, t0) in zip(now, before, strict=True)]


def cpu_temp(sys: Path = Path("/sys")) -> float | None:
    """°C of the SoC; the Pi has one sensor for all cores."""
    try:
        return int((sys / "class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        return None


def undervoltage(sys: Path = Path("/sys")) -> bool | None:
    """Did the Pi's own 5 V supply drop too low in the last 2 s (as often as the kernel driver asks the
    firmware)? None where unknown."""
    for name in (sys / "class/hwmon").glob("hwmon*/name"):
        try:
            if name.read_text().strip() == "rpi_volt":
                return (name.parent / "in0_lcrit_alarm").read_text().strip() == "1"
        except OSError:
            pass  # another sensor, or the driver was just unloaded
    return None


def isolated_cores(sys: Path = Path("/sys")) -> list[int]:
    """Cores kept free of other processes with isolcpus (the installer reserves core 3 for the
    matrix refresh), e.g. "3" or "2-3"."""
    try:
        text = (sys / "devices/system/cpu/isolated").read_text().strip()
    except OSError:
        return []
    cores: list[int] = []
    for part in filter(None, text.split(",")):
        lo, _, hi = part.partition("-")
        cores += range(int(lo), int(hi or lo) + 1)
    return cores
