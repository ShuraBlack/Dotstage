import asyncio
import json
import sys
import time
import urllib.error
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods_builtin import fritzbox
from dotstage.mods_builtin.fritzbox import Calls, number_key, parse_soap, status_values
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# Fritz!Box call monitor lines (port 1012): incoming answered, incoming missed, outgoing
RING = "11.12.26 14:21:05;RING;0;01701234567;0301234567;SIP0;\r\n"
ANSWERED = ["11.12.26 14:21:09;CONNECT;0;10;01701234567;\r\n", "11.12.26 14:23:40;DISCONNECT;0;151;\r\n"]
MISSED = ["11.12.26 15:02:00;RING;1;;0301234567;SIP0;\r\n", "11.12.26 15:02:20;DISCONNECT;1;0;\r\n"]
OUTGOING = "11.12.26 16:00:00;CALL;2;10;0301234567;0891234567;SIP0;\r\n"

# UPnP IGD answers (port 49000, /igdupnp/control/...) of a FRITZ!Box 7590 on VDSL
ENV = ('<?xml version="1.0"?>\n<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
       's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">\n<s:Body>\n{}\n</s:Body>\n</s:Envelope>\n')
SOAP = {
    "GetStatusInfo": '<u:GetStatusInfoResponse xmlns:u="urn:schemas-upnp-org:service:WANIPConnection:1">\n'
        '<NewConnectionStatus>Connected</NewConnectionStatus>\n<NewLastConnectionError>ERROR_NONE'
        '</NewLastConnectionError>\n<NewUptime>286374</NewUptime>\n</u:GetStatusInfoResponse>',
    "GetCommonLinkProperties": '<u:GetCommonLinkPropertiesResponse xmlns:u="urn:schemas-upnp-org:service:'
        'WANCommonInterfaceConfig:1">\n<NewWANAccessType>DSL</NewWANAccessType>\n<NewLayer1UpstreamMaxBitRate>'
        '40000000</NewLayer1UpstreamMaxBitRate>\n<NewLayer1DownstreamMaxBitRate>116790000'
        '</NewLayer1DownstreamMaxBitRate>\n<NewPhysicalLinkStatus>Up</NewPhysicalLinkStatus>\n'
        '</u:GetCommonLinkPropertiesResponse>',
    "GetAddonInfos": '<u:GetAddonInfosResponse xmlns:u="urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1">\n'
        '<NewByteSendRate>987500</NewByteSendRate>\n<NewByteReceiveRate>6075000</NewByteReceiveRate>\n'
        '<NewPacketSendRate>0</NewPacketSendRate>\n<NewPacketReceiveRate>0</NewPacketReceiveRate>\n'
        '<NewTotalBytesSent>1386119237</NewTotalBytesSent>\n<NewTotalBytesReceived>3612784103'
        '</NewTotalBytesReceived>\n<NewAutoDisconnectTime>0</NewAutoDisconnectTime>\n<NewIdleDisconnectTime>0'
        '</NewIdleDisconnectTime>\n<NewDNSServer1>217.237.150.188</NewDNSServer1>\n<NewDNSServer2>'
        '217.237.148.102</NewDNSServer2>\n<NewVoipDNSServer1>217.237.150.188</NewVoipDNSServer1>\n'
        '<NewVoipDNSServer2>217.237.148.102</NewVoipDNSServer2>\n<NewUpnpControlEnabled>0'
        '</NewUpnpControlEnabled>\n<NewRoutedBridgedModeBoth>1</NewRoutedBridgedModeBoth>\n'
        '<NewX_AVM_DE_WANAccessType>DSL</NewX_AVM_DE_WANAccessType>\n</u:GetAddonInfosResponse>',
    "GetExternalIPAddress": '<u:GetExternalIPAddressResponse xmlns:u="urn:schemas-upnp-org:service:'
        'WANIPConnection:1">\n<NewExternalIPAddress>203.0.113.42</NewExternalIPAddress>\n'
        '</u:GetExternalIPAddressResponse>',
}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["fritzbox"].loaded, app.mods.mods["fritzbox"].error
    return app


def test_number_key():
    for n in ("+49 170 1234567", "0049 170 1234567", "0170/1234567", "01701234567"):
        assert number_key(n) == "01701234567"
    assert number_key("+43 1 234") == "00431234" and number_key("") == ""


