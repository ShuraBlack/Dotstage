# Services & data

Services fetch data in the background and put it into the **data store** as flat keys
`<service-id>.<field>`, e.g. `weather.temp`. Scenes read them via [placeholders](scenes.md#placeholders).

- Create them on the **Services** page: pick a type, give it an id (it becomes the prefix), fill in the fields.
- `interval`: seconds between two fetches. "Fetch now" fetches immediately.
- Errors are shown on the service (`<id>._error`). The display keeps running with the last values.
- Configuration: `<data>/services.json`. Secret fields (passwords, client secrets) are only shown
  masked in the UI.

## Built-in services

### `system`
`hostname`, `ip`, `cpu_temp` (°C), `load`, `uptime_h`, `time`.

### `weather`
Current weather from [open-meteo.com](https://open-meteo.com) (free, no API key).
Fields: `latitude`, `longitude`, `lang`. Values: `temp`, `feels_like`, `humidity`, `wind`, `code`
(WMO code), `text` (short description in the service's `lang`, e.g. "partly cloudy" / "wolkig"), `is_day`, `today_min`,
`today_max`, `sunrise`, `sunset` (HH:MM), `sunrise_h`, `sunset_h`. The `sky` and `weather_icon`
elements read these values (field `service`).

### `http_json`
Any JSON API. `url`, optional `headers` and `fields`: name → path in the JSON.

```json
{"type": "http_json", "id": "btc", "url": "https://api.coinbase.com/v2/prices/BTC-EUR/spot",
 "fields": {"price": "data.amount"}, "interval": 120}
```

gives `{btc.price}`. List indices work too: `items.0.name`.

## Notifications

Notifications appear as an overlay (10 s by default) and in the list
(`notification_list`, dashboard template). Ways to send one:

- The **overview** page in the UI (form)
- A **webhook** with the `notify_token` from the settings:

```sh
curl -X POST http://pyxel.local/api/notify \
  -H "Authorization: Bearer <notify_token>" -H "Content-Type: application/json" \
  -d '{"title": "Front door", "text": "Someone rang the bell", "color": "#ff4444", "duration": 10}'
```

`duration` 0 = list only, no overlay. The token can also be passed as `?token=…`.

**Home Assistant** (`configuration.yaml`):

```yaml
rest_command:
  pyxel_notify:
    url: "http://pyxel.local/api/notify"
    method: POST
    headers:
      Authorization: "Bearer <notify_token>"
    content_type: "application/json"
    payload: '{"title": "{{ title }}", "text": "{{ text }}", "color": "#ffaa00"}'
```

- From a **mod**: `api.notify("Title", "Text")`.

Data: `notify.count`, `notify.last_title`, `notify.last_text`, `notify.last_color`,
`notify.last_time`, `notify._list`. **Custom overlay:** create a scene with the id `notification`;
it is then shown instead of the built-in overlay (which has its own layouts for wide and for
square matrices).

## Services with login (OAuth)

Spotify and Google only allow HTTPS or `http://127.0.0.1` as redirect address, which the Pi
cannot receive. Pyxel therefore uses a **"paste the address"** flow:

1. Create the service, enter the client ID (and secret, if needed), save.
2. **Connect** opens the provider's login page in a new tab.
3. After logging in, the browser lands on `http://127.0.0.1:8888/callback?code=…`.
   The page does not load, **that is intended**.
4. Paste the complete address from the address bar into Pyxel → **Finish**.

Tokens are stored in `<data>/secrets.json` (readable only by the user `pyxel`) and are refreshed
automatically.

### Spotify

1. [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → *Create app*,
   API: *Web API*, redirect URI exactly `http://127.0.0.1:8888/callback`.
2. Create a `spotify` service with the id `spotify`, enter the client ID, connect.
3. Create a scene from the template `spotify/now-playing`.

Values: `title`, `artist`, `album`, `is_playing`, `progress_ms`, `duration_ms`, `track_id`.
The cover is available as the image `spotify_cover`; it only lives in RAM so the SD card is not
written constantly.

### Google Calendar

1. [console.cloud.google.com](https://console.cloud.google.com): create a project,
   enable the *Google Calendar API*.
2. *OAuth consent screen*: type "External", add yourself as a test user.
   In "Testing" status the login expires after 7 days. To avoid that, publish the app
   (possible without review for personal use).
3. *Credentials → OAuth client ID → Desktop app*. Note the client ID and client secret.
4. Create a `google_calendar` service with the id `calendar`, enter both values, connect.
5. Create a scene from the template `google_calendar/agenda`.

Values: `next_title`, `next_when` ("Today 14:30", "Tomorrow", "Fri 12/11"; German with `lang` de), `count`,
`_events` (list for `data_list`). Other calendars: field `calendar_id`.
