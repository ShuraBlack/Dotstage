"""MQTT: the latest payloads of subscribed topics as data keys, an optional notification topic and
an optional Home Assistant MQTT discovery of the matrix (light, scene select, current scene sensor).

paho-mqtt runs its own network thread and reconnects by itself; fetch() connects on its first call
and then only copies the cached values into the data store. Commands from MQTT run in the asyncio
loop, like web API calls.

Data: one key per configured name, e.g. <id>.temperature (numbers and booleans as such, else text).
"""

from __future__ import annotations

import asyncio
import json
import re
import socket
import threading
from typing import Any, ClassVar

import paho.mqtt.client as mqtt
from pydantic import Field, PrivateAttr, SecretStr, field_validator

from dotstage import __version__
from dotstage.services import pick

KEY = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
MAX_PAYLOAD = 64 * 1024  # bigger messages are ignored (1 GB Pi)
PLAYLIST = "playlist"  # select option: no pinned scene
HOST = re.sub(r"[^a-z0-9_]", "_", socket.gethostname().lower()) or "dotstage"
NODE, BASE = f"dotstage_{HOST}", f"dotstage/{HOST}"  # discovery node id and topic prefix of this device
COMMANDS = {f"{BASE}/light/set", f"{BASE}/scene/set", f"{BASE}/playlist/set"}
# retained messages from before the rename: cleared, so Home Assistant drops the old device
OLD_TOPICS = [*(f"homeassistant/{k}/pyxel_{HOST}/{k}/config" for k in ("light", "select", "sensor")),
              *(f"pyxel/{HOST}/{t}" for t in ("status", "light/state", "scene/state", "scene/current"))]
_clients: dict[str, mqtt.Client] = {}  # service id -> its connection


def value_of(payload: bytes, path: str = "") -> Any:
    """With a path the value at that JSON path (None if missing), else numbers and booleans as
    such and everything else as text."""
    text = payload.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except ValueError:
        return None if path else text
    if path:
        return pick(data, path)
    return data if isinstance(data, int | float) else text  # bool is an int


def values_for(topics: dict[str, str], topic: str, payload: bytes) -> dict[str, Any]:
    """{name: "topic [json.path]"} and one message -> the data keys it updates."""
    out = {}
    for key, spec in topics.items():
        sub, _, path = spec.partition(" ")
        if mqtt.topic_matches_sub(sub, topic):
            out[key] = value_of(payload, path)
    return out


def notification(payload: bytes) -> dict[str, str]:
    """JSON {"title", "text", "color"} or plain text (the title) -> api.notify() arguments."""
    text = payload.decode("utf-8", "replace").strip()
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return {"title": text[:200]} if text else {}
    out = {k: str(data[k]) for k in ("title", "text", "color") if data.get(k) not in (None, "")}
    if "title" not in out:
        return {}
    out["title"], out["text"] = out["title"][:200], out.get("text", "")[:1000]
    return out


def ha_messages(api) -> dict[str, str]:
    """Home Assistant discovery configs and states: topic -> retained payload."""
    scenes, b = api.scenes, api.brightness
    w, h = api.display_size
    common = {"availability_topic": f"{BASE}/status", "device": {
        "identifiers": [NODE], "name": f"Dotstage {HOST}", "manufacturer": "Dotstage",
        "model": f"{w}x{h} LED matrix", "sw_version": __version__}}
    configs = {
        "light": {"name": "Display", "schema": "json", "supported_color_modes": ["brightness"],
                  "brightness_scale": 100, "command_topic": f"{BASE}/light/set",
                  "state_topic": f"{BASE}/light/state"},
        "select": {"name": "Scene", "options": [PLAYLIST, *scenes.scenes], "icon": "mdi:play-box-multiple",
                   "command_topic": f"{BASE}/scene/set", "state_topic": f"{BASE}/scene/state"},
        "sensor": {"name": "Current scene", "icon": "mdi:television", "state_topic": f"{BASE}/scene/current"},
    }
    out = {f"homeassistant/{kind}/{NODE}/{kind}/config": json.dumps({**cfg, **common, "unique_id": f"{NODE}_{kind}"})
           for kind, cfg in configs.items()}
    out[f"homeassistant/select/{NODE}/playlist/config"] = json.dumps({
        "name": "Playlist", "options": list(scenes.playlists), "icon": "mdi:playlist-play",
        "command_topic": f"{BASE}/playlist/set", "state_topic": f"{BASE}/playlist/state", **common,
        "unique_id": f"{NODE}_playlist"})
    out[f"{BASE}/playlist/state"] = scenes.active
    light = {"state": "ON", "brightness": b, "color_mode": "brightness"} if b else {"state": "OFF"}
    out[f"{BASE}/light/state"] = json.dumps(light)
    out[f"{BASE}/scene/state"] = scenes.pinned if scenes.pinned in scenes.scenes else PLAYLIST
    current = scenes.current_id()
    scene = scenes.scenes.get(current)
    out[f"{BASE}/scene/current"] = (scene.name or current) if scene else ""
    return out


