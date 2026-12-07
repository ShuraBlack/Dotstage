"""Ad blocker stats from Pi-hole (v6 API, or v5 api.php) or AdGuard Home.

Data: queries, blocked (today; AdGuard: its statistics period, 24 h by default), percent
(blocked share, one decimal), enabled (blocking on), color (green when on, red when off).
"""

from __future__ import annotations

import asyncio
import base64
import json
from typing import Any, ClassVar, Literal
from urllib.error import HTTPError
from urllib.parse import quote

from pydantic import Field, PrivateAttr, SecretStr

from dotstage.services import pick
from dotstage.services.base import MAX_RESPONSE, _get

GREEN, RED = "#3ddc97", "#ff4d4d"


async def post_json(url: str, payload: dict[str, Any], timeout: float = 10, verify: bool = True) -> Any:
    body = json.dumps(payload).encode()
    return json.loads(await asyncio.to_thread(
        _get, url, {"Content-Type": "application/json"}, timeout, body, MAX_RESPONSE, verify))


def values(queries: Any, blocked: Any, enabled: bool) -> dict[str, Any]:
    queries, blocked = int(queries or 0), int(blocked or 0)
    return {"queries": queries, "blocked": blocked,
            "percent": round(blocked * 100 / queries, 1) if queries else 0.0,
            "enabled": enabled, "color": GREEN if enabled else RED}


def pihole6(summary: Any, blocking: Any) -> dict[str, Any]:
    """/api/stats/summary + /api/dns/blocking -> data keys."""
    if pick(summary, "queries.total") is None:
        raise ValueError("unexpected answer from Pi-hole: no query stats")
    return values(pick(summary, "queries.total"), pick(summary, "queries.blocked"),
                  isinstance(blocking, dict) and blocking.get("blocking") == "enabled")


def pihole5(summary: Any) -> dict[str, Any]:
    """/admin/api.php?summaryRaw -> data keys; [] means a wrong or missing API token."""
    if not isinstance(summary, dict) or "dns_queries_today" not in summary:
        raise ValueError("no stats from Pi-hole: check the API token")
    return values(summary["dns_queries_today"], summary.get("ads_blocked_today"),
                  summary.get("status") == "enabled")


def adguard(stats: Any, status: Any) -> dict[str, Any]:
    """/control/stats + /control/status -> data keys."""
    if not isinstance(stats, dict) or "num_dns_queries" not in stats:
        raise ValueError("unexpected answer from AdGuard Home: no query stats")
    return values(stats["num_dns_queries"], stats.get("num_blocked_filtering"),
                  isinstance(status, dict) and status.get("protection_enabled") is True)


def setup(api) -> None:
    @api.register_service("adblock")
    class AdblockService(api.Service):
        """Pi-hole or AdGuard Home: queries, blocked, percent, enabled, color."""

        help: ClassVar = {
            "en": 'Shows how many DNS queries your [Pi-hole](https://pi-hole.net) or [AdGuard '
              'Home](https://adguard.com/adguard-home/overview.html) blocked today.\n\n'
              '- **Blocker:** `pihole` for Pi-hole v6, `pihole5` for older versions, `adguard` '
              'for AdGuard Home.\n- **Address:** e.g. `http://pi.hole` or '
              '`http://192.168.1.2:3000`.\n- **Password:** Pi-hole v6: the web password or '
              'better an **app password** (Settings → Web interface / API → Configure app '
              'password); empty if the Pi-hole has none. Pi-hole v5: the **API token** (Settings '
              '→ API → Show API token). AdGuard Home: the password of the **User** below.\n\n'
              'Values: `{adblock.blocked}`, `{adblock.queries}`, `{adblock.percent}` (blocked '
              'share in %), `{adblock.enabled}` and `{adblock.color}` (green when blocking is on). '
              'AdGuard Home counts over its statistics period (24 h by default). Give the service '
              'the ID `adblock` to use the template **Ad blocker**.',
            "de": 'Zeigt, wie viele DNS-Anfragen dein [Pi-hole](https://pi-hole.net) oder '
              '[AdGuard Home](https://adguard.com/adguard-home/overview.html) heute blockiert '
              'hat.\n\n- **Blocker:** `pihole` für Pi-hole v6, `pihole5` für ältere Versionen, '
              '`adguard` für AdGuard Home.\n- **Adresse:** z. B. `http://pi.hole` oder '
              '`http://192.168.1.2:3000`.\n- **Passwort:** Pi-hole v6: das Web-Passwort oder '
              'besser ein **App-Passwort** (Einstellungen → Web interface / API → Configure app '
              'password); leer, wenn das Pi-hole keins hat. Pi-hole v5: das **API-Token** '
              '(Einstellungen → API → Show API token). AdGuard Home: das Passwort des '
              '**Benutzers** unten.\n\nWerte: `{adblock.blocked}`, `{adblock.queries}`, '
              '`{adblock.percent}` (blockierter Anteil in %), `{adblock.enabled}` und '
              '`{adblock.color}` (grün, wenn das Blocken an ist). AdGuard Home zählt über seinen '
              'Statistik-Zeitraum (standardmäßig 24 h). Mit der ID `adblock` passt die Vorlage '
              '**Werbeblocker**.',
        }

        blocker: Literal["pihole", "pihole5", "adguard"] = "pihole"
        address: str = Field("http://pi.hole", pattern=r"^https?://\S+$", description="e.g. http://pi.hole")
        user: str = Field("", description="AdGuard Home only")
        password: SecretStr = Field(SecretStr(""), description="Pi-hole: app password or API token, AdGuard: password")
        verify_tls: bool = Field(True, description="off for a self-signed certificate (https only)")
        interval: float = Field(60, ge=10)

        _sid: str | None = PrivateAttr(None)  # Pi-hole v6 session, reused: it has few session slots

        async def fetch(self) -> dict[str, Any]:
            base, pw, v = self.address.rstrip("/"), self.password.get_secret_value(), self.verify_tls
            if self.blocker == "adguard":
                auth = base64.b64encode(f"{self.user}:{pw}".encode()).decode()
                headers = {"Authorization": f"Basic {auth}"}
                stats, status = await asyncio.gather(api.get_json(f"{base}/control/stats", headers, verify=v),
                                                     api.get_json(f"{base}/control/status", headers, verify=v))
                return adguard(stats, status)
            if self.blocker == "pihole5":
                try:
                    return pihole5(await api.get_json(f"{base}/admin/api.php?summaryRaw&auth={quote(pw)}", verify=v))
                except ValueError as e:  # e.g. "response from <url> is too large": the URL holds the token
                    raise ValueError(str(e).replace(quote(pw), "***") if pw else str(e)) from None

            async def login() -> None:
                answer = await post_json(f"{base}/api/auth", {"password": pw}, verify=v)
                self._sid = ((answer or {}).get("session") or {}).get("sid")

            async def stats() -> dict[str, Any]:
                headers = {"X-FTL-SID": self._sid} if self._sid else {}
                summary, blocking = await asyncio.gather(
                    api.get_json(f"{base}/api/stats/summary", headers, verify=v),
                    api.get_json(f"{base}/api/dns/blocking", headers, verify=v))
                return pihole6(summary, blocking)

            if pw and self._sid is None:
                await login()
            try:
                return await stats()
            except HTTPError as e:
                if e.code != 401 or not pw:
                    raise
            await login()  # the session expired
            return await stats()
