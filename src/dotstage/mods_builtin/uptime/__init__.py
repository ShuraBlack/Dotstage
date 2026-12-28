"""Uptime: is a list of servers reachable? An http(s) URL is up when it answers with a status
below 400, host:port when a TCP connection opens. No ICMP ping (needs root).

Data: up, down (counts), all_up, down_names ("nas, router"), status ("OK" or "2 DOWN"), color
(green/red) and _checks (list of {name, up, ms, color}, down ones first, else in the configured
order).
"""

from __future__ import annotations

import asyncio
import http.client
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, ClassVar
from urllib.parse import urlsplit

from pydantic import Field, field_validator

from dotstage import __version__
from dotstage.services.base import _UNVERIFIED

URL = re.compile(r"https?://\S+", re.IGNORECASE)  # urllib would also open file:// paths
HOST_PORT = re.compile(r"(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+):([0-9]{1,5})")
TIMEOUT = 5
GREEN, RED = "#3ddc97", "#ff4d4d"
# own threads: in the shared pool a check could wait behind slow services, and its timeout (DOWN)
# would run while it waits. shortcut: beyond 32 web targets checks queue again, raise it then.
_POOL = ThreadPoolExecutor(32, thread_name_prefix="uptime")


def _http_up(url: str, verify: bool = True) -> bool:
    req = urllib.request.Request(url, headers={"User-Agent": f"Dotstage/{__version__}"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=None if verify else _UNVERIFIED) as resp:  # HTTPError for >= 400
        return resp.status < 400  # the body is never read


async def check(target: str, timeout: float = TIMEOUT, verify: bool = True) -> tuple[bool, int]:
    """One target -> (up, milliseconds)."""
    start = time.perf_counter()
    try:
        if URL.fullmatch(target):
            up = await asyncio.wait_for(
                asyncio.get_running_loop().run_in_executor(_POOL, _http_up, target, verify), timeout + 1)
        else:
            host, port = HOST_PORT.fullmatch(target).groups()
            _, writer = await asyncio.wait_for(asyncio.open_connection(host.strip("[]"), int(port)), timeout)
            writer.close()
            up = True
    # HTTPError (>= 400), refused, DNS, TLS, timeout, garbled answer
    except (OSError, TimeoutError, ValueError, http.client.HTTPException):
        up = False
    return up, round((time.perf_counter() - start) * 1000)


def name_of(target: str) -> str:
    """'https://nas.local:5001/status/' -> 'nas.local:5001/status'."""
    if URL.fullmatch(target):
        parts = urlsplit(target)
        return (parts.netloc + parts.path).rstrip("/")
    return target


def summarize(checks: list[dict[str, Any]]) -> dict[str, Any]:
    down = [c["name"] for c in checks if not c["up"]]
    return {"up": len(checks) - len(down), "down": len(down), "all_up": not down,
            "down_names": ", ".join(down), "status": f"{len(down)} DOWN" if down else "OK",
            "color": RED if down else GREEN,
            "_checks": sorted(checks, key=lambda c: c["up"])}  # down ones first


def setup(api) -> None:
    @api.register_service("uptime")
    class UptimeService(api.Service):
        """Reachability of servers: up, down, all_up, down_names, status, color, _checks."""

        help: ClassVar = {
            "en": 'Checks whether your servers are reachable. Under **Checks**, enter one target '
              'per row, optionally with a name:\n\n- a web address such as `https://nas.local:5001`: '
              'up when it answers with a status below 400 (redirects are followed; for a self-signed certificate switch **Verify TLS** off),\n- or '
              '`host:port` such as `192.168.1.1:53` or `router.local:22`: up when a TCP '
              'connection opens.\n\nPing (ICMP) is not supported. Each check waits at most 5 '
              'seconds.\n\nValues: `{uptime.up}`, `{uptime.down}`, `{uptime.all_up}`, '
              '`{uptime.down_names}`, `{uptime.status}` (OK or 2 DOWN), `{uptime.color}` and the list `uptime._checks` (fields '
              '`name`, `up`, `ms`, `color`). Give the service the ID `uptime` to use the template '
              '**Server status**; a playlist condition `uptime.down` **is set** shows it only on trouble.',
            "de": 'Prüft, ob deine Server erreichbar sind. Unter **Prüfungen** ein Ziel pro Zeile '
              'eintragen, optional mit Namen:\n\n- eine Webadresse wie `https://nas.local:5001`: '
              'erreichbar, wenn sie mit einem Status unter 400 antwortet (Weiterleitungen werden '
              'verfolgt; bei einem selbst signierten Zertifikat **TLS prüfen** ausschalten),\n- oder `host:port` wie `192.168.1.1:53` oder `router.local:22`: '
              'erreichbar, wenn sich eine TCP-Verbindung öffnet.\n\nPing (ICMP) geht nicht. Jede '
              'Prüfung wartet höchstens 5 Sekunden.\n\nWerte: `{uptime.up}`, `{uptime.down}`, '
              '`{uptime.all_up}`, `{uptime.down_names}`, `{uptime.status}` (OK oder 2 DOWN), `{uptime.color}` und die Liste '
              '`uptime._checks` (Felder `name`, `up`, `ms`, `color`). Mit der ID `uptime` passt '
              'die Vorlage **Serverstatus**; eine Playlist-Bedingung `uptime.down` **ist gesetzt** zeigt '
              'sie nur bei Problemen.',
        }

        checks: dict[str, str] = Field(default_factory=dict,
                                       description="URL or host:port -> name (optional)")
        verify_tls: bool = Field(True, description="off for a self-signed certificate (https only)")
        interval: float = Field(60, ge=10)

        @field_validator("checks")
        @classmethod
        def _check(cls, value: dict[str, str]) -> dict[str, str]:
            out = {}
            for target, label in value.items():
                target = target.strip()
                if not target:
                    continue
                m = HOST_PORT.fullmatch(target)
                if not URL.fullmatch(target) and not (m and 0 < int(m.group(2)) < 65536):
                    raise ValueError(f"not an http(s) address or host:port: {target!r}")
                out[target] = label.strip()
            return out

        async def fetch(self) -> dict[str, Any]:
            results = await asyncio.gather(*(check(t, verify=self.verify_tls) for t in self.checks))
            return summarize([{"name": label or name_of(t), "up": up, "ms": ms, "color": GREEN if up else RED}
                              for (t, label), (up, ms) in zip(self.checks.items(), results, strict=True)])