def command(api, topic: str, payload: bytes, last: int) -> int:
    """Runs a light or scene command from Home Assistant; returns the brightness for the next "ON"."""
    text = payload.decode("utf-8", "replace").strip()
    if topic == f"{BASE}/scene/set":
        api.scenes.pin(None if text == PLAYLIST else text)  # KeyError for an unknown scene
    elif topic == f"{BASE}/playlist/set":
        api.scenes.select_playlist(text)  # KeyError for an unknown one
    elif topic == f"{BASE}/light/set":
        data = json.loads(text)
        if data.get("state") == "OFF":
            last = api.brightness or last
            api.set_brightness(0)
        elif "brightness" in data:
            api.set_brightness(int(data["brightness"]))
        elif not api.brightness:
            api.set_brightness(last)
    return last


def _close(client: mqtt.Client, discovery: bool) -> None:
    def run() -> None:
        if discovery:  # the broker sends the last will only for lost connections
            client.publish(f"{BASE}/status", "offline", retain=True)
        client.disconnect()
        client.loop_stop()
    threading.Thread(target=run, daemon=True).start()  # loop_stop() joins the network thread


def setup(api) -> None:
    @api.register_service("mqtt")
    class MqttService(api.Service):
        """Latest payloads of MQTT topics, one data key per configured name."""

        help: ClassVar = {
            "en": 'Connects to an MQTT broker (e.g. Mosquitto) and shows the latest messages of '
              'your topics.\n\n- **Topics:** a name → the topic, optionally followed by a space '
              'and a path in the JSON payload, e.g. `temperature` → `zigbee2mqtt/livingroom '
              'temperature`. Wildcards `+` and `#` work. The value is then `{mqtt.temperature}` '
              '(with the ID `mqtt`).\n- **Notification topic:** every message becomes a '
              'notification: plain text or JSON `{"title": "Door", "text": "opened", "color": '
              '"#ff0000"}`.\n- **Home Assistant:** publishes the matrix via MQTT discovery: a light '
              '(on/off and brightness), a selection of the scene to pin (*playlist* = none), a selection of the '
              'playlist and the current scene. The MQTT integration of Home Assistant must use the same broker.\n\n'
              'For TLS the port is usually 8883.',
            "de": 'Verbindet sich mit einem MQTT-Broker (z. B. Mosquitto) und zeigt die letzten '
              'Nachrichten deiner Topics.\n\n- **Topics:** ein Name → das Topic, optional gefolgt '
              'von einem Leerzeichen und einem Pfad im JSON, z. B. `temperature` → '
              '`zigbee2mqtt/livingroom temperature`. Platzhalter `+` und `#` gehen. Der Wert ist '
              'dann `{mqtt.temperature}` (bei der ID `mqtt`).\n- **Benachrichtigungs-Topic:** jede '
              'Nachricht wird zur Benachrichtigung: reiner Text oder JSON `{"title": "Tür", '
              '"text": "offen", "color": "#ff0000"}`.\n- **Home Assistant:** meldet die Matrix per '
              'MQTT Discovery an: ein Licht (an/aus und Helligkeit), eine Auswahl der '
              'festzuhaltenden Szene (*playlist* = keine), eine der Playlist und die aktuelle Szene. Die '
              'MQTT-Integration von Home Assistant muss denselben Broker nutzen.\n\nMit TLS ist der '
              'Port meist 8883.',
        }

        host: str = Field("", pattern=r"^[\w.:-]*$", description="address of the MQTT broker")
        port: int = Field(1883, ge=1, le=65535)
        username: str = ""
        password: SecretStr = SecretStr("")
        tls: bool = False
        topics: dict[str, str] = Field(default_factory=dict, description="name -> topic, optionally a JSON path after a space")
        notify_topic: str = Field("", description="messages on this topic become notifications")
        discovery: bool = Field(False, description="show the matrix in Home Assistant")
        interval: float = Field(2, ge=1)

        _client: Any = PrivateAttr(None)
        _values: dict[str, Any] = PrivateAttr(default_factory=dict)
        _error: str = PrivateAttr("")
        _task: Any = PrivateAttr(None)
        _loop: Any = PrivateAttr(None)
        _published: dict[str, str] = PrivateAttr(default_factory=dict)
        _last: int = PrivateAttr(100)

        @field_validator("topics")
        @classmethod
        def _check(cls, value: dict[str, str]) -> dict[str, str]:
            out = {}
            for key, spec in value.items():
                topic, _, path = spec.strip().partition(" ")
                if not KEY.fullmatch(key.strip()) or not topic:
                    raise ValueError(f"needs a name (letters, digits, _ . -) and a topic: {key!r}")
                out[key.strip()] = f"{topic} {path.strip()}".strip()
            return out

        async def fetch(self) -> dict[str, Any]:
            task = asyncio.current_task()
            # the ServiceManager runs each service in a task "service-<id>" and cancels it when
            # the service is edited, deleted or stopped: the connection ends with it
            if task is not self._task and task.get_name() == f"service-{self.id}":
                self._task = task
                task.add_done_callback(lambda _: self._stop())
            if self._client is None:
                self._connect()
            elif self.discovery and self._client.is_connected():
                self._sync()
            if self._error:
                raise ConnectionError(self._error)
            return dict(self._values)

        def _connect(self) -> None:
            if not self.host:
                raise ValueError("no broker address")
            self._loop = asyncio.get_running_loop()
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            if self.username:
                c.username_pw_set(self.username, self.password.get_secret_value() or None)
            if self.tls:
                c.tls_set()
            if self.discovery:
                c.will_set(f"{BASE}/status", "offline", retain=True)
            c.on_connect, c.on_message = self._on_connect, self._on_message
            c.on_connect_fail = lambda *_: setattr(self, "_error", f"cannot reach {self.host}:{self.port}")
            c.on_disconnect = self._on_disconnect
            if (old := _clients.pop(self.id, None)) is not None:  # e.g. edited while the display was off
                _close(old, False)
            c.connect_async(self.host, self.port)  # resolving and connecting happen in paho's thread
            c.loop_start()
            self._client = _clients[self.id] = c

        def _stop(self) -> None:
            # shortcut: display off pauses services, but Home Assistant must still be able to switch
            # it on, so the connection stays; a service deleted meanwhile lingers until the restart
            if api.brightness == 0 or self._client is None:
                return
            if _clients.get(self.id) is self._client:
                del _clients[self.id]
            _close(self._client, self.discovery)
            self._client, self._task = None, None

        def _on_connect(self, client, _userdata, _flags, reason, _props) -> None:
            if reason.is_failure:
                self._error = f"broker refused the connection: {reason}"
                return
            self._error = ""
            subs = {spec.partition(" ")[0] for spec in self.topics.values()}
            subs |= {self.notify_topic} if self.notify_topic else set()
            subs |= COMMANDS if self.discovery else set()
            for topic in subs:
                client.subscribe(topic)
            if self.discovery:
                for topic in OLD_TOPICS:
                    client.publish(topic, "", retain=True)
                client.publish(f"{BASE}/status", "online", retain=True)
                self._published = {}
                self._sync()

        def _on_disconnect(self, _client, _userdata, _flags, reason, _props) -> None:
            if reason.is_failure:
                self._error = f"disconnected: {reason}"

        def _on_message(self, _client, _userdata, msg) -> None:
            if len(msg.payload) > MAX_PAYLOAD:
                return
            self._values.update(values_for(self.topics, msg.topic, msg.payload))
            if msg.retain:  # retained commands and notifications are old: don't replay them
                return
            if self.discovery and msg.topic in COMMANDS:
                self._loop.call_soon_threadsafe(self._run, self._command, msg.topic, msg.payload)
            elif self.notify_topic and mqtt.topic_matches_sub(self.notify_topic, msg.topic):
                self._loop.call_soon_threadsafe(self._run, self._notify, msg.payload)

        def _run(self, fn, *args) -> None:
            try:
                fn(*args)
            except Exception as exc:  # noqa: BLE001 - bad input from MQTT only ends up in the log
                api.log.warning("mqtt %s: %s", self.id, exc)

        def _command(self, topic: str, payload: bytes) -> None:
            self._last = command(api, topic, payload, self._last)
            self._sync()  # right away: with the display off fetch() doesn't run

        def _notify(self, payload: bytes) -> None:
            if args := notification(payload):
                api.notify(**args)

        def _sync(self) -> None:
            for topic, payload in ha_messages(api).items():
                if self._published.get(topic) != payload:
                    self._client.publish(topic, payload, retain=True)
                    self._published[topic] = payload
