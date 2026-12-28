import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods_builtin.mqtt import (
    BASE,
    HOST,
    NODE,
    PLAYLIST,
    command,
    ha_messages,
    notification,
    value_of,
    values_for,
)
from dotstage.services import SERVICE_TYPES
from dotstage.services.base import dump_with_secrets


class FakeScenes:
    def __init__(self):
        self.scenes = {"clock": SimpleNamespace(name="Clock"), "weather": SimpleNamespace(name="")}
        self.pinned = None
        self.playlists, self.active = {"day": None, "night": None}, "day"

    def select_playlist(self, playlist_id):
        if playlist_id not in self.playlists:
            raise KeyError(playlist_id)
        self.active = playlist_id

    def pin(self, scene_id):
        if scene_id is not None and scene_id not in self.scenes:
            raise KeyError(scene_id)
        self.pinned = scene_id

    def current_id(self):
        return self.pinned or "weather"


class FakeApi:
    def __init__(self, brightness=60):
        self.brightness = brightness
        self.scenes = FakeScenes()
        self.display_size = (64, 32)

    def set_brightness(self, value):
        self.brightness = max(0, min(100, int(value)))


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["mqtt"].loaded, app.mods.mods["mqtt"].error
    return app


def test_value_of():
    assert value_of(b"21.5") == 21.5 and value_of(b"3") == 3 and value_of(b"true") is True
    assert value_of(b"on") == "on" and value_of(b'"quoted"') == '"quoted"'
    assert value_of(b'{"a": 1}') == '{"a": 1}'  # objects without a path stay text
    payload = b'{"temperature": 21.5, "list": [{"v": "x"}]}'
    assert value_of(payload, "temperature") == 21.5 and value_of(payload, "list.0.v") == "x"
    assert value_of(payload, "missing") is None and value_of(b"not json", "a") is None
    assert value_of(b"\xff\xfe") == "��"


def test_values_for():
    topics = {"temp": "zigbee/living temperature", "hum": "zigbee/living humidity",
              "door": "home/door", "any": "sensors/+/state"}
    payload = b'{"temperature": 21.5, "humidity": 48}'
    assert values_for(topics, "zigbee/living", payload) == {"temp": 21.5, "hum": 48}
    assert values_for(topics, "home/door", b"open") == {"door": "open"}
    assert values_for(topics, "sensors/x/state", b"1") == {"any": 1}
    assert values_for(topics, "other", b"1") == {}


def test_notification():
    assert notification(b"Doorbell") == {"title": "Doorbell"}
    assert notification(b'{"title": "Door", "text": "opened", "color": "#ff0000"}') == {
        "title": "Door", "text": "opened", "color": "#ff0000"}
    assert notification(b'{"title": "Door"}') == {"title": "Door", "text": ""}
    assert notification(b'{"text": "no title"}') == {} and notification(b"  ") == {}
    assert notification(b"42") == {"title": "42"}
    long = notification(json.dumps({"title": "t" * 500, "text": "x" * 5000}).encode())
    assert len(long["title"]) == 200 and len(long["text"]) == 1000


def test_ha_messages():
    api = FakeApi(60)
    out = ha_messages(api)
    light = json.loads(out[f"homeassistant/light/{NODE}/light/config"])
    assert light["schema"] == "json" and light["brightness_scale"] == 100
    assert light["command_topic"] == f"{BASE}/light/set" and light["unique_id"] == f"{NODE}_light"
    assert light["availability_topic"] == f"{BASE}/status" and light["device"]["identifiers"] == [NODE]
    select = json.loads(out[f"homeassistant/select/{NODE}/select/config"])
    assert select["options"] == [PLAYLIST, "clock", "weather"]
    playlist = json.loads(out[f"homeassistant/select/{NODE}/playlist/config"])
    assert playlist["options"] == ["day", "night"] and playlist["unique_id"] == f"{NODE}_playlist"
    assert out[f"{BASE}/playlist/state"] == "day"
    sensor = json.loads(out[f"homeassistant/sensor/{NODE}/sensor/config"])
    assert sensor["state_topic"] == f"{BASE}/scene/current"
    assert json.loads(out[f"{BASE}/light/state"]) == {"state": "ON", "brightness": 60, "color_mode": "brightness"}
    assert out[f"{BASE}/scene/state"] == PLAYLIST and out[f"{BASE}/scene/current"] == "weather"  # no name: id
    api.brightness = 0
    api.scenes.pin("clock")
    out = ha_messages(api)
    assert json.loads(out[f"{BASE}/light/state"]) == {"state": "OFF"}
    assert out[f"{BASE}/scene/state"] == "clock" and out[f"{BASE}/scene/current"] == "Clock"