def test_calls():
    c, now = Calls(), time.time()
    assert c.feed(RING, now) and c.values({}, "en", now)["ringing"]
    assert not any(c.feed(line, now) for line in ANSWERED)
    v = c.values({"01701234567": "Anna"}, "en", now)
    assert (v["ringing"], v["who"], v["caller"], v["callee"], v["missed"]) == (False, "Anna", "01701234567", "0301234567", 0)
    assert v["time"] == time.strftime("%H:%M", time.localtime(now))
    for line in MISSED:
        c.feed(line, now)
    assert c.values({}, "de", now)["missed"] == 1 and c.values({}, "de", now)["who"] == "Unterdrückt"
    # the answering machine (extension 40) took it: still missed; outgoing calls change nothing
    for line in (RING.replace(";0;", ";3;", 1), "x;CONNECT;3;40;01701234567;", "x;DISCONNECT;3;20;", OUTGOING, "junk"):
        c.feed(line, now)
    assert c.values({}, "en", now)["missed"] == 2
    c.feed(RING, now)
    c.feed("x;CONNECT;0;40;01701234567;", now)
    assert not c.values({}, "en", now)["ringing"]  # the machine is recording, nothing rings
    c.feed("x;DISCONNECT;0;20;", now)
    assert c.values({}, "en", now)["missed"] == 3
    assert c.values({}, "en", now + 86400)["missed"] == 0  # a new day


def test_status():
    out = status_values({k: v for a in SOAP.values() for k, v in parse_soap(ENV.format(a).encode()).items()})
    assert out == {"online": True, "color": "#3ddc97", "down": 48.6, "up": 7.9, "down_max": 117, "up_max": 40,
                   "down_pct": 42, "up_pct": 20}
    off = status_values({"NewConnectionStatus": "Disconnected", "NewByteReceiveRate": "x"})
    assert not off["online"] and off["down"] == 0 and off["down_pct"] == 0
    with pytest.raises(ValueError, match="DTD"):
        parse_soap(b'<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')


def test_status_fetch(app, monkeypatch):
    calls = []

    def fake_get(url, headers, timeout, data):
        action = headers["SOAPACTION"].strip('"').rpartition("#")[2]
        calls.append((url.rpartition("/")[2], action))
        assert f"<u:{action} " in data.decode()
        return ENV.format(SOAP[action]).encode()

    monkeypatch.setattr(sys.modules[SERVICE_TYPES["fritzbox"].__module__], "_get", fake_get)
    out = asyncio.run(SERVICE_TYPES["fritzbox"](id="fritzbox", external_ip=True).fetch())
    assert out["online"] and out["down"] == 48.6 and out["ip"] == "203.0.113.42"
    assert ("WANIPConn1", "GetExternalIPAddress") in calls and ("WANCommonIFC1", "GetAddonInfos") in calls

    def refused(url, *_):
        raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)

    monkeypatch.setattr(sys.modules[SERVICE_TYPES["fritzbox"].__module__], "_get", refused)
    with pytest.raises(ConnectionError, match="UPnP"):
        asyncio.run(SERVICE_TYPES["fritzbox"](id="fritzbox").fetch())


def test_call_monitor_connection(app, monkeypatch):
    """A local stand-in for the box's port 1012: a RING pops up a notification and sets ringing."""
    async def run():
        clients = []

        async def serve(reader, writer):
            clients.append(writer)

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        monkeypatch.setattr(sys.modules[SERVICE_TYPES["fritzbox_calls"].__module__], "CALL_PORT",
                            server.sockets[0].getsockname()[1])
        svc = SERVICE_TYPES["fritzbox_calls"](id="calls", host="127.0.0.1", names={"+49 170 1234567": "Anna"},
                                              lang="de")
        assert not (await svc.fetch())["ringing"]
        for _ in range(100):
            if clients:
                break
            await asyncio.sleep(0.02)
        clients[0].write(RING.encode())
        await clients[0].drain()
        for _ in range(100):
            if (await svc.fetch())["ringing"]:
                break
            await asyncio.sleep(0.02)
        out = await svc.fetch()
        app.ctx.data["calls.ringing"] = True  # published by the ServiceManager
        clients[0].close()  # the box goes away while it rings
        for _ in range(100):
            if not app.ctx.data["calls.ringing"]:
                break
            await asyncio.sleep(0.02)
        assert app.ctx.data["calls.ringing"] is False
        svc._listener.cancel()
        server.close()
        return out

    out = asyncio.run(run())
    assert out["ringing"] and out["who"] == "Anna"
    assert app.notifications.items[0]["title"] == "Anruf: Anna"
    assert app.notifications.items[0]["text"] == "01701234567"


def test_templates_render(app):
    demo = json.loads((Path(fritzbox.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("fritzbox/")}
            assert set(tpls) == {"fritzbox/call", "fritzbox/internet"}
            for ringing in (True, False):
                for tpl in tpls.values():
                    scene = app.scenes.parse_dict(tpl)
                    scene.tick(0, Context(data={**demo, "fritzbox_calls.ringing": ringing}), size)
                    assert scene._layer.getbbox()
