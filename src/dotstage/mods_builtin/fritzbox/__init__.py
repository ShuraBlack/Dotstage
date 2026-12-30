"""AVM Fritz!Box: incoming calls from the call monitor and the internet connection via UPnP.

Call monitor (`fritzbox_calls`): a TCP connection to port 1012 (switched on by dialing #96*5* on a
phone at the box) that stays open; the box sends one line per event:
  date;RING;id;caller;callee;SIP0;   date;CALL;id;extension;own;callee;SIP0;
  date;CONNECT;id;extension;number;  date;DISCONNECT;id;seconds;
Data: ringing, caller (number, empty = withheld), name (from the names list), who (name, number or
"withheld"), callee (own number called), time (HH:MM of the last incoming call), missed (today).
Every incoming call can also pop up as a Dotstage notification.

Status (`fritzbox`): the UPnP IGD actions on port 49000 (no password, needs "Transmit status
information over UPnP"). Data: online, color, down/up (Mbit/s now), down_max/up_max (link rate,
DSL: sync rate), down_pct/up_pct and, if switched on, ip (external IPv4).
"""

from __future__ import annotations

import asyncio
import math
import re
import socket
import time
import xml.etree.ElementTree as ET
from typing import Any, ClassVar

from PIL import Image, ImageDraw
from pydantic import Field, PrivateAttr, field_validator

from dotstage.i18n import Lang
from dotstage.nodes.decor import to_rgb
from dotstage.nodes.live import LiveNode, sprite

HOST = r"^[A-Za-z0-9.-]*$"  # host name or IPv4: goes into a URL or a socket
CALL_PORT = 1012
GREEN, RED = "#3ddc97", "#ff4d4d"
TEXTS = {"en": {"call": "Call", "withheld": "Withheld"}, "de": {"call": "Anruf", "withheld": "Unterdrückt"}}
SOAP = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
        '<u:{action} xmlns:u="urn:schemas-upnp-org:service:{service}:1"/></s:Body></s:Envelope>')
_listeners: dict[str, asyncio.Task] = {}  # service id -> its call monitor connection


def number_key(number: str) -> str:
    """'+49 170 1234567', '0049170…' and '0170/1234567' -> '01701234567' (digits, German national form)."""
    # shortcut: only +49 becomes a national number; other countries match only as entered in full
    n = re.sub(r"[^\d+]", "", number)
    n = "00" + n[1:] if n.startswith("+") else n
    return "0" + n[4:] if n.startswith("0049") else n


class Calls:
    """State of the call monitor; feed() takes one line and returns True for a new incoming call."""

    def __init__(self) -> None:
        self.ringing: set[str] = set()  # connection ids
        self.calls: dict[str, bool] = {}  # connection id of an incoming call -> answered by a person
        self.caller = self.callee = ""
        self.at = 0.0
        self.missed, self.day = 0, ""

    def feed(self, line: str, now: float) -> bool:
        p = line.strip().split(";")
        if len(p) < 4:
            return False
        kind, conn = p[1], p[2]
        if kind == "RING" and len(p) >= 5:
            self.ringing.add(conn)
            self.calls[conn] = False
            self.caller, self.callee, self.at = p[3], p[4], now
            return True
        if kind in ("CONNECT", "DISCONNECT"):
            self.ringing.discard(conn)
        if kind == "CONNECT" and conn in self.calls:
            # extensions 40-49 are the box's answering machines: a message is still a missed call
            self.calls[conn] = not re.fullmatch(r"4\d", p[3])
        elif kind == "DISCONNECT" and conn in self.calls and not self.calls.pop(conn):
            day = time.strftime("%Y-%m-%d", time.localtime(now))
            self.missed, self.day = (self.missed + 1 if day == self.day else 1), day
        return False

    def values(self, names: dict[str, str], lang: str, now: float) -> dict[str, Any]:
        name = names.get(number_key(self.caller), "") if self.caller else ""
        today = time.strftime("%Y-%m-%d", time.localtime(now)) == self.day
        return {
            "ringing": bool(self.ringing),
            "caller": self.caller, "name": name, "callee": self.callee,
            "who": (name or self.caller or TEXTS[lang]["withheld"]) if self.at else "",
            "time": time.strftime("%H:%M", time.localtime(self.at)) if self.at else "",
            "missed": self.missed if today else 0,
        }


def parse_soap(body: bytes) -> dict[str, str]:
    """SOAP answer -> {element name: text} of every element (namespaces dropped; the answers are flat)."""
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:  # the box is trusted like the LAN; no entity tricks anyway
        raise ValueError("unexpected DTD in the Fritz!Box answer")
    return {el.tag.rpartition("}")[2]: el.text or "" for el in ET.fromstring(body).iter()}


