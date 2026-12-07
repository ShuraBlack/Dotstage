import asyncio
import io
import json
import urllib.error
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import parcels
from dotstage.mods_builtin.parcels import parse_shipment
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


def _response(number, code, status, eta=None):
    """One api-eu.dhl.com/track/shipments answer (trimmed real sample)."""
    shipment = {
        "id": number, "service": "parcel-de",
        "origin": {"address": {"countryCode": "DE"}}, "destination": {"address": {"countryCode": "DE"}},
        "status": {"timestamp": "2026-12-05T09:12:00", "location": {"address": {"addressLocality": "Berlin"}},
                   "statusCode": code, "status": status, "description": status},
        "details": {"product": {"productName": "DHL PAKET"}}, "events": [],
    }
    if eta:
        shipment["estimatedTimeOfDelivery"] = eta
    return {"shipments": [shipment], "possibleAdditionalShipmentsUrl": []}


RESPONSES = {
    "00340434161094042557": _response("00340434161094042557", "transit", "Die Sendung wurde im Start-Paketzentrum bearbeitet.",
                                      "2026-12-08T10:00:00+01:00"),
    "JJD000390007878971231": _response("JJD000390007878971231", "delivered", "Die Sendung wurde zugestellt."),
    "CA123456789DE": _response("CA123456789DE", "failure", "Zustellung nicht möglich."),
}


def test_parse_shipment():
    row = parse_shipment(RESPONSES["00340434161094042557"], "Shoes")
    assert row == {"label": "Shoes", "status": "On the way", "status_code": "transit", "eta": "Tue 12/08",
                   "color": "#ffb224"}
    assert parse_shipment(RESPONSES["00340434161094042557"], "Shoes", "de")["eta"] == "Di 08.12."
    assert parse_shipment(RESPONSES["JJD000390007878971231"], "x", "de")["status"] == "Zugestellt"
    odd = parse_shipment({"shipments": [{"status": {"statusCode": "lost-in-space"}}]}, "x")
    assert (odd["status_code"], odd["eta"]) == ("unknown", "")
    assert parse_shipment(None, "x")["status_code"] == "unknown"


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["parcels"].loaded, app.mods.mods["parcels"].error
    return app


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        number = url.rsplit("=", 1)[1]
        if number not in RESPONSES:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b"{}"))
        return RESPONSES[number]

    async def no_sleep(_):
        pass

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    svc = SERVICE_TYPES["parcels"](id="parcels", api_key="secret", parcels={
        "JJD000390007878971231": "Coffee", " 0034 0434 1610 9404 2557 ": "Shoes", "ca123456789de": "",
        "123456789012": "Missing"})
    assert list(svc.parcels) == ["JJD000390007878971231", "00340434161094042557", "CA123456789DE", "123456789012"]
    out = asyncio.run(svc.fetch())
    assert calls[1] == ("https://api-eu.dhl.com/track/shipments?trackingNumber=00340434161094042557",
                        {"DHL-API-Key": "secret", "Accept": "application/json"})
    assert [(p["label"], p["status_code"]) for p in out["_items"]] == [
        ("6789DE", "failure"), ("Shoes", "transit"), ("Missing", "unknown"), ("Coffee", "delivered")]
    assert (out["count"], out["delivered_count"], out["next"]) == (3, 1, "6789DE: Problem")

    async def unauthorized(url, headers=None, timeout=10):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, io.BytesIO(b"{}"))

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(unauthorized))
    with pytest.raises(urllib.error.HTTPError):
        asyncio.run(svc.fetch())
    with pytest.raises(ValueError, match="API key"):
        asyncio.run(SERVICE_TYPES["parcels"](id="parcels").fetch())


@pytest.mark.parametrize("number", ["abc", "00340434/../x", "JJD0003900?x=1", "A" * 41])
def test_rejects_bad_tracking_numbers(number):
    with pytest.raises(ValueError):
        SERVICE_TYPES["parcels"](id="parcels", parcels={number: ""})


def test_daily_limit():
    many = {f"00340434{i:012d}": "" for i in range(6)}
    with pytest.raises(ValueError, match="250"):
        SERVICE_TYPES["parcels"](id="parcels", parcels=many)  # 6 x 48 = 288 calls a day
    assert SERVICE_TYPES["parcels"](id="parcels", parcels=many, interval=3600).interval == 3600


def test_templates_render(app):
    data = json.loads((Path(parcels.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("parcels/")}
            assert set(tpls) == {"parcels/parcels"}
            for d in (data, {}):
                scene = app.scenes.parse_dict(tpls["parcels/parcels"])
                scene.tick(0, Context(data=d), size)
                assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["parcels/parcels"]["name"] == "Pakete"
