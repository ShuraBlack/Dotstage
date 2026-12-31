# Home Assistant

For Home Assistant users who want a glanceable display for their entities. At the end the display
shows entity states, Home Assistant can switch it, dim it and pin scenes, and automations can send
notifications to it. The last section helps you decide between Dotstage and an ESP32-based display.

<p align="center"><img src="../img/scenes/homeassistant_homeassistant.png" width="300" alt="Home Assistant template on a 64×32 panel with temperature, a light and a door state"></p>

<!-- PHOTO P4: the panel showing a Home Assistant scene in a room (see the photo shot list) -->
<p align="center"><img src="../img/photos/placeholder-p4.svg" alt="Placeholder: photo of the panel showing a Home Assistant scene in a living room, coming soon" width="600"></p>

There are four connections, and you can use any of them on its own:

| Direction | How | Needs |
|---|---|---|
| Entity states → display | `homeassistant` data source (REST API, polled) | A long-lived access token |
| Display ↔ Home Assistant as a device | `mqtt` data source with discovery: a light, a scene select, a playlist select, a current-scene sensor | An MQTT broker (e.g. the Mosquitto add-on) |
| Automations → display | Notifications and variables through a `rest_command` | The notify token |
| Cameras → display | `camera_snapshot` data source with the camera proxy URL | A long-lived access token |

## Show entity states

1. In Home Assistant: your profile → **Security** → **Long-lived access tokens** → create one.
2. In Dotstage: **Services → + Service → Home Assistant**. Enter the address (for example
   `http://homeassistant.local:8123`), the token and the entity ids, one per line.
3. Create a scene from the **Home Assistant** template and change the example ids in the editor, or
   use the values in any scene: `{homeassistant.sensor.outdoor_temperature}`, plus `….unit` and `….name`.

Numbers stay numbers, so they can be formatted (`{homeassistant.sensor.outdoor_temperature:.1f}°`) and
compared. That makes Home Assistant states usable as **playlist conditions**: show the laundry scene
only while `homeassistant.sensor.washer_power` `>` `5`, or jump to a doorbell scene the moment a binary
sensor turns `on` (see [Playlist conditions](../using/playlist.md#playlist-pinning-overlays)). Elements can
be hidden by a condition too ([Conditions on elements](../using/scenes.md#conditions-on-elements)).

The states are fetched every 30 seconds by default (5 seconds at the shortest). For things that must
show up at once, push them with a notification or a variable (below) or use MQTT.

The full field list: [Home Assistant (`homeassistant`)](data-sources.md#home-assistant-homeassistant-built-in-mod).

## Control the display from Home Assistant (MQTT)

Create an **MQTT** data source with your broker's address and turn on **Home Assistant** (discovery).
Home Assistant then finds the matrix as a device with:

- a **light**: on/off and brightness,
- a **select** of the scene to pin (`playlist` = none pinned, the playlist runs),
- a **select** of the playlist (by id); like choosing it by hand, it lasts until the next [planned change](../using/playlist.md#playlist-pinning-overlays),
- a **sensor** with the scene on screen.

The connection stays open while the display is off, so Home Assistant can switch it back on. The same
data source can subscribe to any topics (`{mqtt.<name>}`) and turn messages on a notification topic
into notifications. Details: [MQTT (`mqtt`)](data-sources.md#mqtt-mqtt-built-in-mod).

## Send notifications and values from automations

Copy the notify token from **System → Network → Notifications**, then add to `configuration.yaml`:

```yaml
rest_command:
  dotstage_notify:
    url: "http://dotstage.local/api/notify"
    method: POST
    headers:
      Authorization: "Bearer <notify_token>"
    content_type: "application/json"
    payload: '{"title": "{{ title }}", "text": "{{ text }}", "color": "#ffaa00"}'
  dotstage_vars:
    url: "http://dotstage.local/api/vars"
    method: POST
    headers:
      Authorization: "Bearer <notify_token>"
    content_type: "application/json"
    payload: "{{ values | tojson }}"
```

An automation then calls `rest_command.dotstage_notify` with `title` and `text`, or
`rest_command.dotstage_vars` with `values: {"timer_end": "+25m"}` to start the
[timer template](webhooks.md#timer-from-anywhere). Variables appear in scenes as `{var.<name>}`. More
in [Notifications and webhooks](webhooks.md).

## Show a camera

A `camera_snapshot` data source with
`http://homeassistant.local:8123/api/camera_proxy/camera.front_door` and a long-lived token as bearer
token fetches a still picture every few seconds; the `camera` element shows it, scaled to the matrix.
Combined with a *Jump in when* playlist condition on the doorbell, the display shows who's at the door.
See [Camera snapshot](data-sources.md#camera-snapshot-camera_snapshot-built-in-mod-widgets).

## Dotstage or an ESP32 build?

ESP32 boards driving a HUB75 panel (with ESPHome, WLED or similar firmware) are the usual alternative.

**Dotstage is the better fit when**

- you want to design screens visually in a browser, with a live preview on the panel, instead of
  writing configuration or display code;
- you want more than Home Assistant on it: 60 data source types (weather, transit, calendars, music,
  sports …) work without Home Assistant in between;
- you want images, GIFs, video, animated effects and transitions, or larger setups (several panels
  chained or on parallel chains);
- you want the [apps](../using/apps.md): games, mirroring a screen or camera, drawing from a phone.

**An ESP32 build is the better fit when**

- cost, size and power draw matter most: an ESP32 board is cheaper than a Raspberry Pi with an adapter
  board and uses less power;
- you want the display defined in your Home Assistant or ESPHome configuration and exposed through
  Home Assistant's native integration; Dotstage reads Home Assistant over the REST API and appears as a
  device only through MQTT;
- you want something that starts within seconds and has no SD card; a Pi boots Linux first.

Dotstage is also early software, tested on one hardware setup so far (see [Hardware](../getting-started/hardware.md)).