def test_command():
    api = FakeApi(60)
    last = command(api, f"{BASE}/light/set", b'{"state": "OFF"}', 100)
    assert api.brightness == 0 and last == 60
    last = command(api, f"{BASE}/light/set", b'{"state": "ON"}', last)
    assert api.brightness == 60
    command(api, f"{BASE}/light/set", b'{"state": "ON", "brightness": 150}', last)
    assert api.brightness == 100
    command(api, f"{BASE}/scene/set", b"clock", last)
    assert api.scenes.pinned == "clock"
    command(api, f"{BASE}/scene/set", PLAYLIST.encode(), last)
    assert api.scenes.pinned is None
    with pytest.raises(KeyError):
        command(api, f"{BASE}/scene/set", b"unknown", last)
    command(api, f"{BASE}/playlist/set", b"night", last)
    assert api.scenes.active == "night"
    with pytest.raises(KeyError):
        command(api, f"{BASE}/playlist/set", b"unknown", last)
    with pytest.raises(ValueError):
        command(api, f"{BASE}/light/set", b"garbage", last)


def test_service_config(app):
    cls = SERVICE_TYPES["mqtt"]
    svc = cls(id="mqtt", host="broker.local", password="pw",
              topics={" temp ": " zigbee/living   temperature ", "door": "home/door"})
    assert svc.topics == {"temp": "zigbee/living temperature", "door": "home/door"}
    assert "pw" not in svc.model_dump_json() and dump_with_secrets(svc)["password"] == "pw"
    for bad in ({"bad key!": "a/b"}, {"x": " "}):
        with pytest.raises(ValidationError):
            cls(id="mqtt", topics=bad)
    with pytest.raises(ValidationError):
        cls(id="mqtt", host="evil host/")
    with pytest.raises(ValueError, match="no broker"):
        asyncio.run(cls(id="mqtt").fetch())


def test_messages_reach_data_and_notify(app):
    svc = SERVICE_TYPES["mqtt"](id="mqtt", host="broker.local", topics={"temp": "t/x"}, notify_topic="dotstage/notify")
    notes = []

    async def run():
        svc._loop = asyncio.get_running_loop()
        app_notify = app.notifications.push
        app.notifications.push = notes.append
        try:
            msg = SimpleNamespace(topic="t/x", payload=b"21.5", retain=False)
            svc._on_message(None, None, msg)
            svc._on_message(None, None, SimpleNamespace(topic="dotstage/notify", payload=b"Hello", retain=False))
            svc._on_message(None, None, SimpleNamespace(topic="dotstage/notify", payload=b"old", retain=True))
            await asyncio.sleep(0)
        finally:
            app.notifications.push = app_notify
        svc._client = SimpleNamespace(is_connected=lambda: True)  # no broker: skip connecting
        return await svc.fetch()

    assert asyncio.run(run()) == {"temp": 21.5}
    assert [n.title for n in notes] == ["Hello"]  # retained messages are not replayed


def test_connect_clears_the_topics_from_before_the_rename(app):
    svc = SERVICE_TYPES["mqtt"](id="mqtt", host="broker.local", discovery=True)
    sent = []
    client = SimpleNamespace(subscribe=lambda t: None, publish=lambda t, p, retain: sent.append((t, p)))
    svc._client = client
    svc._on_connect(client, None, None, SimpleNamespace(is_failure=False), None)
    cleared = {t for t, p in sent if p == ""}
    assert f"homeassistant/light/pyxel_{HOST}/light/config" in cleared and f"pyxel/{HOST}/status" in cleared
    assert f"homeassistant/light/{NODE}/light/config" in {t for t, p in sent if p}
