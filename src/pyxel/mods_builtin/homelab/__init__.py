"""Homelab status: Proxmox VE, Docker and Speedtest Tracker. Nothing runs on the Pi itself (no
speed tests), every service only reads an API.

proxmox (/api2/json/cluster/resources, one request): cpu, mem (percent over the online nodes),
mem_used, mem_total (GB), nodes, nodes_online, vms, vms_running, lxcs, lxcs_running, guests,
running, status ("8/10" guests running), color (red when a node is offline), _nodes ({name, cpu,
mem, color}) and _guests ({name, vmid, type, status, color}).
docker (/containers/json?all=1, TCP or the local unix socket): total, running, stopped, unhealthy,
status ("OK" or "1 UNHEALTHY"), color and _containers ({name, state, status, color}, unhealthy ones
first, then running ones).
speedtest_tracker (/api/v1/results/latest): download, upload (Mbit/s), ping (ms), time (of the
test, server time) and healthy.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import socket
import ssl
import urllib.request
from typing import Any, ClassVar

from pydantic import Field, SecretStr

from pyxel import __version__
from pyxel.services.base import MAX_RESPONSE

GREEN, RED, GRAY = "#3ddc97", "#ff4d4d", "#8a96ad"
TIMEOUT = 10
URL = r"^https?://\S+$"
_UNVERIFIED = ssl.create_default_context()
_UNVERIFIED.check_hostname = False
_UNVERIFIED.verify_mode = ssl.CERT_NONE


def _json(body: bytes, source: str) -> Any:
    if len(body) > MAX_RESPONSE:
        raise ValueError(f"response from {source} is larger than {MAX_RESPONSE} bytes")
    return json.loads(body)


def get_unverified(url: str, headers: dict[str, str]) -> Any:
    """GET JSON without checking the TLS certificate (Proxmox ships a self-signed one)."""
    req = urllib.request.Request(url, headers={"User-Agent": f"Pyxel/{__version__}", **headers})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_UNVERIFIED) as resp:
        return _json(resp.read(MAX_RESPONSE + 1), url)


def get_unix(sock_path: str, path: str) -> Any:
    """GET JSON over a unix socket, e.g. /var/run/docker.sock."""
    if not hasattr(socket, "AF_UNIX"):  # Windows
        raise ValueError("unix sockets are not supported here, use an http:// address (socket proxy)")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(TIMEOUT)
    conn = http.client.HTTPConnection("localhost", timeout=TIMEOUT)
    try:
        sock.connect(sock_path)
        conn.sock = sock  # request() only connects when it has no socket
        conn.request("GET", path, headers={"User-Agent": f"Pyxel/{__version__}"})
        resp = conn.getresponse()
        body = resp.read(MAX_RESPONSE + 1)
    finally:
        conn.close()
        sock.close()
    if resp.status >= 400:
        raise ValueError(f"Docker answered HTTP {resp.status}: {body[:200].decode(errors='replace')}")
    return _json(body, sock_path)


def _pct(used: float, total: float) -> int:
    return round(used * 100 / total) if total else 0


def proxmox(answer: Any) -> dict[str, Any]:
    """/api2/json/cluster/resources -> data keys."""
    items = answer.get("data") if isinstance(answer, dict) else None
    if not isinstance(items, list):
        raise ValueError("unexpected answer from Proxmox: no resource list")  # noqa: TRY004 - bad answer
    items = [r for r in items if isinstance(r, dict)]
    nodes = [r for r in items if r.get("type") == "node"]
    online = [n for n in nodes if n.get("status") == "online"]
    guests = sorted((r for r in items if r.get("type") in ("qemu", "lxc") and not r.get("template")),
                    key=lambda r: r.get("vmid") or 0)
    count = lambda kind, run: sum(1 for g in guests if g["type"] == kind and (not run or g.get("status") == "running"))
    cores = sum(n.get("maxcpu") or 0 for n in online)
    mem, maxmem = (sum(n.get(k) or 0 for n in online) for k in ("mem", "maxmem"))
    running = sum(1 for g in guests if g.get("status") == "running")
    return {
        "cpu": _pct(sum((n.get("cpu") or 0) * (n.get("maxcpu") or 0) for n in online), cores),
        "mem": _pct(mem, maxmem), "mem_used": round(mem / 1e9, 1), "mem_total": round(maxmem / 1e9, 1),
        "nodes": len(nodes), "nodes_online": len(online),
        "vms": count("qemu", False), "vms_running": count("qemu", True),
        "lxcs": count("lxc", False), "lxcs_running": count("lxc", True),
        "guests": len(guests), "running": running, "status": f"{running}/{len(guests)}",
        "color": GREEN if len(online) == len(nodes) else RED,
        "_nodes": [{"name": n.get("node", ""), "cpu": round((n.get("cpu") or 0) * 100),
                    "mem": _pct(n.get("mem") or 0, n.get("maxmem") or 0),
                    "color": GREEN if n in online else RED} for n in nodes],
        "_guests": [{"name": g.get("name", ""), "vmid": g.get("vmid"), "type": g["type"],
                     "status": g.get("status", ""), "color": GREEN if g.get("status") == "running" else GRAY}
                    for g in guests],
    }


def docker(containers: Any) -> dict[str, Any]:
    """/containers/json?all=1 -> data keys."""
    if not isinstance(containers, list):
        raise ValueError("unexpected answer from Docker: no container list")  # noqa: TRY004 - bad answer
    rows = []
    for c in containers:
        if not isinstance(c, dict):
            continue
        sick = "(unhealthy)" in str(c.get("Status", ""))
        running = c.get("State") == "running"
        rows.append({"name": str((c.get("Names") or ["?"])[0]).lstrip("/"), "state": c.get("State", ""),
                     "status": c.get("Status", ""), "color": RED if sick else GREEN if running else GRAY})
    rows.sort(key=lambda r: (r["color"] != RED, r["state"] != "running", r["name"]))
    running = sum(1 for r in rows if r["state"] == "running")
    unhealthy = sum(1 for r in rows if r["color"] == RED)
    return {"total": len(rows), "running": running, "stopped": len(rows) - running, "unhealthy": unhealthy,
            "status": f"{unhealthy} UNHEALTHY" if unhealthy else "OK", "color": RED if unhealthy else GREEN,
            "_containers": rows}


def speedtest(answer: Any) -> dict[str, Any]:
    """Speedtest Tracker /api/v1/results/latest -> data keys; download/upload come in bytes/s."""
    r = answer.get("data") if isinstance(answer, dict) else None
    if not isinstance(r, dict):
        raise ValueError("unexpected answer from Speedtest Tracker: no result")  # noqa: TRY004 - bad answer
    mbit = lambda v: round(v * 8 / 1e6, 1) if isinstance(v, (int, float)) else 0.0
    return {"download": mbit(r.get("download")), "upload": mbit(r.get("upload")),
            "ping": round(float(r.get("ping") or 0), 1), "time": str(r.get("created_at") or "")[11:16],
            "healthy": r.get("healthy")}


def setup(api) -> None:
    @api.register_service("proxmox")
    class ProxmoxService(api.Service):
        """Proxmox VE: CPU/memory of the nodes and running VMs/containers, see the module docstring."""

        help: ClassVar = {
            "en": 'Shows the load of your [Proxmox VE](https://www.proxmox.com) server and which '
              'VMs and containers run.\n\n- **Address:** e.g. `https://192.168.1.10:8006`.\n- '
              '**API token:** in Proxmox under Datacenter → Permissions → API Tokens, e.g. '
              '`root@pam!pyxel`. Give it the role **PVEAuditor** on `/` (read-only) or turn off '
              '*Privilege Separation*. **Access token** is its secret.\n- **Verify TLS:** turn it '
              'off for the self-signed certificate Proxmox comes with.\n\nValues: '
              '`{proxmox.cpu}`, `{proxmox.mem}` (%), `{proxmox.mem_used}`, `{proxmox.mem_total}` '
              '(GB), `{proxmox.nodes}`, `{proxmox.nodes_online}`, `{proxmox.vms}`, '
              '`{proxmox.vms_running}`, `{proxmox.lxcs}`, `{proxmox.lxcs_running}`, '
              '`{proxmox.guests}`, `{proxmox.running}`, `{proxmox.status}` (8/10), '
              '`{proxmox.color}` and the lists `proxmox._guests` (fields `name`, `vmid`, `type`, '
              '`status`, `color`) and `proxmox._nodes`. Give the service the ID `proxmox` to use '
              'the template **Homelab**.',
            "de": 'Zeigt die Last deines [Proxmox-VE](https://www.proxmox.com)-Servers und welche '
              'VMs und Container laufen.\n\n- **Adresse:** z. B. `https://192.168.1.10:8006`.\n'
              '- **API-Token:** in Proxmox unter Rechenzentrum → Berechtigungen → API-Token, '
              'z. B. `root@pam!pyxel`. Gib ihm die Rolle **PVEAuditor** auf `/` (nur lesen) oder '
              'schalte *Privilege Separation* aus. **Zugangstoken** ist sein Secret.\n- **TLS '
              'prüfen:** schalte es für das selbstsignierte Zertifikat aus, mit dem Proxmox '
              'kommt.\n\nWerte: `{proxmox.cpu}`, `{proxmox.mem}` (%), `{proxmox.mem_used}`, '
              '`{proxmox.mem_total}` (GB), `{proxmox.nodes}`, `{proxmox.nodes_online}`, '
              '`{proxmox.vms}`, `{proxmox.vms_running}`, `{proxmox.lxcs}`, '
              '`{proxmox.lxcs_running}`, `{proxmox.guests}`, `{proxmox.running}`, '
              '`{proxmox.status}` (8/10), `{proxmox.color}` und die Listen `proxmox._guests` '
              '(Felder `name`, `vmid`, `type`, `status`, `color`) und `proxmox._nodes`. Mit der '
              'ID `proxmox` passt die Vorlage **Homelab**.',
        }

        address: str = Field("https://192.168.1.10:8006", pattern=URL, description="e.g. https://192.168.1.10:8006")
        token_id: str = Field("", pattern=r"^([^\s=!]+@[^\s=!]+![^\s=]+)?$", description="e.g. root@pam!pyxel")
        token: SecretStr = Field(SecretStr(""), description="secret of the API token")
        verify_tls: bool = Field(False, description="off for Proxmox' self-signed certificate")
        interval: float = Field(60, ge=10)

        async def fetch(self) -> dict[str, Any]:
            url = f"{self.address.rstrip('/')}/api2/json/cluster/resources"
            headers = {"Authorization": f"PVEAPIToken={self.token_id}={self.token.get_secret_value()}"}
            if self.verify_tls:
                return proxmox(await api.get_json(url, headers))
            return proxmox(await asyncio.to_thread(get_unverified, url, headers))

    @api.register_service("docker")
    class DockerService(api.Service):
        """Docker containers: running, stopped, unhealthy, see the module docstring."""

        help: ClassVar = {
            "en": 'Counts the running, stopped and unhealthy containers of a Docker host.\n\n'
              '**Address:** `unix:///var/run/docker.sock` for Docker on this Pi (the user '
              '`pyxel` must be in the group `docker`), or `http://host:2375` for another host. '
              'Do not open the Docker API itself to the network: put a read-only socket proxy '
              'in front, e.g. [docker-socket-proxy](https://github.com/Tecnativa/docker-socket-proxy) '
              'with `CONTAINERS=1`.\n\nValues: `{docker.running}`, `{docker.stopped}`, '
              '`{docker.unhealthy}`, `{docker.total}`, `{docker.status}` (OK or 1 UNHEALTHY), '
              '`{docker.color}` and the list `docker._containers` (fields `name`, `state`, '
              '`status`, `color`; unhealthy ones first). Give the service the ID `docker` to use '
              'the template **Homelab**.',
            "de": 'Zählt die laufenden, gestoppten und ungesunden Container eines Docker-Hosts.\n\n'
              '**Adresse:** `unix:///var/run/docker.sock` für Docker auf diesem Pi (der Benutzer '
              '`pyxel` muss in der Gruppe `docker` sein), oder `http://host:2375` für einen '
              'anderen Host. Öffne die Docker-API nicht selbst im Netz: stell einen '
              'Socket-Proxy mit Lesezugriff davor, z. B. '
              '[docker-socket-proxy](https://github.com/Tecnativa/docker-socket-proxy) mit '
              '`CONTAINERS=1`.\n\nWerte: `{docker.running}`, `{docker.stopped}`, '
              '`{docker.unhealthy}`, `{docker.total}`, `{docker.status}` (OK oder 1 UNHEALTHY), '
              '`{docker.color}` und die Liste `docker._containers` (Felder `name`, `state`, '
              '`status`, `color`; ungesunde zuerst). Mit der ID `docker` passt die Vorlage '
              '**Homelab**.',
        }

        address: str = Field("unix:///var/run/docker.sock", pattern=r"^(https?|unix)://\S+$",
                             description="unix:///var/run/docker.sock or http://host:2375")
        interval: float = Field(60, ge=10)

        async def fetch(self) -> dict[str, Any]:
            path = "/containers/json?all=1"
            if self.address.startswith("unix://"):
                return docker(await asyncio.to_thread(get_unix, self.address[len("unix://"):], path))
            return docker(await api.get_json(self.address.rstrip("/") + path))

    @api.register_service("speedtest_tracker")
    class SpeedtestTrackerService(api.Service):
        """Latest result of a self-hosted Speedtest Tracker: download, upload, ping."""

        help: ClassVar = {
            "en": 'Shows the latest result of your self-hosted [Speedtest '
              'Tracker](https://github.com/alexjustesen/speedtest-tracker). Pyxel runs no speed '
              'test itself.\n\n- **Address:** e.g. `http://192.168.1.5:8080`.\n- **Access '
              'token:** in Speedtest Tracker under API Tokens, with the ability *results:read*.\n\n'
              'Values: `{speedtest.download}`, `{speedtest.upload}` (Mbit/s), `{speedtest.ping}` '
              '(ms), `{speedtest.time}` and `{speedtest.healthy}`. Give '
              'the service the ID `speedtest` to use the template **Homelab**.',
            "de": 'Zeigt das neueste Ergebnis deines selbst gehosteten [Speedtest '
              'Tracker](https://github.com/alexjustesen/speedtest-tracker). Pyxel misst selbst '
              'nichts.\n\n- **Adresse:** z. B. `http://192.168.1.5:8080`.\n- **Zugangstoken:** '
              'in Speedtest Tracker unter API Tokens, mit der Berechtigung *results:read*.\n\n'
              'Werte: `{speedtest.download}`, `{speedtest.upload}` (Mbit/s), `{speedtest.ping}` '
              '(ms), `{speedtest.time}` und `{speedtest.healthy}`. Mit '
              'der ID `speedtest` passt die Vorlage **Homelab**.',
        }

        address: str = Field("http://192.168.1.5:8080", pattern=URL, description="e.g. http://192.168.1.5:8080")
        token: SecretStr = Field(SecretStr(""), description="API token with results:read")
        interval: float = Field(600, ge=60)

        async def fetch(self) -> dict[str, Any]:
            headers = {"Authorization": f"Bearer {self.token.get_secret_value()}", "Accept": "application/json"}
            return speedtest(await api.get_json(f"{self.address.rstrip('/')}/api/v1/results/latest", headers))
