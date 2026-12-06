import asyncio
import json
import socket
import sys
from pathlib import Path

import pytest

from pyxel.app import App
from pyxel.mods import ModAPI
from pyxel.mods_builtin import homelab
from pyxel.mods_builtin.homelab import docker, proxmox, speedtest
from pyxel.nodes import Context
from pyxel.services import SERVICE_TYPES
from pyxel.services.base import dump_with_secrets

GIB = 1024 ** 3
# shaped like the Proxmox VE API /api2/json/cluster/resources (fields trimmed)
PVE = {"data": [
    {"id": "node/pve1", "type": "node", "node": "pve1", "status": "online", "cpu": 0.25, "maxcpu": 8,
     "mem": 8 * GIB, "maxmem": 16 * GIB},
    {"id": "node/pve2", "type": "node", "node": "pve2", "status": "online", "cpu": 0.75, "maxcpu": 8,
     "mem": 12 * GIB, "maxmem": 16 * GIB},
    {"id": "qemu/102", "type": "qemu", "vmid": 102, "name": "win11", "node": "pve1", "status": "stopped", "template": 0},
    {"id": "qemu/100", "type": "qemu", "vmid": 100, "name": "homeassistant", "node": "pve1", "status": "running"},
    {"id": "lxc/101", "type": "lxc", "vmid": 101, "name": "pihole", "node": "pve2", "status": "running"},
    {"id": "qemu/9000", "type": "qemu", "vmid": 9000, "name": "debian-tpl", "status": "stopped", "template": 1},
    {"id": "storage/pve1/local", "type": "storage", "storage": "local", "status": "available"},
]}
# shaped like the Docker Engine API /containers/json?all=1 (fields trimmed)
CONTAINERS = [
    {"Id": "a1", "Names": ["/jellyfin"], "Image": "jellyfin/jellyfin", "State": "running", "Status": "Up 3 days (healthy)"},
    {"Id": "b2", "Names": ["/backup"], "Image": "restic", "State": "exited", "Status": "Exited (0) 5 hours ago"},
    {"Id": "c3", "Names": ["/immich"], "Image": "immich", "State": "running", "Status": "Up 2 hours (unhealthy)"},
    {"Id": "d4", "Names": ["/caddy"], "Image": "caddy", "State": "running", "Status": "Up 3 days"},
]
# shaped like Speedtest Tracker /api/v1/results/latest (ResultResource, fields trimmed): bytes/s
SPEEDTEST = {"data": {"id": 42, "service": "ookla", "ping": 9.43, "download": 117662500, "upload": 5975000,
                      "download_bits": 941300000, "download_bits_human": "941.30 Mbps", "healthy": True,
                      "status": "completed", "created_at": "2026-12-06 14:00:12"}, "message": "ok"}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["homelab"].loaded, app.mods.mods["homelab"].error
    return app


def test_proxmox():
    out = proxmox(PVE)
    assert {k: out[k] for k in ("cpu", "mem", "mem_total", "nodes", "nodes_online", "vms", "vms_running", "lxcs",
                                "lxcs_running", "guests", "running", "status", "color")} == {
        "cpu": 50, "mem": 62, "mem_total": 34.4, "nodes": 2, "nodes_online": 2, "vms": 2, "vms_running": 1,
        "lxcs": 1, "lxcs_running": 1, "guests": 3, "running": 2, "status": "2/3", "color": homelab.GREEN}
    assert [g["name"] for g in out["_guests"]] == ["homeassistant", "pihole", "win11"]  # by vmid, no template
    assert out["_guests"][2]["color"] == homelab.GRAY
    assert out["_nodes"][1] == {"name": "pve2", "cpu": 75, "mem": 75, "color": homelab.GREEN}
    offline = {"data": [{**PVE["data"][0], "status": "offline"}, PVE["data"][1]]}
    out = proxmox(offline)
    assert out["color"] == homelab.RED and out["nodes_online"] == 1 and out["cpu"] == 75
    with pytest.raises(ValueError):
        proxmox({"data": None, "errors": {"x": "y"}})


