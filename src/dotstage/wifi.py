"""Wi-Fi via NetworkManager (nmcli): saved networks, scanning, the IP on the matrix and a setup
hotspot when no known network is in reach.

Dotstage runs as the user "dotstage"; the installer's polkit rule lets it change networks (reading the
state needs no rights). Without nmcli (Windows, macOS, other Linux setups) all of this stays off.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .nodes import REGISTRY, from_dict

if TYPE_CHECKING:
    from .app import App

log = logging.getLogger(__name__)

HOTSPOT = "dotstage-hotspot"  # name of NetworkManager's connection for the setup hotspot
HOTSPOT_IP = "10.42.0.1"  # NetworkManager's address for "shared" connections
GRACE = 60  # seconds without a network before the hotspot opens (booting + joining takes a while)
RETRY = 300  # seconds of hotspot without anyone on it before trying the known networks again
# even with someone on it: a phone that remembers the hotspot and rejoins it must not keep the Pi
# off the home network forever
MAX_HOTSPOT = 900
POLL = 10
POLL_ONLINE = 30  # nothing to wait for
IP_SECONDS = 10  # how long the address stays on the matrix
PSK_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"  # nothing that reads ambiguously on a matrix


class WifiError(Exception):
    pass


def split_terse(line: str) -> list[str]:
    """One line of `nmcli -t` output: fields split at ':', with '\\:' and '\\\\' escaped."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out, cur = [*out, cur], ""
        else:
            cur += ch
    return [*out, cur]