def status_values(r: dict[str, str]) -> dict[str, Any]:
    """Merged answers of GetStatusInfo, GetCommonLinkProperties, GetAddonInfos -> data keys."""
    def num(key: str) -> float:
        try:
            return float(r.get(key) or 0)
        except ValueError:
            return 0.0

    online = r.get("NewConnectionStatus") == "Connected"
    down, up = num("NewByteReceiveRate") * 8 / 1e6, num("NewByteSendRate") * 8 / 1e6
    down_max, up_max = num("NewLayer1DownstreamMaxBitRate") / 1e6, num("NewLayer1UpstreamMaxBitRate") / 1e6
    return {
        "online": online, "color": GREEN if online else RED,
        "down": round(down, 1), "up": round(up, 1), "down_max": round(down_max), "up_max": round(up_max),
        "down_pct": min(100, round(down / down_max * 100)) if down_max else 0,
        "up_pct": min(100, round(up / up_max * 100)) if up_max else 0,
    }


def _keepalive(sock: socket.socket | None) -> None:
    """The line is silent for hours: notice a rebooted box within ~2 minutes, not Linux' 2 hours."""
    if sock is None:
        return
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for opt, value in (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 20), ("TCP_KEEPCNT", 3)):
        if hasattr(socket, opt):  # Linux; Windows (development) keeps its defaults
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, opt), value)


GLOBE = ("...#####...", "..#..#..#..", ".#..#.#..#.", "#...#.#...#", "###########", "#...#.#...#", "###########",
         "#...#.#...#", ".#..#.#..#.", "..#..#..#..", "...#####...")
ROUTER = (".#.......#.", ".#.......#.", ".#.......#.", ".#.......#.", "###########", "#rrrrrrrrr#", "#rrrrrrrrr#",
          "###########")


