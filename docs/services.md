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

### Forecast (weather service)
Besides the current values, `weather` publishes two lists. `weather._daily` has one entry per day,
today first (**Days ahead**, default 4): `{day, date, code, min, max, precip}`. `day` is
"Today"/"Heute" or the short weekday in the service's language, `code` is the WMO weather code and
`precip` is the chance of rain in %. `weather._hourly` covers the next 24 hours from the current
hour: `{hour, temp, code, precip}`, with `hour` like `"14"`. The `forecast` element draws `_daily`
as columns; a `graph` with data source `weather._hourly` and field `temp` draws the temperature
curve. Template: **Forecast**.

### System (additions)
Besides `cpu_temp`, `load`, `ip`, `hostname` and `uptime_h`, the service reports `cpu` (usage in %),
`ram` (memory used in %) and `disk` (root file system used in %). It keeps the last 60 values of CPU,
temperature and RAM as `system._history_cpu`, `_history_temp` and `_history_ram` (10 minutes at the
default interval), so a `graph` element has data as soon as its scene appears. On Windows/macOS only
the available values are reported. Template: **System**.

### Public transport (`transit`, built-in mod)
Live departures of a stop, with delays and cancellations, from [Transitous](https://transitous.org)
(free, no key, Germany and many other countries; data: [Transitous and its sources](https://transitous.org/sources/)
incl. OpenStreetMap; non-commercial use only). **Station ID:** open
`https://api.transitous.org/api/v1/geocode?text=<your stop>&type=STOP` and copy the `id` of the
right entry, e.g. `de-DELFI_de:11000:900100003`. **Walking time** hides departures you can't reach.
The product switches (bus, tram, U-Bahn, S-Bahn, regional, long-distance incl. coaches) filter the
list. The interval is at least 2 minutes, since Transitous is run by volunteers; the board counts
down by itself in between. **Server** can also be a transport.rest address such as
`https://v6.vbb.transport.rest` (Berlin/Brandenburg; IDs via `/locations?query=…`). Data:
`transit.station`, `transit.count`, `transit.next_line`, `transit.next_direction`,
`transit.next_minutes`, and `transit._departures` with
`{line, direction, minutes, delay, product, platform, cancelled, when, color, text_color}`
(`minutes` includes the delay; `color` is the official line color if the data has one). Element
`departure_board`, template **Departures**.

### iCal calendar (`ical`, built-in mod)
Upcoming events from any iCal/ICS address – Google Calendar ("Secret address in iCal format"),
Nextcloud ("Copy subscription link"), Outlook/Microsoft 365 ("Publish a calendar" → ICS link) or
iCloud ("Public Calendar"); `webcal://` works too. No sign-in. Under **Calendars** enter one address
per row, optionally with a marker color such as `#ff7a59`. Recurring events (daily, weekly incl.
weekdays, monthly incl. "2nd Tuesday" or "last day", yearly), all-day events, time zones and excluded
dates are supported. With the ID `calendar` the keys match the Google Calendar service
(`next_title`, `next_when`, `count`, `_events`), so the templates **Upcoming**, **Next event** and
**Events** all work.

### Air quality & pollen (`air`, built-in mod)
Air quality from [open-meteo.com](https://open-meteo.com/en/docs/air-quality-api), no API key: `aqi`
with `aqi_text` and `aqi_color` on the European (0–100+) or US (0–500) scale, `pm2_5`, `pm10`,
`no2`, `ozone`, `uv`, and pollen (alder, birch, grass, mugwort, olive, ragweed; Europe only):
`pollen` (strongest type), `pollen_text`, `pollen_color` and the list `_pollen`. Data changes
hourly; an interval of 30–60 minutes is enough. Elements: `aqi_gauge`, `pollen_bars`. Templates:
**Air quality**, **Pollen**.

### Bin day (`ical`, built-in mod)
Most cities publish their waste collection calendar as an iCal address. Add a second `ical` service
with the id `waste` and use the template **Bin day** or the element `waste_pickup`: the next
pickups with a bin in the matching color (residual, organic, paper, packaging, glass, detected from
words like "Rest", "Bio", "Papier", "Gelber Sack", "Glas") and "today", "tomorrow" or weekday and
date. A pickup tomorrow is highlighted. Own words and colors go into **Bin types**.

### Sun & moon (weather service)
Besides `sunrise` and `sunset`, the weather service publishes the moon phase, computed from the date
(no extra API): `moon_phase` (0 = new moon, 0.5 = full moon), `moon_illumination` in percent and
`moon_name` (e.g. "waxing crescent"). The element `moon` draws the current phase; the template
**Sun & moon** shows it together with sunrise and sunset.

### Home Assistant (`homeassistant`, built-in mod)
States of selected [Home Assistant](https://www.home-assistant.io) entities via the REST API.
Needs the address (e.g. `http://homeassistant.local:8123`), a long-lived access token (HA profile →
Security) and the entity ids, one per line. Values: `{homeassistant.sensor.outdoor_temperature}`
(numbers stay numbers, so they can be formatted and compared in playlist conditions; `on`/`off`
as text), plus `….unit` and `….name`. The template **Home Assistant** uses example ids that you
adjust in the editor.

### GitHub (`github`, built-in mod)
Status of a repository (`owner/name`): the latest Actions run on the default branch as `ci`
(`success`, `failure`, `running`) with `ci_color` and the workflow name `ci_name`, plus `open_prs`,
`open_issues` (without pull requests) and `stars`. Public repositories work without a token.
Without a token GitHub allows 60 requests per hour and one fetch needs three, so the interval
defaults to 5 minutes. Template: **GitHub**.

### Stocks & crypto (`markets`, built-in mod)
Prices of cryptocurrencies from CoinGecko or of stocks, ETFs and indices from Yahoo Finance, free
and without an API key. Per service choose the `source` (`crypto` or `stock`) and comma-separated
symbols, e.g. `bitcoin,ethereum` or `AAPL,SAP.DE,^GDAXI`; for both, create two services. Each
symbol gives the price, the change in percent, a color (green/red) and a history list for a
`graph`. The template **Ticker** shows the first two symbols.

### Electricity price (`energy`, built-in mod)
Hourly day-ahead electricity prices for Germany or Austria from aWATTar, free and without an API
key, in ct/kWh. With a surcharge (grid fees, taxes) and VAT you get close to the real price of a
dynamic tariff. Values: `now`, `min`, `max`, `cheapest_at`, `level` (cheap/normal/expensive),
`color` and the list `_hours` for a bar chart. Template: **Electricity price**.

### RSS (`rss`, built-in mod)
Headlines from any RSS or Atom feeds (one address per line), no API key; several feeds are merged
by date. Values: `headlines` (all titles, for a scrolling ticker), `title`, `source`, `count` and
the list `_items` with `{title, source, time}`. Template: **News ticker**.

### Retro games (`retro`, built-in mod)
Not a data service but a page: **Mods → Retro → Open** (`/ext/retro/`). Load a `.nes`, `.gb` or
`.gbc` ROM in the browser; the game runs there (sound included) with keyboard (arrows, X = A, Y/Z = B, Enter = Start,
Ctrl = Select), a gamepad or, on phones, an on-screen gamepad; **Controller mode** turns the phone
into a fullscreen landscape gamepad (big D-pad you can slide across, A/B, Start/Select, pause and
quick save) while you watch the matrix. About 30 times a second the picture
is scaled to the matrix (*fill*: the middle, sides cut; *whole picture*: letterboxed) and shown on
top of the playlist until you pause or close the page. **Matrix look** tunes that picture (the
preview shows the result): zoom into the middle, brightness, contrast, depth (gamma: darker mid
tones, against the bright blob many games become on LEDs), saturation and sharpen (keeps thin
lines after downscaling); **LED preset** is a good start. ROMs are not included and are never
uploaded. **Save games are stored on the Pi** (`<data>/mod-data/retro/saves/`, per ROM), so they
work on every device: what a game saves itself (e.g. Zelda) is backed up automatically every few
seconds and restored when the ROM is loaded again; **Quick save / Quick load** keeps one snapshot
per game at any point, also for games without save memory. Game Boy games fit a 64×64 matrix best (160×144, cropped to the middle); for the original
Game Boy, **Palette** cycles through 84 color schemes. Emulators: [jsnes](https://github.com/bfirsh/jsnes)
(Apache-2.0) and [binjgb](https://github.com/binji/binjgb) (MIT). Turn the mod off on the
Mods page if you don't need it.

### DHL parcels (`parcels`, built-in mod)
Tracks DHL shipments with the "Shipment Tracking - Unified" API; the free API key comes from
[developer.dhl.com](https://developer.dhl.com) (My Apps → create app). One tracking number per row
with an optional name. The free plan allows 250 requests a day, i.e. up to 5 parcels at the default
interval of 30 minutes. Values: `count`, `delivered_count`, `next` and the list `_items` with
`{label, status, status_code, eta, color}`. Template: **Parcels**.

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

## Variables

Small values you set from outside, e.g. from Home Assistant, a script or a button: they appear as
placeholders `{var.<name>}`. Same token as for notifications:

```sh
curl -X POST "http://pyxel.local/api/vars?token=<notify_token>" -H "Content-Type: application/json"   -d '{"mood": "focus", "timer_end": "+25m"}'
```

- Values are text, numbers or true/false; `null` deletes a variable. Names: letters, digits, `-`, `_`.
- `"+90s"`, `"+25m"`, `"+2h"`, `"+1d"` are turned into the Unix time that far from now, which is what
  timers and countdowns need (`{var.timer_end}`).
- Variables live in memory: after a restart they are gone. `GET /api/vars` lists them (login).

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
