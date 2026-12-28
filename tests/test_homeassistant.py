import asyncio
from urllib.error import HTTPError

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin.homeassistant import parse_state
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES
from dotstage.services.base import dump_with_secrets

STATES = {
    "sensor.outdoor_temperature": {"entity_id": "sensor.outdoor_temperature", "state": "7.4", "attributes": {
        "unit_of_measurement": "°C", "friendly_name": "Outdoor temperature", "device_class": "temperature"}},
    "sensor.living_room_humidity": {"entity_id": "sensor.living_room_humidity", "state": "48",
                                    "attributes": {"unit_of_measurement": "%"}},
    "light.living_room": {"entity_id": "light.living_room", "state": "on",
                          "attributes": {"friendly_name": "Living room", "brightness": 180}},
    "sensor.broken": {"entity_id": "sensor.broken", "state": "unavailable", "attributes": {}},
}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["homeassistant"].loaded, app.mods.mods["homeassistant"].error
    return app


def test_parse_state():
    assert parse_state("21.5") == 21.5 and parse_state("-3") == -3 and isinstance(parse_state("3"), int)
    for text in ("on", "off", "unavailable", "unknown", "nan", "1e3", "", "2026-12-05"):
        assert parse_state(text) == text
    assert parse_state(None) is None


def test_fetch_publishes_states(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10, verify=True):
        calls.append((url, headers))
        assert verify is svc.verify_tls
        return STATES[url.rsplit("/", 1)[1]]

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["homeassistant"](
        id="homeassistant", base_url="http://ha.local:8123/", token="abc",
        entities=[" sensor.outdoor_temperature", "sensor.living_room_humidity", "light.living_room", "sensor.broken"])
    assert svc.interval == 30
    out = asyncio.run(svc.fetch())
    assert calls[0] == ("http://ha.local:8123/api/states/sensor.outdoor_temperature", {"Authorization": "Bearer abc"})
    assert out == {
        "sensor.outdoor_temperature": 7.4, "sensor.outdoor_temperature.unit": "°C",
        "sensor.outdoor_temperature.name": "Outdoor temperature",
        "sensor.living_room_humidity": 48, "sensor.living_room_humidity.unit": "%",
        "light.living_room": "on", "light.living_room.name": "Living room",
        "sensor.broken": "unavailable",
    }
    svc.verify_tls = False  # self-signed certificate: reaches get_json
    asyncio.run(svc.fetch())
    assert "abc" not in svc.model_dump_json() and dump_with_secrets(svc)["token"] == "abc"

    async def not_found(url, headers=None, timeout=10, verify=True):
        raise HTTPError(url, 404, "Not Found", None, None)

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(not_found))
    with pytest.raises(ValueError, match=r"sensor\.outdoor_temperature: HTTP Error 404"):
        asyncio.run(svc.fetch())


def test_an_unknown_entity_does_not_cost_the_others(app, monkeypatch):
    async def fake_get_json(url, headers=None, timeout=10, verify=True):
        if "gone" in url:
            raise HTTPError(url, 404, "Not Found", None, None)
        return STATES["light.living_room"]

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["homeassistant"](id="ha", entities=["sensor.gone", "light.living_room"])
    out = asyncio.run(svc.fetch())
    assert out["light.living_room"] == "on" and out["failed"] == "sensor.gone"


def test_a_hanging_home_assistant_gets_one_request_at_a_time(app, monkeypatch):
    calls = []

    async def hangs(url, headers=None, timeout=10, verify=True):
        calls.append(url)
        await asyncio.sleep(0)
        raise TimeoutError

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(hangs))
    svc = SERVICE_TYPES["homeassistant"](id="ha", entities=[f"sensor.s{i}" for i in range(24)])
    with pytest.raises(TimeoutError):
        asyncio.run(svc.fetch())
    assert len(calls) == 1  # the other services share the same few threads


@pytest.mark.parametrize("bad", ["sensor", "Sensor.Temp", "sensor.temp/../../api/config", "sensor.temp?x=1",
                                 "sensor..temp", ".temp", "sensor.temp.x"])
def test_entity_ids_are_validated(app, bad):
    with pytest.raises(ValidationError):
        SERVICE_TYPES["homeassistant"](id="ha", entities=[bad])
    with pytest.raises(ValidationError):
        SERVICE_TYPES["homeassistant"](id="ha", base_url="file:///etc/passwd")


def test_template_renders(app):
    data = {f"homeassistant.{k}": v for k, v in
            {"sensor.outdoor_temperature": 7.4, "sensor.outdoor_temperature.unit": "°C",
             "sensor.living_room_humidity": 48, "light.living_room": "on"}.items()}
    for lang in ("en", "de"):
        tpl = app.templates_for((64, 32), lang)["homeassistant/homeassistant"]
        scene = app.scenes.parse_dict(tpl)
        scene.tick(0, Context(data=data), (64, 32))
        assert scene._layer.convert("RGB").getbbox()
    assert app.templates_for((64, 32), "de")["homeassistant/homeassistant"]["children"][2]["text"] == "Außen"