class DataFlow(LiveNode):
    """Data between the internet (left) and your router (right): packets run faster and closer
    together the more of the line is in use; above download, below upload. Offline the line is cut.
    w/h of 0 = to the parent's edge."""

    service: str = "fritzbox"
    down_color: str = "#4da3ff"
    up_color: str = "#3ddc97"

    def render(self, size, now, data):
        w, h = size
        img = Image.new("RGBA", size)
        draw = ImageDraw.Draw(img)
        mid = h // 2
        online = data.get("online")
        a, b = 13, w - 14  # the line between both
        for key, color, y, way in (("down_pct", self.down_color, mid - 3, 1), ("up_pct", self.up_color, mid + 2, -1)):
            rgb, used = to_rgb(color), data.get(key) or 0
            draw.line((a, y, b, y), fill=(*rgb, 50))
            if not online or b - a < 6:
                continue
            gap, speed = 16 - round(min(used, 100) / 10), 6 + used * 0.4  # an idle line still shows a sign of life
            for i in range((b - a) // gap + 1):
                x = (i * gap + now * speed) % (b - a - 1)
                x = a + round(x if way > 0 else b - a - 2 - x)
                draw.rectangle((x, y - 1, x + 2, y + 1), fill=(*rgb, 255))
        sprite(draw, GLOBE, 0, mid - 6, {"#": "#6fa8dc" if online else "#4a4f5c"})
        sprite(draw, ROUTER, w - 11, mid - 5, {"#": "#c8d0dc", "r": "#c0392b"})
        for i in range(3):  # its lights
            lit = online and (i == 0 or math.sin(now * (7 + 4 * i)) > 0)
            draw.point((w - 9 + 2 * i, mid + 1), fill=(120, 255, 160, 255) if lit else (90, 20, 20, 255))
        if online is False:
            x = (a + b) // 2
            if now % 1.4 < 1:
                for d in (-1, 1):
                    draw.line((x - 3, mid - 3 * d, x + 3, mid + 3 * d), fill=(255, 77, 77, 255), width=2)
        return img


def setup(api) -> None:
    api.register_node("data_flow")(DataFlow)

    @api.register_service("fritzbox_calls")
    class FritzCallsService(api.Service):
        """Incoming calls from the Fritz!Box call monitor, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Shows **incoming calls** of your [FRITZ!Box](https://avm.de) as they ring, via its '
              'call monitor.\n\n- **Switch on the call monitor once:** dial `#96*5*` on a phone '
              'connected to the FRITZ!Box (`#96*4*` switches it off again).\n- **Host:** `fritz.box` '
              'or the box\'s IP address, e.g. `192.168.178.1`.\n- **Names:** phone number → name, e.g. '
              '`0301234567` → `Mum`; `+49…` and `0…` both match.\n- **Pop-up:** each call also appears '
              'as a Dotstage notification (0 seconds = only in the notification list).\n\nValues: '
              '`{fritzbox_calls.ringing}`, `{fritzbox_calls.who}` (name, number or *withheld*), '
              '`{fritzbox_calls.caller}`, `{fritzbox_calls.name}`, `{fritzbox_calls.callee}` (your '
              'number that was called), `{fritzbox_calls.time}` (last call) and '
              '`{fritzbox_calls.missed}` (missed today; calls the answering machine took count as '
              'missed). The connection stays open while the display is off, so no call is lost. '
              'Template: **Phone call**; in the playlist, the condition `fritzbox_calls.ringing` '
              '**set** shows it while the phone rings.',
            "de": 'Zeigt **eingehende Anrufe** deiner [FRITZ!Box](https://avm.de), während es klingelt, '
              'über den Anrufmonitor.\n\n- **Anrufmonitor einmal einschalten:** an einem Telefon an '
              'der FRITZ!Box `#96*5*` wählen (`#96*4*` schaltet ihn wieder aus).\n- **Host:** '
              '`fritz.box` oder die IP-Adresse der Box, z. B. `192.168.178.1`.\n- **Namen:** '
              'Telefonnummer → Name, z. B. `0301234567` → `Mama`; `+49…` und `0…` passen beide.\n'
              '- **Pop-up:** jeder Anruf erscheint auch als Dotstage-Benachrichtigung (0 Sekunden = '
              'nur in der Liste).\n\nWerte: `{fritzbox_calls.ringing}`, `{fritzbox_calls.who}` (Name, '
              'Nummer oder *Unterdrückt*), `{fritzbox_calls.caller}`, `{fritzbox_calls.name}`, '
              '`{fritzbox_calls.callee}` (deine angerufene Nummer), `{fritzbox_calls.time}` (letzter '
              'Anruf) und `{fritzbox_calls.missed}` (heute verpasst; Anrufe auf dem Anrufbeantworter '
              'zählen als verpasst). Die Verbindung bleibt offen, auch wenn das Display aus ist, so '
              'geht kein Anruf verloren. Vorlage: **Anruf**; in der Playlist zeigt die Bedingung '
              '`fritzbox_calls.ringing` **gesetzt** sie, solange es klingelt.',
        }

        host: str = Field("fritz.box", pattern=HOST, description="fritz.box or the box's IP address")
        names: dict[str, str] = Field(default_factory=dict, description="phone number -> name")
        notify: bool = Field(True, description="incoming calls also as Dotstage notifications")
        popup: float = Field(20, ge=0, le=600, description="pop-up seconds, 0 = only in the notification list")
        lang: Lang = Field("en", description="language of the call texts")
        interval: float = Field(1, ge=1)  # only copies the listener's state

        _calls: Calls = PrivateAttr(default_factory=Calls)
        _listener: Any = PrivateAttr(None)
        _task: Any = PrivateAttr(None)
        _error: str = PrivateAttr("")

        @field_validator("names")
        @classmethod
        def _check(cls, value: dict[str, str]) -> dict[str, str]:
            return {number_key(k): v.strip() for k, v in value.items() if number_key(k)}

        async def fetch(self) -> dict[str, Any]:
            task = asyncio.current_task()
            # like mqtt: the ServiceManager cancels "service-<id>" when the service is edited or deleted
            if task is not self._task and task.get_name() == f"service-{self.id}":
                self._task = task
                task.add_done_callback(lambda _: self._stop())
            if self._listener is None or self._listener.done():
                if not self.host:
                    raise ValueError("no Fritz!Box address")
                if (old := _listeners.pop(self.id, None)) is not None:  # e.g. edited while the display was off
                    old.cancel()
                self._listener = _listeners[self.id] = asyncio.create_task(self._listen(), name=f"fritzcall-{self.id}")
            if self._error:
                raise ConnectionError(self._error)
            return self._calls.values(self.names, self.lang, time.time())

        def _stop(self) -> None:
            # display off pauses services, but calls meanwhile must still count as missed
            # shortcut: a service deleted while the display is off keeps listening until the restart
            if api.brightness == 0 or self._listener is None:
                return
            if _listeners.get(self.id) is self._listener:
                del _listeners[self.id]
            self._listener.cancel()
            self._listener, self._task = None, None

        async def _listen(self) -> None:
            delay = 2
            while True:
                try:
                    reader, writer = await asyncio.wait_for(asyncio.open_connection(self.host, CALL_PORT), 10)
                except OSError as exc:  # also the timeout
                    self._error = (f"cannot reach {self.host}:{CALL_PORT} - call monitor on? Dial #96*5* "
                                   f"({str(exc) or type(exc).__name__})")
                    await asyncio.sleep(delay)
                    delay = min(delay * 2, 300)
                    continue
                _keepalive(writer.get_extra_info("socket"))
                self._error, delay = "", 2
                try:
                    while line := await reader.readline():
                        if self._calls.feed(line.decode("utf-8", "replace"), time.time()):
                            self._ring()
                except (OSError, ValueError):  # reset, or a line over 64 KB
                    pass
                finally:
                    writer.close()
                    self._calls.ringing.clear()  # what rang before the break never ends here
                    self._calls.calls.clear()
                    if f"{self.id}.ringing" in api.data:  # fetch() only reports the error from now on
                        api.data[f"{self.id}.ringing"] = False
                self._error = f"connection to {self.host}:{CALL_PORT} lost"
                await asyncio.sleep(delay)

        def _ring(self) -> None:
            if self.notify:
                v = self._calls.values(self.names, self.lang, time.time())
                text = v["caller"] if v["name"] else ""
                api.notify(f"{TEXTS[self.lang]['call']}: {v['who']}"[:200], text, GREEN, self.popup)

    @api.register_service("fritzbox")
    class FritzStatusService(api.Service):
        """Internet connection of a Fritz!Box via UPnP, see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Shows whether your [FRITZ!Box](https://avm.de) is **online** and how much it is '
              '**downloading and uploading** right now, without a password.\n\n- **Switch on once:** '
              'in the FRITZ!Box under **Home Network → Network → Network Settings** tick **Transmit '
              'status information over UPnP**.\n- **Host:** `fritz.box` or the box\'s IP address.\n- '
              '**External IP:** also fetch the public IPv4 address (anyone in the room can read it).\n\n'
              'Values: `{fritzbox.online}`, `{fritzbox.color}` (green/red), `{fritzbox.down}` and '
              '`{fritzbox.up}` (Mbit/s right now), `{fritzbox.down_max}` and `{fritzbox.up_max}` (link '
              'rate in Mbit/s, with DSL the sync rate), `{fritzbox.down_pct}` and `{fritzbox.up_pct}` '
              '(use of the link in %) and `{fritzbox.ip}`. Templates: **Internet** and **Data flow**.',
            "de": 'Zeigt, ob deine [FRITZ!Box](https://avm.de) **online** ist und wie viel sie gerade '
              '**herunter- und hochlädt**, ohne Passwort.\n\n- **Einmal einschalten:** in der FRITZ!Box '
              'unter **Heimnetz → Netzwerk → Netzwerkeinstellungen** **Statusinformationen über UPnP '
              'übertragen** anhaken.\n- **Host:** `fritz.box` oder die IP-Adresse der Box.\n- '
              '**Externe IP:** auch die öffentliche IPv4-Adresse holen (jeder im Raum kann sie '
              'lesen).\n\nWerte: `{fritzbox.online}`, `{fritzbox.color}` (grün/rot), `{fritzbox.down}` '
              'und `{fritzbox.up}` (Mbit/s gerade), `{fritzbox.down_max}` und `{fritzbox.up_max}` '
              '(Leitungsrate in Mbit/s, bei DSL die Sync-Rate), `{fritzbox.down_pct}` und '
              '`{fritzbox.up_pct}` (Auslastung in %) und `{fritzbox.ip}`. Vorlagen: **Internet** und **Datenfluss**.',
        }

        host: str = Field("fritz.box", pattern=HOST, description="fritz.box or the box's IP address")
        external_ip: bool = Field(False, description="also fetch the public IPv4 address")
        interval: float = Field(5, ge=2)

        async def _soap(self, path: str, service: str, action: str) -> dict[str, str]:
            url = f"http://{self.host}:49000/igdupnp/control/{path}"
            headers = {"Content-Type": 'text/xml; charset="utf-8"',
                       "SOAPACTION": f'"urn:schemas-upnp-org:service:{service}:1#{action}"'}
            try:
                body = await api.post_bytes(url, SOAP.format(action=action, service=service).encode(), headers, 5)
            except OSError as exc:  # HTTP errors too: the box answers 500/404 while UPnP status is off
                raise ConnectionError(f"no UPnP answer from {self.host}: is 'Transmit status information "
                                      f"over UPnP' on? ({exc})") from None
            return parse_soap(body)

        async def fetch(self) -> dict[str, Any]:
            if not self.host:
                raise ValueError("no Fritz!Box address")
            calls = [("WANIPConn1", "WANIPConnection", "GetStatusInfo"),
                     ("WANCommonIFC1", "WANCommonInterfaceConfig", "GetCommonLinkProperties"),
                     ("WANCommonIFC1", "WANCommonInterfaceConfig", "GetAddonInfos")]
            if self.external_ip:
                calls.append(("WANIPConn1", "WANIPConnection", "GetExternalIPAddress"))
            merged = {k: v for r in await asyncio.gather(*(self._soap(*c) for c in calls)) for k, v in r.items()}
            out = status_values(merged)
            if self.external_ip:
                out["ip"] = merged.get("NewExternalIPAddress", "")
            return out