def test_docker_and_speedtest():
    out = docker(CONTAINERS)
    assert {k: out[k] for k in ("total", "running", "stopped", "unhealthy", "status", "color")} == {
        "total": 4, "running": 3, "stopped": 1, "unhealthy": 1, "status": "1 UNHEALTHY", "color": homelab.RED}
    assert [c["name"] for c in out["_containers"]] == ["immich", "caddy", "jellyfin", "backup"]
    assert docker([])["status"] == "OK"
    with pytest.raises(ValueError):
        docker({"message": "page not found"})
    assert speedtest(SPEEDTEST) == {"download": 941.3, "upload": 47.8, "ping": 9.4, "time": "14:00", "healthy": True}
    failed = speedtest({"data": {"ping": None, "download": None, "upload": None, "status": "failed"}})
    assert (failed["download"], failed["ping"]) == (0.0, 0.0)
    with pytest.raises(ValueError):
        speedtest({"message": "Unauthenticated."})


def test_proxmox_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(("verified", url, headers))
        return PVE

    def fake_unverified(url, headers):
        calls.append(("unverified", url, headers))
        return PVE

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(sys.modules["pyxel_mods.homelab"], "get_unverified", fake_unverified)  # the copy the app loaded
    svc = SERVICE_TYPES["proxmox"](id="proxmox", address="https://pve:8006/", token_id="root@pam!pyxel", token="s3cret")
    assert asyncio.run(svc.fetch())["running"] == 2
    auth = {"Authorization": "PVEAPIToken=root@pam!pyxel=s3cret"}
    assert calls == [("unverified", "https://pve:8006/api2/json/cluster/resources", auth)]  # self-signed by default
    svc.verify_tls = True
    asyncio.run(svc.fetch())
    assert calls[-1][0] == "verified"
    assert "s3cret" not in svc.model_dump_json() and dump_with_secrets(svc)["token"] == "s3cret"
    with pytest.raises(ValueError):
        SERVICE_TYPES["proxmox"](id="proxmox", token_id="root@pam")  # no token name
    with pytest.raises(ValueError):
        SERVICE_TYPES["proxmox"](id="proxmox", address="file:///etc/passwd")


def test_docker_and_speedtest_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return SPEEDTEST if "results" in url else CONTAINERS

    def fake_unix(sock_path, path):
        calls.append((sock_path, path))
        return CONTAINERS

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(sys.modules["pyxel_mods.homelab"], "get_unix", fake_unix)
    assert asyncio.run(SERVICE_TYPES["docker"](id="docker").fetch())["running"] == 3
    assert calls[-1] == ("/var/run/docker.sock", "/containers/json?all=1")
    asyncio.run(SERVICE_TYPES["docker"](id="docker", address="http://nas:2375/").fetch())
    assert calls[-1] == ("http://nas:2375/containers/json?all=1", None)
    svc = SERVICE_TYPES["speedtest_tracker"](id="speedtest", address="http://nas:8080", token="tok")
    assert asyncio.run(svc.fetch())["download"] == 941.3
    assert calls[-1] == ("http://nas:8080/api/v1/results/latest",
                         {"Authorization": "Bearer tok", "Accept": "application/json"})
    with pytest.raises(ValueError):
        SERVICE_TYPES["docker"](id="docker", address="/var/run/docker.sock")


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="no unix sockets on this system")
def test_get_unix(tmp_path):
    import threading

    path = str(tmp_path / "d.sock")
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(1)

    def answer():
        conn, _ = server.accept()
        assert conn.recv(4096).startswith(b"GET /containers/json?all=1 HTTP/1.1")
        body = json.dumps(CONTAINERS).encode()
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))
        conn.close()

    threading.Thread(target=answer, daemon=True).start()
    assert homelab.get_unix(path, "/containers/json?all=1") == CONTAINERS
    server.close()


@pytest.mark.skipif(hasattr(socket, "AF_UNIX"), reason="unix sockets work here")
def test_get_unix_unsupported():
    with pytest.raises(ValueError, match="unix sockets"):
        homelab.get_unix("/var/run/docker.sock", "/containers/json")


def test_templates_render(app):
    demo = json.loads((Path(homelab.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("homelab/")}
            assert set(tpls) == {"homelab/dashboard"}
            scene = app.scenes.parse_dict(tpls["homelab/dashboard"])
            scene.tick(0, Context(data=demo), size)
            assert scene._layer.getbbox()
