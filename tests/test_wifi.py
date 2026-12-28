import asyncio

import pytest
from fastapi.testclient import TestClient

from dotstage import wifi
from dotstage.app import App
from dotstage.nodes import Context, from_dict
from dotstage.web.api import create_api
from dotstage.wifi import (
    GRACE,
    HOTSPOT,
    MAX_HOTSPOT,
    RETRY,
    NetworkManager,
    WifiWatch,
    hotspot_scene,
    ip_scene,
    split_terse,
)


def test_split_terse_handles_escapes():
    assert split_terse(r"My\:Net:72:WPA2") == ["My:Net", "72", "WPA2"]
    assert split_terse(r"a\\b::") == ["a\\b", "", ""]


class FakeNmcli(NetworkManager):
    """nmcli answers from a dict: args tuple -> output; records every call."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def available(self):
        return True

    def run(self, *args, timeout=30):
        self.calls.append(args)
        return self.answers.get(args, "")


def test_status_parses_connected_wifi_and_hotspot():
    nm = FakeNmcli({
        ("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"):
            "lo:loopback:connected (externally):lo\neth0:ethernet:unavailable:\nwlan0:wifi:connected:Home Net\n",
        ("-g", "IP4.ADDRESS", "device", "show", "wlan0"): "192.168.1.23/24 | 10.0.0.5/8\n",
    })
    assert nm.status() == {"mode": "wifi", "ssid": "Home Net", "ip": "192.168.1.23", "device": "wlan0", "hotspot": False}
    nm.answers[("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")] = f"wlan0:wifi:connected:{HOTSPOT}\n"
    assert nm.status()["mode"] == "hotspot"
    nm.answers[("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")] = "wlan0:wifi:disconnected:\n"
    assert nm.status() == {"mode": "offline", "ssid": "", "ip": "", "device": "wlan0", "hotspot": False}


def test_saved_hides_the_hotspot_and_wired_and_scan_dedupes():
    nm = FakeNmcli({
        ("-t", "-f", "NAME,TYPE,AUTOCONNECT-PRIORITY", "connection", "show"):
            f"Home:802-11-wireless:10\n{HOTSPOT}:802-11-wireless:0\nWired connection 1:802-3-ethernet:-999\n",
        ("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "auto"):
            "Cafe::\nHome:40:WPA2\nHome:80:WPA2\n:90:WPA2\n",
    })
    assert nm.saved() == [{"name": "Home", "priority": 10}]
    assert nm.scan() == [{"ssid": "Home", "signal": 80, "open": False}, {"ssid": "Cafe", "signal": 0, "open": True}]


class FakeNM:
    def __init__(self):
        self.status_value = {"mode": "offline", "ssid": "", "ip": "", "device": "wlan0"}
        self.n_clients = 0
        self.log = []

    def available(self):
        return True

    def status(self):
        return dict(self.status_value)

    def clients(self, device):
        return self.n_clients

    def scan(self):
        return [{"ssid": "Cafe", "signal": 50, "open": True}]

    def hotspot_on(self, ssid, psk):
        self.log.append(("on", ssid, psk))
        self.status_value = {"mode": "hotspot", "ssid": HOTSPOT, "ip": "10.42.0.1", "device": "wlan0"}

    def hotspot_off(self):
        self.log.append(("off",))
        self.status_value = {"mode": "offline", "ssid": "", "ip": "", "device": "wlan0"}


@pytest.fixture
def app(tmp_path):
    return App(tmp_path, backend="preview")


def test_hotspot_opens_after_grace_and_retries_when_nobody_uses_it(app, monkeypatch):
    monkeypatch.setattr(wifi, "_uptime", lambda: 9999)
    nm = FakeNM()
    w = WifiWatch(app, nm)

    async def run():
        await w.step(0)
        assert nm.log == []  # still booting/joining
        await w.step(GRACE)
        assert nm.log[0][0] == "on" and w.last_scan  # scanned before: the hotspot can't
        assert app.scenes._overlay[0].name == "Wi-Fi setup"
        await w.step(GRACE + 10)
        assert app.ctx.data["wifi.mode"] == "hotspot"
        nm.n_clients = 1
        await w.step(GRACE + RETRY + 1)
        assert nm.log[-1][0] == "on"  # someone is on it: it stays
        nm.n_clients = 0
        await w.step(GRACE + RETRY + 2)
        assert nm.log[-1] == ("off",)  # nobody: try the known networks again
        assert app.scenes._overlay[1] == 0.0  # setup screen gone

    asyncio.run(run())


def test_ip_is_shown_on_change_and_respects_the_setting(app, monkeypatch):
    monkeypatch.setattr(wifi, "_uptime", lambda: 9999)  # Dotstage restarted, the Pi didn't
    nm = FakeNM()
    nm.status_value = {"mode": "wifi", "ssid": "Home", "ip": "192.168.1.23", "device": "wlan0"}
    w = WifiWatch(app, nm)

    async def run():
        await w.step(0)
        assert app.scenes._overlay is None  # no IP on a plain restart of Dotstage
        nm.status_value["ip"] = "192.168.1.50"
        await w.step(10)
        assert app.scenes._overlay[0].name == "IP address"
        app.scenes._overlay = None
        app.settings.show_ip = False
        nm.status_value["ip"] = "192.168.1.60"
        await w.step(20)
        assert app.scenes._overlay is None
        assert app.ctx.data["wifi.ip"] == "192.168.1.60"

    asyncio.run(run())


def test_ip_shown_after_boot_and_hotspot_can_be_switched_off(app, monkeypatch):
    monkeypatch.setattr(wifi, "_uptime", lambda: 30)
    nm = FakeNM()
    nm.status_value = {"mode": "ethernet", "ssid": "", "ip": "10.0.0.7", "device": "wlan0"}
    w = WifiWatch(app, nm)
    asyncio.run(w.step(0))
    assert app.scenes._overlay[0].name == "IP address"
    nm.status_value = {"mode": "offline", "ssid": "", "ip": "", "device": "wlan0"}
    app.settings.wifi_hotspot = False
    asyncio.run(w.step(100))
    asyncio.run(w.step(100 + GRACE))
    assert nm.log == []


def test_own_screens_replace_the_built_in_look(app, monkeypatch):
    from dotstage import screens

    monkeypatch.setattr(wifi, "_uptime", lambda: 9999)
    for sid in ("wifi-setup", "ip-address"):  # what System -> Screens -> Edit creates, renamed
        app.scenes.save(sid, app.scenes.parse_dict({**screens.template(sid, (64, 32)), "name": f"Mine {sid}"}))
    nm = FakeNM()
    w = WifiWatch(app, nm)

    async def run():
        await w.step(0)
        await w.step(GRACE)
        assert app.scenes._overlay[0].name == "Mine wifi-setup"
        ssid, psk = w.credentials()
        assert (app.ctx.data["wifi.hotspot_ssid"], app.ctx.data["wifi.hotspot_password"]) == (ssid, psk)
        nm.status_value = {"mode": "wifi", "ssid": "Home", "ip": "192.168.1.23", "device": "wlan0"}
        await w.step(GRACE + 10)
        assert "wifi.hotspot_password" not in app.ctx.data  # gone with the hotspot
        assert app.scenes._overlay[0].name == "Mine ip-address"  # the renamed setup screen was hidden
        assert (app.ctx.data["wifi.network"], app.ctx.data["wifi.ip"]) == ("Home", "192.168.1.23")

    asyncio.run(run())


@pytest.mark.parametrize("size", [(64, 32), (64, 64), (128, 32), (32, 16)])
def test_screens_render_and_the_qr_code_fits(size):
    for scene in (hotspot_scene(size, "Dotstage-raspberrypi"[:16], "abcdefghjk"), ip_scene(size, "Home", "192.168.178.123")):
        node = from_dict(scene)
        node.tick(0, Context(), size)
        assert node._layer.size == size
    if size[1] >= 32:  # a red X would mean the code didn't fit
        img = from_dict(hotspot_scene(size, "Dotstage-raspberrypi"[:16], "abcdefghjk"))
        img.tick(0, Context(), size)
        assert (255, 48, 48, 255) not in img._layer.get_flattened_data()


def test_credentials_are_made_once(app):
    w = WifiWatch(app, FakeNM())
    ssid, psk = w.credentials()
    assert ssid.startswith("Dotstage-")
    assert len(ssid) <= 16 and len(psk) >= 8
    assert WifiWatch(app, FakeNM()).credentials() == (ssid, psk)


def test_api_validates_and_only_touches_saved_wifi(app):
    class Nm(FakeNM):
        added = []

        def saved(self):
            return [{"name": "Home", "priority": 10}]

        def add(self, ssid, password, priority=10):
            self.added.append((ssid, password))

        def delete(self, name):
            self.log.append(("delete", name))

    app.wifi = WifiWatch(app, Nm())
    c = TestClient(create_api(app))
    c.post("/api/setup", json={"password": "secret123"})
    assert c.get("/api/wifi").json()["saved"] == [{"name": "Home", "priority": 10}]
    assert c.post("/api/wifi", json={"ssid": "Cafe", "password": "short", "connect": False}).status_code == 422
    assert c.post("/api/wifi", json={"ssid": "x" * 33}).status_code == 422
    assert c.post("/api/wifi", json={"ssid": "Cafe", "password": "", "connect": False}).status_code == 200
    assert Nm.added == [("Cafe", "")]
    assert c.delete(f"/api/wifi/{HOTSPOT}").status_code == 404
    assert c.delete("/api/wifi/Wired connection 1").status_code == 404
    assert c.delete("/api/wifi/Home").status_code == 200 and app.wifi.nm.log == [("delete", "Home")]


def test_api_without_networkmanager(app):
    c = TestClient(create_api(app))
    c.post("/api/setup", json={"password": "secret123"})
    if not app.wifi.enabled:  # Windows/macOS/CI
        assert c.get("/api/wifi").json()["available"] is False
        assert c.post("/api/wifi", json={"ssid": "Cafe", "connect": False}).status_code == 400


def test_status_prefers_a_real_connection_over_the_hotspot():
    nm = FakeNmcli({
        ("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"):
            f"wlan0:wifi:connected:{HOTSPOT}\neth0:ethernet:connected:Wired connection 1\n",
        ("-g", "IP4.ADDRESS", "device", "show", "eth0"): "192.168.1.9/24\n",
    })
    assert nm.status() == {"mode": "ethernet", "ssid": "", "ip": "192.168.1.9", "device": "eth0", "hotspot": True}


def test_cable_closes_the_hotspot(app, monkeypatch):
    monkeypatch.setattr(wifi, "_uptime", lambda: 9999)
    nm = FakeNM()
    w = WifiWatch(app, nm)
    asyncio.run(w.step(0))
    asyncio.run(w.step(GRACE))
    assert nm.log[-1][0] == "on"
    nm.status_value = {"mode": "ethernet", "ssid": "", "ip": "192.168.1.9", "device": "eth0", "hotspot": True}
    asyncio.run(w.step(GRACE + 10))
    assert nm.log[-1] == ("off",)


def test_hotspot_closes_after_max_even_with_a_phone_on_it(app, monkeypatch):
    monkeypatch.setattr(wifi, "_uptime", lambda: 9999)
    nm = FakeNM()
    nm.n_clients = 1  # a phone that remembers the hotspot keeps rejoining
    w = WifiWatch(app, nm)
    asyncio.run(w.step(0))
    asyncio.run(w.step(GRACE))
    asyncio.run(w.step(GRACE + MAX_HOTSPOT - 1))
    assert nm.log[-1][0] == "on"
    asyncio.run(w.step(GRACE + MAX_HOTSPOT))
    assert nm.log[-1] == ("off",)


def test_no_hotspot_without_dnsmasq(monkeypatch):
    nm = FakeNmcli({("-t", "-f", "DEVICE,TYPE", "device"): "wlan0:wifi\n"})
    monkeypatch.setattr(wifi.shutil, "which", lambda name: None)
    monkeypatch.setattr(wifi.Path, "exists", lambda self: False)
    with pytest.raises(wifi.WifiError, match="dnsmasq"):
        nm.hotspot_on("Dotstage-x", "abcdefghjk")
    assert not any("up" in c for c in nm.calls)


def test_replacing_a_network_never_deletes_it_first():
    class Failing(FakeNmcli):
        def run(self, *args, timeout=30):
            if args[:2] == ("connection", "add"):
                self.calls.append(args)
                raise wifi.WifiError("Insufficient privileges")
            return super().run(*args, timeout=timeout)

    saved = {("-t", "-f", "NAME,TYPE,AUTOCONNECT-PRIORITY", "connection", "show"): "Blacky:802-11-wireless:0\n"}
    nm = Failing(dict(saved))
    with pytest.raises(wifi.WifiError):
        nm.add("Blacky", "newpassword")
    assert not any(c[:2] == ("connection", "delete") for c in nm.calls)  # the old profile is untouched

    nm = FakeNmcli(dict(saved))
    nm.add("Blacky", "newpassword")
    ops = [c[:3] for c in nm.calls if c[0] == "connection"]
    assert ops == [("connection", "add", "type"), ("connection", "delete", "Blacky"),
                   ("connection", "modify", "Blacky (new)")]


def test_a_restart_keeps_the_open_hotspot(app):
    nm = FakeNM()
    nm.hotspot_on("x", "y")
    w = WifiWatch(app, nm)  # Dotstage restarted, the Pi has been up for hours
    nm.log.clear()

    async def run():
        await w.step(50_000)
        await w.step(50_010)
        assert nm.log == []
        await w.step(50_000 + RETRY + 1)
        assert nm.log == [("off",)]  # nobody on it: closed after the usual time

    asyncio.run(run())


def test_a_hotspot_error_goes_away_once_connected(app):
    nm = FakeNM()
    nm.status_value = {"mode": "wifi", "ssid": "Home", "ip": "192.168.1.23", "device": "wlan0"}
    w = WifiWatch(app, nm)
    w.error = "Hotspot: no Wi-Fi device"
    asyncio.run(w.step(0))
    assert w.error == ""
    w.error = "Cafe: wrong password"
    asyncio.run(w.step(10))
    assert w.error == "Cafe: wrong password"