class NetworkManager:
    """Thin nmcli wrapper; tests replace run()."""

    def available(self) -> bool:
        return sys.platform.startswith("linux") and shutil.which("nmcli") is not None

    def run(self, *args: str, timeout: float = 30) -> str:
        try:
            p = subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise WifiError(str(exc)) from None
        if p.returncode:
            raise WifiError((p.stderr or p.stdout).strip().removeprefix("Error: ") or f"nmcli failed ({p.returncode})")
        return p.stdout

    def rows(self, *args: str) -> list[list[str]]:
        return [split_terse(line) for line in self.run("-t", *args).splitlines() if line]

    def wifi_device(self) -> str | None:
        return next((d for d, typ, *_ in self.rows("-f", "DEVICE,TYPE", "device") if typ == "wifi"), None)

    def status(self) -> dict[str, Any]:
        """{"mode": "wifi" | "ethernet" | "hotspot" | "offline", "ssid", "ip", "device", "hotspot": bool}.
        A real connection wins over the hotspot, which is then still reported (to close it)."""
        devices = self.rows("-f", "DEVICE,TYPE,STATE,CONNECTION", "device")
        up = [(d, typ, conn) for d, typ, state, conn in devices if typ in ("wifi", "ethernet") and state == "connected"]
        hotspot = next((d for d, _, conn in up if conn == HOTSPOT), "")
        for dev, typ, conn in [u for u in up if u[2] != HOTSPOT] + [u for u in up if u[2] == HOTSPOT]:
            ip = self.run("-g", "IP4.ADDRESS", "device", "show", dev).split("|")[0].strip().split("/")[0]
            mode = "hotspot" if conn == HOTSPOT else typ
            return {"mode": mode, "ssid": conn if typ == "wifi" else "", "ip": ip, "device": dev,
                    "hotspot": bool(hotspot)}
        wifi = next((d for d, typ, *_ in devices if typ == "wifi"), "")
        return {"mode": "offline", "ssid": "", "ip": "", "device": wifi, "hotspot": False}

    def clients(self, device: str) -> int:
        """Devices on the hotspot (iw if installed, else the neighbor table)."""
        try:
            out = subprocess.run(["iw", "dev", device, "station", "dump"], capture_output=True, text=True,
                                 timeout=5, check=True).stdout
            return out.count("Station ")
        except (OSError, subprocess.SubprocessError):
            out = subprocess.run(["ip", "-4", "neigh", "show", "dev", device], capture_output=True, text=True,
                                 timeout=5, check=False).stdout
            return sum(any(s in line for s in ("REACHABLE", "STALE", "DELAY")) for line in out.splitlines())

    def saved(self) -> list[dict[str, Any]]:
        return [{"name": name, "priority": int(prio or 0)}
                for name, typ, prio in self.rows("-f", "NAME,TYPE,AUTOCONNECT-PRIORITY", "connection", "show")
                if typ == "802-11-wireless" and name != HOTSPOT]

    def scan(self) -> list[dict[str, Any]]:
        best: dict[str, dict[str, Any]] = {}
        for ssid, signal, security in self.rows("-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                                                "--rescan", "auto"):
            if ssid and int(signal or 0) > best.get(ssid, {}).get("signal", -1):
                best[ssid] = {"ssid": ssid, "signal": int(signal or 0), "open": security in ("", "--")}
        return sorted(best.values(), key=lambda n: -n["signal"])

    def add(self, ssid: str, password: str, priority: int = 10) -> None:
        """Save a network; one with the same name is replaced only once the new one exists, so a
        failed add (wrong rights, bad password) never loses the network the Pi depends on."""
        exists = any(n["name"] == ssid for n in self.saved())
        name = f"{ssid} (new)" if exists else ssid
        sec = ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password] if password else []
        self.run("connection", "add", "type", "wifi", "con-name", name, "ifname", self.wifi_device() or "*",
                 "ssid", ssid, "connection.autoconnect-priority", str(priority), *sec)
        if exists:
            self.run("connection", "delete", ssid)
            self.run("connection", "modify", name, "connection.id", ssid)

    def connect(self, name: str) -> None:
        self.run("connection", "up", name, timeout=60)

    def delete(self, name: str) -> None:
        self.run("connection", "delete", name)

    def hotspot_on(self, ssid: str, psk: str) -> None:
        dev = self.wifi_device()
        if not dev:
            raise WifiError("no Wi-Fi device")
        if not (shutil.which("dnsmasq") or Path("/usr/sbin/dnsmasq").exists()):
            # NetworkManager's "shared" mode hands out addresses with dnsmasq
            raise WifiError("dnsmasq-base is not installed: phones could join but would get no address")
        settings = ["ssid", ssid, "wifi-sec.psk", psk]
        if any(name == HOTSPOT for name, *_ in self.rows("-f", "NAME", "connection", "show")):
            self.run("connection", "modify", HOTSPOT, *settings)
        else:
            # WPA2 with CCMP and without PMF: what the Pi's Broadcom chip runs reliably as an access point
            self.run("connection", "add", "type", "wifi", "ifname", dev, "con-name", HOTSPOT, "autoconnect", "no",
                     "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg", "ipv4.method", "shared",
                     "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn", "wifi-sec.pairwise", "ccmp",
                     "wifi-sec.group", "ccmp", "wifi-sec.pmf", "disable", *settings)
        self.run("connection", "up", HOTSPOT, timeout=60)

    def hotspot_off(self) -> None:
        self.run("connection", "down", HOTSPOT)


def _uptime() -> float:
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError):
        return 0.0


def ip_scene(size: tuple[int, int], title: str, ip: str) -> dict:
    w, h = size
    big = "6x10" if h >= 64 else "5x7"
    chars = 15 if "{" in ip else len(ip)  # a placeholder: room for the longest IPv4 address
    return {"type": "scene", "name": "IP address", "children": [
        {"type": "scrolling_text", "text": title, "font": big, "x": 2, "y": h // 2 - 9, "w": w - 4, "h": 8 if h < 64 else 10,
         "speed": 20, "color": "#3ee58e"},
        {"type": "text", "text": ip, "font": "4x6" if chars * 5 > w else "5x7", "x": w // 2, "y": h // 2 + 2,
         "align": "center", "color": "#ffffff"},
    ]}


