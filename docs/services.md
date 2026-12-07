# Services & data

Services fetch data in the background and put it into the **data store** as flat keys
`<service-id>.<field>`, e.g. `weather.temp`. Scenes read them via [placeholders](scenes.md#placeholders).

- Create them on the **Services** page: pick a type, give it an id (it becomes the prefix), fill in the fields.
- **Changing the id** (edit the service) rewrites every scene and playlist that uses it: placeholders,
  `service` fields, data keys in conditions/lists/charts and the cover image `<id>_cover`. Its values
  and OAuth login move along.
- The scene editor lists the services a scene reads from under **Data from** (placeholders, `service`
  fields, list keys): green = set up; a missing one has **set up**, which saves the scene, opens the
  create dialog with the right type and id and comes back to the scene afterwards. The template
  picker shows what a template still needs.
- `interval`: seconds between two fetches. "Fetch now" fetches immediately.
- Errors are shown on the service (`<id>._error`). The display keeps running with the last values.
- Configuration: `<data>/services.json`. Secret fields (passwords, client secrets) are only shown
  masked in the UI.

## Built-in services

**Your place:** set it once under *Settings → Location*. Every service with `latitude`/`longitude`
(weather, air quality, rain, aircraft, fuel prices, weather warnings, ISS) uses it while those
fields are empty; fill them in only for a service that should look somewhere else. Below the
coordinates, **Search address or place** looks the place up on OpenStreetMap (from your browser,
not the Pi) and fills in both numbers; a small map shows the point.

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

### `time`
Local date and time as values, mainly for showing or hiding elements by time (element **condition**
`time.night` *is set*). `windows`: named time windows `{name, start, end, days}` (`days`: 0 = Monday,
empty = every day); each gives `<name>` = `true` inside, `false` outside. End before start runs over
midnight, the night then counts to the evening's weekday (same rules as the brightness schedule).
Always there: `hour`, `minute`, `hhmm` (`1430`; `time.hhmm > 2200` works in a condition), `time`
(`14:30`), `date` (`2026-12-24`), `day`, `month`, `year`, `weekday` (1 = Monday … 7 = Sunday),
`weekday_name` (in `lang`), `week` (ISO), `day_of_year`, `weekend`. Default interval 5 s.

```json
{"type": "time", "id": "time", "windows": [{"name": "night", "start": "22:00", "end": "06:00", "days": []}]}
```

### `testdata`
Fixed values for trying out a scene. `values`: name → value; numbers, `true`/`false` and JSON lists
(`[{"hour": "14", "temp": 3}]`) are read as such, everything else is text. Saving shows them right away.
With `replaces` set to a real service's id (e.g. `weather`), the values go to `{weather.…}` while the
test service is on and the real service pauses; values you don't set keep their real value. Turn it
off or delete it and the real service fetches again at once. Without `replaces` the values appear
under the test service's own id.

```json
{"type": "testdata", "id": "weather_test", "replaces": "weather", "values": {"temp": "-12", "text": "Schneesturm"}}
```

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

**Destination** (optional, a stop ID found the same way): instead of everything leaving the
station, the board lists the next connections from the station to there. Each row shows the first
line, "<destination> · <travel time> min" plus the lines you change to (e.g. `+U2 +100`) and the
minutes until it leaves. Connections using a switched-off product are left out. Extra values:
`transit.destination`, `transit.next_duration` (minutes), `transit.next_transfers` and
`transit.next_arrival` (HH:MM); rows also carry `duration`, `transfers` and `arrival`.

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
as text), plus `….unit` and `….name`. For `https://` with a self-signed certificate, turn off
**Verify TLS**. The template **Home Assistant** uses example ids that you adjust in the editor.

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
Not a data service but a page: **Apps → Retro games** in the sidebar or on the overview (`/ext/retro/`). Load a `.nes`, `.gb` or
`.gbc` ROM in the browser; the game runs there (sound included) with keyboard (arrows, X = A, Y/Z = B, Enter = Start,
Ctrl = Select), a gamepad or, on phones, an on-screen gamepad; **Controller mode** turns the phone
into a fullscreen landscape gamepad (big D-pad you can slide across, A/B, Start/Select, pause and
quick save) while you watch the matrix. About 30 times a second the picture
is scaled to the matrix (*fill*: the middle, sides cut; *whole picture*: letterboxed) and shown on
top of the playlist until you pause or close the page. **Matrix look** tunes that picture (the
preview shows the result): zoom into the middle, brightness, contrast, depth (gamma: darker mid
tones, against the bright blob many games become on LEDs), saturation and sharpen (keeps thin
lines after downscaling); **LED preset** is a good start, a double-click puts a slider back. **Sound**: mute button
(also `M` and in the controller bar) and a volume slider, kept per browser. ROMs are not included; a ROM you open stays
in the browser unless you keep it in the **library**: after opening one the page asks whether to
save it on the Pi, and **Upload ROMs** adds several at once (`<data>/mod-data/retro/roms/`, max.
8 MB each, only behind your login). The library shows each game with a picture of where you last
played, its system, when it was last played and whether it has save games; a tap starts it on any
device. Rename or delete it there (its save games can stay for later). **Save games are stored on the Pi** (`<data>/mod-data/retro/saves/`, per ROM), so they
work on every device: what a game saves itself (e.g. Zelda) is backed up automatically every few
seconds and restored when the ROM is loaded again; **Quick save / Quick load** keeps one snapshot
per game at any point, also for games without save memory. Game Boy games fit a 64×64 matrix best (160×144, cropped to the middle); for the original
Game Boy, **Palette** cycles through 84 color schemes. Emulators: [jsnes](https://github.com/bfirsh/jsnes)
(Apache-2.0) and [binjgb](https://github.com/binji/binjgb) (MIT). Turn the mod off on the
Mods page if you don't need it.

### Aircraft overhead (`flights`, built-in mod)
Aircraft near a place from [adsb.lol](https://adsb.lol), free and without an API key. The data is under the [ODbL](https://opendatacommons.org/licenses/odbl/) (© adsb.lol contributors). Set `latitude`, `longitude` and `radius_km`; planes on the ground are not counted. Values: `count` and the nearest aircraft's `callsign`, `type` (ICAO code, e.g. A320), `altitude` (m), `speed` (km/h over ground), `distance` (km) and `heading` (degrees, 0 = north). They are empty while nothing is in range. Interval: 15 s by default, at least 10 s. Template: **Plane overhead**. In the playlist, give it the condition `flights.count > 0` so it only shows when something is flying over.

### Twitch & YouTube (`twitch`, `youtube`, built-in mod `streams`)
**`twitch`:** whether a channel is live. It needs the client ID and client secret of a free app from the [Twitch developer console](https://dev.twitch.tv/console/apps) (client type *Confidential*) and the channel's login name. The app access token is cached until it expires. Values: `live`, `viewers`, `title`, `game`, `name`. Template: **Live on Twitch**; show it with the playlist condition `twitch.live` is set.

**`youtube`:** channel statistics from the YouTube Data API v3. It needs an API key from the Google Cloud console with the API enabled, and the channel ID (starts with `UC`). Values: `subscribers` (empty if the channel hides it; YouTube rounds it), `views`, `videos`, `name`. Template: **Subscribers**. Both services poll every 60 s at most; 5 minutes is the YouTube default.

### Live pictures (`live`, built-in mod)
Not a data service but pages: **Apps → Live** (`/ext/live/`). Each page renders at the matrix
size in the browser and shows its picture on top of the playlist while it is open (the stream works like
the Retro page's; leaving the page or pressing Stop ends it at once). **Mirror** shares a screen, a
browser tab or the camera (front/back switch on phones), about 25 times a second, *fill* (the middle,
sides cut) or *whole picture*; it keeps running while the shared tab is in front. **Draw** is a pixel
board at matrix size for mouse, pen or finger: pen sizes 1–3, eraser, fill bucket, color picker and
palette, undo (Ctrl+Z) and clear; every stroke appears live, and **Save as image** stores the drawing as
a PNG under Assets → Images (erased pixels stay transparent) for use in scenes. **Visualizer** turns the
microphone into spectrum bars with peak dots, a waveform or a radial burst in five color themes, with a
sensitivity slider; the sound never leaves the browser. Camera, screen sharing and microphone need a
secure page (HTTPS or localhost); over plain `http://dotstage.local` the pages explain how to allow the
address in Chrome/Edge (`chrome://flags/#unsafely-treat-insecure-origin-as-secure`). Drawing works
everywhere. The element **Live picture** (`live_screen`) shows the same picture in your own scenes.
**Games** plays three small games right on the matrix: Snake, Paddle duel (against a beatable computer or a friend on the same device) and Stack, a falling-block puzzle. They are drawn pixel by pixel at the matrix size and adapt to 64x64 and 64x32. Play with the keyboard (arrows/WASD, X or Space, Enter pauses), one or two gamepads, or the phone's touch gamepad; *Controller mode* turns the phone into a full-screen landscape gamepad while the matrix is the screen. In Paddle duel on a phone, each player drags in their half of the screen. High scores are kept in the browser, sound can be muted, and pausing or closing the page returns the matrix to its playlist. **Dash** is an endless runner: a little robot races over scrolling hills, jumping rocks, crates and spikes (hold to jump higher) and ducking under drones as the speed rises and day turns to night. **Blocks** is a side-view world made of blocks, built from a random seed with hills, trees, caves, ore and water: walk and jump, mine blocks into a six-slot hotbar and place them again. The world is saved in the browser; on the title screen ←/→ picks between continuing it and starting a new one.

### Football (`bundesliga`, built-in mod)
Scores and fixtures from [OpenLigaDB](https://www.openligadb.de), a free community database; no API key needed. **League** is the OpenLigaDB shortcut: `bl1` Bundesliga, `bl2` 2. Bundesliga, `bl3` 3. Liga, `dfb` DFB-Pokal. **Team** is part of a team name, e.g. `Bayern` or `St. Pauli`. The service then shows that team's running match, otherwise its last result for one day, otherwise its next match, plus its table position. Without a team it shows a match of the current matchday. Results are entered by volunteers and can lag a little; the minute is estimated from the kickoff. Values: `home`, `away`, `home_goals`, `away_goals`, `score` ("2:1", "-:-" before kickoff), `state` (upcoming, live, finished), `minute`, `kickoff`, `status` (minute, kickoff or date, ready to show), `color` (by state), `round` (e.g. "12. Spieltag"), `position` and `points`. Template: **Match**.

### Fuel prices (`fuel`, built-in mod)
Prices of German petrol stations from [Tankerkönig](https://creativecommons.tankerkoenig.de) (data from the MTS-K, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). You need a free API key from creativecommons.tankerkoenig.de. Enter the coordinates of your place, a search radius in km (max. 25) and the fuel type (`e5`, `e10` or `diesel`); the minimum interval is 5 minutes, as Tankerkönig asks. Values: `price` (EUR/l at the cheapest open station), `brand`, `name`, `street`, `place`, `dist` (km), `open`, `count`, `level`/`color`, and the list `_stations` (cheapest first; each with `level` cheap, normal or expensive and a `color`, compared with the other stations). Template: **Fuel price**.

### Weather warnings (`weather_warnings`, built-in mod)
Official warnings of the German Weather Service (DWD) for your place, via [Bright Sky](https://brightsky.dev); free, no API key, Germany only. The worst current warning comes first. Values: `active` (true while a warning is in force), `count`, `severity` (minor, moderate, severe, extreme), `level` (0-4), `event` (e.g. FROST), `headline`, `description`, `color` (DWD color: yellow, orange, red, violet), `until`, `location` and the list `_alerts`. Template: **Weather warning**; give it the playlist condition `weather_warnings.active` **set** so it only shows during a warning.

### Server status (`uptime`, built-in mod)
Checks whether your servers are reachable, one target per row with an optional name: an http(s) address is up when it answers with a status below 400 (redirects are followed), `host:port` (e.g. `192.168.1.1:53`, `[::1]:22`) when a TCP connection opens. No ping (ICMP needs root); each check waits at most 5 seconds. Values: `up`, `down`, `all_up`, `down_names` (comma-separated), `status` (`OK` or `2 DOWN`), `color` (green/red) and the list `_checks` with `{name, up, ms, color}`, down ones first. Template: **Server status**; with the playlist condition `uptime.down` *is set* it only shows when something is down.

### Ad blocker (`adblock`, built-in mod)
Stats from Pi-hole v6 (sign in with the web password or an app password; empty if the Pi-hole has none), older Pi-hole v5 (`pihole5`, with the API token) or AdGuard Home (`adguard`, user and password). Values: `queries`, `blocked`, `percent` (blocked share, one decimal), `enabled` (blocking on) and `color` (green when on, red when off). Pi-hole counts today; AdGuard Home counts over its statistics period (24 h by default). With `https://` and the self-signed certificate of Pi-hole v6, turn off **Verify TLS**. Template: **Ad blocker**.

### 3D printer (`printer3d`, built-in mod)
Print progress from OctoPrint (API key from Settings → Application Keys) or Klipper via Moonraker (Mainsail/Fluidd; key only if Moonraker requires sign-in). Values: `state` (`idle`, `printing`, `paused`, `done`, `error`), `printing` (true while printing), `progress` (0-100), `file`, `time_left` (e.g. `1h05m`, empty when unknown), `hotend` and `bed` (°C, `--` when the printer is offline). For `https://` with a self-signed certificate (e.g. OctoPi), turn off **Verify TLS**. Template: **3D printer** (progress bar and time left); with the playlist condition `printer3d.printing` *is set* it only shows while printing.

### DHL parcels (`parcels`, built-in mod)
Tracks DHL shipments with the "Shipment Tracking - Unified" API; the free API key comes from
[developer.dhl.com](https://developer.dhl.com) (My Apps → create app). One tracking number per row
with an optional name. The free plan allows 250 requests a day, i.e. up to 5 parcels at the default
interval of 30 minutes. Values: `count`, `delivered_count`, `next` and the list `_items` with
`{label, status, status_code, eta, color}`. Template: **Parcels**.

### MQTT (`mqtt`, built-in mod)
Subscribes to topics on an MQTT broker (host, port, optional user/password and TLS). Each **Topics** entry maps a name to a topic, optionally followed by a space and a JSON path: `temp` → `zigbee2mqtt/living temperature` gives `{mqtt.temp}`; wildcards work. A **notification topic** turns messages (plain text or JSON `{"title", "text", "color"}`) into notifications. **Home Assistant** publishes the matrix via MQTT discovery: a light (on/off, brightness), a scene select (`playlist` = none pinned) and a sensor with the current scene. The connection stays open while the display is off, so Home Assistant can switch it back on. Turning discovery off later leaves the retained configs on the broker; delete them there. Template: **MQTT value**.

### Formula (`formula`, built-in mod)
Computes values from other services' data, no code needed. Each formula has a `name` and an `expr` such as `{weather.feels_like} - {weather.temp}`: numbers, `{service.key}` references, `+ - * / % **`, comparisons, `a if cond else b`, `min`, `max`, `abs`, `round`. Optional `format` (e.g. `.1f`) and `levels` (`[{"below": 0, "label": "cold", "color": "#4da6ff"}, …]`) add `{formula.<name>_level}` and `{formula.<name>_color}`. A missing or non-numeric key leaves only that result empty. Formulas read the latest stored values, so right after a start they can lag one interval behind. Template: **Formula** (shows the formula named `value`).

### Sensors on the Pi (`bme280`, `light_sensor`, `motion`, built-in mod `sensors`)
Sensors wired to the Pi. I²C (SDA GPIO 2, SCL GPIO 3) has to be turned on with `sudo raspi-config`.
- `bme280`: Bosch BME280 or BMP280 (0x76/0x77) → `temp` (°C), `humidity` (%, BME280 only), `pressure` (hPa). *Temperature offset* corrects self-heating next to the matrix, *altitude* gives sea-level pressure. Template: **Indoor climate**.
- `light_sensor`: BH1750 (0x23/0x5C) → `lux`. *Auto brightness* maps lux min..max onto a brightness range (logarithmic, never off, not saved).
- `motion`: PIR sensor on a GPIO pin (default 19, free with one chain on common adapters; needs `python3-libgpiod` v2 or `python3-lgpio`) → `motion`, `last_motion`. Turns the display off after *off after* minutes without motion and restores it at the next motion. A display you turned off stays off, and so does one the brightness schedule turned off.

Dotstage drops root rights after start, so its process needs the `i2c` and `gpio` groups:
`sudo systemctl edit dotstage`, add `[Service]` and `SupplementaryGroups=i2c gpio`, then restart.

### Rain in the next 2 hours (`nowcast`, built-in mod)
Rain in 15-minute steps from open-meteo.com; free, no API key. Values: `summary` (e.g. *Rain in 30 min*, *Dry for 2 h*), `rain_now`, `rain_mm` (current 15 min), `total_mm` (next 2 h), `minutes` (until rain starts/stops) and the list `_rain` (8 values in mm) for a `graph` with style *bars*. Template: **Rain forecast**.

### Water level (`pegel`, built-in mod)
Water level of a gauge on German federal waterways from [PEGELONLINE](https://www.pegelonline.wsv.de); free, no API key. **Station:** gauge name (e.g. `DRESDEN`) or UUID. Values: `level` (cm), `change` (cm in the last hour), `trend` (rising, falling, steady), `trend_text`, `time`, `station`, `water` and `_history` (last 24 h) for a `graph`. Template: **Water level**.

### ISS tracker (`iss`, built-in mod)
Current ISS position from [wheretheiss.at](https://wheretheiss.at); free, no API key. Values: `latitude`, `longitude`, `altitude` (km), `speed` (km/h), `distance` (km from your place), `night`, `sunlit` and `visible` (within 1500 km, dark at your place, ISS in sunlight; a rough hint, not a pass prediction). Template: **ISS**; show it with the playlist condition `iss.visible` **set**.

### Now playing from other players (`media`, built-in mod)
`jellyfin` (server URL + API key), `plex` (server URL + token), `lastfm` (user + API key), `mpd` (host, port, password) and `sonos` (speaker IP, no account) publish the same values as `spotify` (`title`, `artist`, `album`, `is_playing`, `progress_ms`, `duration_ms`, `track_id`) and the cover as image `<id>_cover`, so the **Now playing** element works with any of them. Give the service the id `media` for the template **media/now-playing**. Last.fm has no progress, MPD no cover; for grouped Sonos speakers use the group coordinator.

### Public holidays (`holidays`, built-in mod)
Next holidays from [Nager.Date](https://date.nager.at), no key. **Region** `DE` (nationwide only) or `DE-BY`. Values: `name`, `date`, `when`, `days`, `countdown`, `is_today`, list `_items`. Template: **Holiday**.

### On this day (`onthisday`, built-in mod)
Historic events of today's date from Wikipedia (de/en), no key. Each fetch shows the next one. Values: `year`, `text`, `years_ago`, list `_items`. Template: **On this day**.

### Mail (`mail`, built-in mod)
Unread count of an IMAP folder (SSL). Never downloads mails; optional **Preview** shows sender and subject of the newest unread mail (it stays unread). Gmail needs an app password; Outlook.com needs OAuth and does not work. Values: `unread`, `color`, `from`, `subject`. Template: **Mail**.

### Todoist (`todo`, built-in mod)
Open tasks matching a Todoist filter (default `today | overdue`); token from Settings → Integrations → Developer. Values: `count`, `title`, list `_items` (`{title, due, priority}`). Template: **Tasks**.

### Formula 1 (`f1`, built-in mod)
Next race, last podium and driver standings from the [Jolpica API](https://github.com/jolpica/jolpica-f1) (Ergast successor); no API key. **Standings** sets the number of drivers in the list. Values: `race`, `race_short`, `round`, `circuit`, `locality`, `country`, `race_time`, `quali_time`, `race_ts` (Unix time for the countdown element), `last_race`, `p1`–`p3`, `leader`, `leader_points`, lists `_standings` and `_podium`. Between seasons the next-race values are empty (use the condition `f1.race` *is set*). Templates: **Next race** (needs the `clocks` mod), **Driver standings**.

### Scores (`scores`, built-in mod)
Live scores from ESPN's public scoreboard (unofficial, no API key). **Sport**/**League** are ESPN names, e.g. `basketball`/`nba`, `soccer`/`eng.1`. **Team** is an abbreviation or part of a name. Shows the team's running game, else its last result for a day, else its next game (current day only; NFL: the week). Values: `home`, `away`, `home_abbr`, `away_abbr`, `home_score`, `away_score`, `score`, `state`, `clock`, `kickoff`, `status`, `color`, `league`, list `_games`. Template: **Game**.

### Homelab (`proxmox`, `docker`, `speedtest_tracker`, built-in mod `homelab`)
Proxmox VE (API token with PVEAuditor; turn off **Verify TLS** for the self-signed certificate): `cpu`, `mem`, `vms_running`/`vms`, `lxcs_running`/`lxcs`, `status`, `color`, lists `_guests`, `_nodes`. Docker (`unix:///var/run/docker.sock`, or a read-only socket proxy over http): `running`, `stopped`, `unhealthy`, `status`, `color`, list `_containers`. Speedtest Tracker (API token with results:read; Dotstage runs no tests itself): `download`, `upload` (Mbit/s), `ping`, `time`. Template: **Homelab** (service ids `proxmox`, `docker`, `speedtest`).

### Camera snapshot (`camera_snapshot`, built-in mod `widgets`)
A still picture from a snapshot URL every `interval` seconds (at least 3), with basic auth or a bearer token. Home Assistant: `http://homeassistant.local:8123/api/camera_proxy/camera.front_door` with a long-lived token. Only a copy downscaled to the matrix size stays in RAM (image `<id>_image`); nothing is fetched while the display is off. Shown with the `camera` element.

## Notifications

Notifications appear as an overlay (10 s by default) and in the list
(`notification_list`, dashboard template). Ways to send one:

- The **overview** page in the UI (form)
- A **webhook** with the `notify_token` from the settings:

```sh
curl -X POST http://dotstage.local/api/notify \
  -H "Authorization: Bearer <notify_token>" -H "Content-Type: application/json" \
  -d '{"title": "Front door", "text": "Someone rang the bell", "color": "#ff4444", "duration": 10}'
```

`duration` 0 = list only, no overlay. The token can also be passed as `?token=…`.

**Home Assistant** (`configuration.yaml`):

```yaml
rest_command:
  dotstage_notify:
    url: "http://dotstage.local/api/notify"
    method: POST
    headers:
      Authorization: "Bearer <notify_token>"
    content_type: "application/json"
    payload: '{"title": "{{ title }}", "text": "{{ text }}", "color": "#ffaa00"}'
```

- From a **mod**: `api.notify("Title", "Text")`.

Data: `notify.count`, `notify.last_title`, `notify.last_text`, `notify.last_color`,
`notify.last_time`, `notify._list`. **Custom overlay:** System → Screens → Notification → **Edit**
(a scene with the id `notification`, starting from the built-in look); it is then shown instead of
the built-in overlay. See [Screens](scenes.md#screens-boot-notification-update).

## Variables

Small values you set from outside, e.g. from Home Assistant, a script or a button: they appear as
placeholders `{var.<name>}`. Same token as for notifications:

```sh
curl -X POST "http://dotstage.local/api/vars?token=<notify_token>" -H "Content-Type: application/json"   -d '{"mood": "focus", "timer_end": "+25m"}'
```

- Values are text, numbers or true/false; `null` deletes a variable. Names: letters, digits, `-`, `_`.
- `"+90s"`, `"+25m"`, `"+2h"`, `"+1d"` are turned into the Unix time that far from now, which is what
  timers and countdowns need (`{var.timer_end}`).
- Variables live in memory: after a restart they are gone. `GET /api/vars` lists them (login).

## Services with login (OAuth)

Spotify and Google only allow HTTPS or `http://127.0.0.1` as redirect address, which the Pi
cannot receive. Dotstage therefore uses a **"paste the address"** flow:

1. Create the service, enter the client ID (and secret, if needed), save.
2. **Connect** opens the provider's login page in a new tab.
3. After logging in, the browser lands on `http://127.0.0.1:8888/callback?code=…`.
   The page does not load, **that is intended**.
4. Paste the complete address from the address bar into Dotstage → **Finish**.

Tokens are stored in `<data>/secrets.json` (readable only by the user `dotstage`) and are refreshed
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