def hotspot_scene(size: tuple[int, int], ssid: str, psk: str) -> dict:
    """QR code to join (left, or top on square panels) and name/password/address as text."""
    w, h = size
    info = f"WLAN {ssid}  PW {psk}  http://{HOTSPOT_IP}"
    qr = "qr_code" in REGISTRY  # the widgets mod; without it only the text
    join = f"WIFI:T:WPA;S:{ssid};P:{psk};;"
    if h >= 64 and qr:
        return {"type": "scene", "name": "Wi-Fi setup", "children": [
            {"type": "qr_code", "text": join, "x": 0, "y": 0, "w": w, "h": h - 20},
            {"type": "scrolling_text", "text": info, "font": "5x7", "x": 1, "y": h - 18, "w": w - 2, "h": 8, "speed": 18},
            {"type": "text", "text": HOTSPOT_IP, "font": "4x6", "x": w // 2, "y": h - 8, "align": "center", "color": "#ffb224"},
        ]}
    left = min(h, w // 2) if qr else 0
    children = [{"type": "qr_code", "text": join, "x": 0, "y": 0, "w": left, "h": h}] if qr else []
    return {"type": "scene", "name": "Wi-Fi setup", "children": [*children,
        {"type": "text", "text": "WLAN", "font": "5x7", "x": left + (w - left) // 2, "y": 1, "align": "center",
         "color": "#ffb224"},
        {"type": "scrolling_text", "text": info, "font": "5x7", "x": left + 1, "y": h // 2 - 4, "w": w - left - 2,
         "h": 8, "speed": 18},
        *([{"type": "text", "text": HOTSPOT_IP, "font": "4x6", "x": left + (w - left) // 2, "y": h - 7,
            "align": "center", "color": "#7a7f88"}] if w - left >= 40 else []),
    ]}


class WifiWatch:
    """Every POLL (or POLL_ONLINE) seconds: publish wifi.* data, show a new address, open/close the setup hotspot."""

    def __init__(self, app: App, nm: NetworkManager | None = None):
        self.app = app
        self.nm = nm or NetworkManager()
        self.enabled = self.nm.available()
        self.status: dict[str, Any] = {"mode": "offline", "ssid": "", "ip": "", "device": ""}
        self.last_scan: list[dict[str, Any]] = []  # from before the hotspot: it can't scan while it sends
        self.error = ""
        self._ip_shown: str | None = None
        self._offline_since: float | None = None
        self._hotspot_since: float | None = None
        self._overlay = None
        self._overlay_src: dict | None = None
        self._overlay_kind = ""

    def credentials(self) -> tuple[str, str]:
        """Hotspot name and password, made once per device and kept in the secret store."""
        store = self.app.secrets
        psk = store.get("wifi_hotspot_psk")
        if not psk:
            psk = "".join(secrets.choice(PSK_CHARS) for _ in range(10))
            store.set("wifi_hotspot_psk", psk)
        return f"Dotstage-{socket.gethostname()}"[:16], psk  # short: the join QR code must fit in 32 px

    async def run(self) -> None:
        if not self.enabled:
            return
        while True:
            try:
                await self.step(time.monotonic())
            except Exception:  # nmcli hiccups must not end the watch
                log.exception("wifi watch failed")
            await asyncio.sleep(POLL if self.status["mode"] in ("offline", "hotspot") else POLL_ONLINE)

    async def step(self, now: float) -> None:
        st = await asyncio.to_thread(self.nm.status)
        self.status = st
        online = st["mode"] not in ("offline", "hotspot")
        self.app.ctx.data.update({"wifi.mode": st["mode"], "wifi.ssid": st["ssid"], "wifi.ip": st["ip"],
                                  "wifi.network": (st["ssid"] or "LAN") if online else "",
                                  "wifi.hotspot_ssid": self.credentials()[0]})
        settings = self.app.settings
        if st["mode"] != "offline" and self.error.startswith("Hotspot:"):
            self.error = ""  # solved; errors of a network you chose stay
        if st.get("hotspot") and st["mode"] != "hotspot":  # e.g. a cable got plugged in: not needed anymore
            log.info("wifi: connected (%s), closing the setup hotspot", st["mode"])
            await asyncio.to_thread(self.nm.hotspot_off)
        if st["mode"] == "hotspot":
            idle = await asyncio.to_thread(self.nm.clients, st["device"]) == 0
            if self._hotspot_since is None:  # open since before Dotstage restarted
                self._hotspot_since = now
            age = now - self._hotspot_since
            if not settings.wifi_hotspot or age >= MAX_HOTSPOT or (idle and age >= RETRY):
                log.info("wifi: closing the setup hotspot, trying the known networks")
                await asyncio.to_thread(self.nm.hotspot_off)
                self._offline_since = now
                self._hide()
            else:
                self._show(self._hotspot(), 3600, "setup")
            return
        if st["mode"] != "offline":
            self._offline_since = None
            self._hide()
            if st["ip"] != self._ip_shown:
                # after a reboot or a change of network, not when Dotstage itself restarts
                if settings.show_ip and (self._ip_shown is not None or _uptime() < 300):
                    title = st["ssid"] or "LAN"
                    self._show(self._screen("ip-address", ip_scene(self._size(), title, st["ip"])), IP_SECONDS)
                self._ip_shown = st["ip"]
            return
        self._ip_shown = ""
        if self._offline_since is None:
            self._offline_since = now
        if settings.wifi_hotspot and st["device"] and now - self._offline_since >= GRACE:
            try:
                self.last_scan = await asyncio.to_thread(self.nm.scan) or self.last_scan
            except WifiError:
                pass
            log.info("wifi: no known network, opening the setup hotspot")
            try:
                await asyncio.to_thread(self.nm.hotspot_on, *self.credentials())
                self._show(self._hotspot(), 3600, "setup")
            except WifiError as exc:
                self.error = f"Hotspot: {exc}"
                log.warning("wifi: hotspot failed: %s", exc)
            self._hotspot_since = now
            self._offline_since = now  # failed: try again after another GRACE

    def _size(self) -> tuple[int, int]:
        return (self.app.display.width, self.app.display.height)

    def _screen(self, screen: str, built_in: dict) -> dict:
        """Your own scene with this id (System -> Screens) if there is one, else the built-in look."""
        own = self.app.scenes.scenes.get(screen)
        return own.model_dump() if own else built_in

    def _hotspot(self) -> dict:
        ssid, psk = self.credentials()
        self.app.ctx.data["wifi.hotspot_password"] = psk  # only while the hotspot is open
        return self._screen("wifi-setup", hotspot_scene(self._size(), ssid, psk))

    def _show(self, scene: dict, seconds: float, kind: str = "") -> None:
        scenes = self.app.scenes
        if scene != self._overlay_src:  # the same object keeps playing; a new one starts over
            self._overlay, self._overlay_src = from_dict(scene), scene
        self._overlay_kind = kind
        scenes.show_overlay(self._overlay, seconds, time.monotonic())

    def _hide(self) -> None:
        self.app.ctx.data.pop("wifi.hotspot_password", None)
        if self._overlay is not None and self._overlay_kind == "setup":
            self.app.scenes.hide_overlay(self._overlay)
            self._overlay = self._overlay_src = None

    async def connect_later(self, name: str, delay: float = 1.5) -> None:
        """Switch networks after the HTTP answer went out: the hotspot the browser uses goes away."""
        await asyncio.sleep(delay)
        try:
            await asyncio.to_thread(self.nm.connect, name)
            self.error = ""
        except WifiError as exc:
            self.error = f"{name}: {exc}"  # stays visible after the hotspot comes back
            log.warning("wifi: connecting to %r failed: %s", name, exc)
