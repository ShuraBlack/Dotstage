# Data sources

For anyone who wants live data on the display. At the end you know how data sources (called
*services* in the web interface) work and what each built-in one provides. Home Assistant has its own
page: [Home Assistant](home-assistant.md); Spotify and Google Calendar need a sign-in:
[Spotify and Google Calendar](accounts.md).

Most sources need no account or API key. Those that do say so below, and their form in the web
interface explains where to get the key.

![The Services page with sources grouped by topic and their current values](../img/ui/services.png)

Services fetch data in the background and put it into the **data store** as flat keys
`<service-id>.<field>`, e.g. `weather.temp`. Scenes read them via [placeholders](../using/scenes.md#placeholders).

- Create them on the **Services** page: pick a type, give it an id (it becomes the prefix), fill in the fields.
- **Changing the id** (edit the service) rewrites every scene and playlist that uses it: placeholders,
  `service` fields, data keys in conditions/lists/charts and the cover image `<id>_cover`. Its values
  and OAuth login move along.
- The scene editor lists the services a scene reads from under **Data from** (placeholders, `service`
  fields, list keys): green = set up; a missing one has **set up**, which saves the scene, opens the
  create dialog with the right type and id and comes back to the scene afterwards. The template
  picker shows what a template still needs.
- `interval`: seconds between two fetches. "Fetch now" fetches immediately. While the display is off
  (brightness 0), services don't fetch; MQTT and the FRITZ!Box calls stay connected.
- Errors are shown on the service (`<id>._error`). The display keeps running with the last values.
  A failed fetch is repeated after 30 seconds, then after 1, 2, 4 … minutes, at most after the
  `interval` and never faster than the source allows.
- Services that ask several sources (`homeassistant`, `markets`, `rss`, `ical`) name the ones that did not
  answer in `failed`; the value only exists while something is missing.
- `<id>._stale` becomes true when fetching keeps failing and the values are older than two intervals
  (at least a minute). Use it in a [condition](../using/scenes.md#conditions-on-elements), e.g. show
  the temperature only while `weather._stale` *is not set*, or a small warning icon while it *is set*.
- Configuration: `<data>/services.json`. Secret fields (passwords, client secrets) are only shown
  masked in the UI.

## Your place

Set it once under **System → Display & server → Location**. Every service with `latitude`/`longitude`
(weather, air quality, rain, aircraft, earthquakes, fuel prices, weather warnings, ISS) uses it while those
fields are empty; fill them in only for a service that should look somewhere else. Below the
coordinates, **Search address or place** looks the place up on OpenStreetMap (from your browser,
not the Pi) and fills in both numbers; a small map shows the point.

## Basics

### `system`
`hostname`, `ip`, `cpu_temp` (°C), `load`, `uptime_h`, `time`.

### System (additions)
Besides `cpu_temp`, `load`, `ip`, `hostname` and `uptime_h`, the service reports `cpu` (usage in %),
`ram` (memory used in %) and `disk` (root file system used in %). It keeps the last 60 values of CPU,
temperature and RAM as `system._history_cpu`, `_history_temp` and `_history_ram` (10 minutes at the
default interval), so a `graph` element has data as soon as its scene appears. On Windows/macOS only
the available values are reported. Template: **System**.

### `time`
Local date and time as values, mainly for showing or hiding elements by time (element **condition**
`time.night` *is set*). `windows`: named time windows `{name, start, end, days}` (`days`: 0 = Monday,
empty = every day); each gives `<name>` = `true` inside, `false` outside. End before start runs over
midnight, the night then counts to the evening's weekday (same rules as the brightness schedule, [sunrise and sunset](../using/playlist.md#sunrise-and-sunset) included).
Always there: `hour`, `minute`, `hhmm` (`1430`; `time.hhmm > 2200` works in a condition), `time`
(`14:30`), `date` (`2026-12-24`), `day`, `month`, `year`, `weekday` (1 = Monday … 7 = Sunday),
`weekday_name` (in `lang`), `week` (ISO), `day_of_year`, `weekend`. Default interval 5 s.

```json
{"type": "time", "id": "time", "windows": [{"name": "night", "start": "22:00", "end": "06:00", "days": []}]}
```

### `http_json`
Any JSON API. `url`, optional `headers` and `fields`: name → path in the JSON.

```json
{"type": "http_json", "id": "btc", "url": "https://api.coinbase.com/v2/prices/BTC-EUR/spot",
 "fields": {"price": "data.amount"}, "interval": 120}
```

gives `{btc.price}`. List indices work too: `items.0.name`.

### Formula (`formula`, built-in mod)
Computes values from other services' data, no code needed. Each formula has a `name` and an `expr` such as `{weather.feels_like} - {weather.temp}`: numbers, `{service.key}` references, `+ - * / % **`, comparisons, `a if cond else b`, `min`, `max`, `abs`, `round`. Optional `format` (e.g. `.1f`) and `levels` (`[{"below": 0, "label": "cold", "color": "#4da6ff"}, …]`) add `{formula.<name>_level}` and `{formula.<name>_color}`. A missing or non-numeric key leaves only that result empty. Formulas read the latest stored values, so right after a start they can lag one interval behind. Template: **Formula** (shows the formula named `value`).

### History (`history`, built-in mod)
Records values of your other services, so a `graph` can show hours or days, e.g. the temperature since
yesterday; the history survives restarts. `values`: name → data key, e.g. `temp` → `weather.temp`
(numbers only). `hours`: time span of the curves, up to 168 (a week); it can be changed at any time, a
week is always kept. Then set the graph's data source to `history._temp`. A curve has at most 32
points, each an average, so short peaks look flatter. While Dotstage or the display is off nothing is
recorded and the curve stays at its last value. Saved every 15 minutes to
`<data>/mod-data/history/values.json` to spare the SD card. A value that is no longer recorded is
forgotten after a week. The history is part of an export or backup only with the additional data
(installed mods).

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

## Weather and environment

### `weather`
Current weather from [open-meteo.com](https://open-meteo.com) (free, no API key).
Fields: `latitude`, `longitude`, `lang`. Values: `temp`, `feels_like`, `humidity`, `wind`, `code`
(WMO code), `text` (short description in the service's `lang`, e.g. "partly cloudy" / "wolkig"), `is_day`, `today_min`,
`today_max`, `sunrise`, `sunset` (HH:MM), `sunrise_h`, `sunset_h`. The `sky` and `weather_icon`
elements read these values (field `service`).

### Forecast (weather service)
Besides the current values, `weather` publishes two lists. `weather._daily` has one entry per day,
today first (**Days ahead**, default 4): `{day, date, code, min, max, precip}`. `day` is
"Today"/"Heute" or the short weekday in the service's language, `code` is the WMO weather code and
`precip` is the chance of rain in %. `weather._hourly` covers the next 24 hours from the current
hour: `{hour, temp, code, precip}`, with `hour` like `"14"`. The `forecast` element draws `_daily`
as columns; a `graph` with data source `weather._hourly` and field `temp` draws the temperature
curve. Template: **Forecast**.

### Sun & moon (weather service)
Besides `sunrise` and `sunset`, the weather service publishes the moon phase, computed from the date
(no extra API): `moon_phase` (0 = new moon, 0.5 = full moon), `moon_illumination` in percent and
`moon_name` (e.g. "waxing crescent"). The element `moon` draws the current phase; the template
**Sun & moon** shows it together with sunrise and sunset.

### Air quality & pollen (`air`, built-in mod)
Air quality from [open-meteo.com](https://open-meteo.com/en/docs/air-quality-api), no API key: `aqi`
with `aqi_text` and `aqi_color` on the European (0–100+) or US (0–500) scale, `pm2_5`, `pm10`,
`no2`, `ozone`, `uv`, `aqi_level` (0-5), `aqi_index` (the scale), `european_aqi` and `us_aqi`, and pollen (alder, birch, grass, mugwort, olive, ragweed; Europe only):
`pollen` (strongest type), `pollen_text`, `pollen_color`, `pollen_level` (0-4), `pollen_value` and the list `_pollen`. Data changes
hourly; an interval of 30–60 minutes is enough. Elements: `aqi_gauge`, `pollen_bars`. Templates:
**Air quality**, **Pollen**.

### Rain in the next 2 hours (`nowcast`, built-in mod)
Rain in 15-minute steps from open-meteo.com; free, no API key. Values: `summary` (e.g. *Rain in 30 min*, *Snow in 15 min*, *Dry for 2 h*), `rain_now`, `snow` (it snows instead of rains), `rain_mm` (current 15 min), `total_mm` (next 2 h), `minutes` (until rain starts/stops) and the list `_rain` (8 values in mm) for a `graph` with style *bars*. Template: **Rain forecast**.

### Weather warnings (`weather_warnings`, built-in mod)
Official warnings of the German Weather Service (DWD) for your place, via [Bright Sky](https://brightsky.dev); free, no API key, Germany only. The worst current warning comes first. Values: `active` (true while a warning is in force), `count`, `severity` (minor, moderate, severe, extreme), `level` (0-4), `event` (e.g. FROST), `headline`, `description`, `color` (DWD color: yellow, orange, red, violet), `until`, `location` and the list `_alerts`. Template: **Weather warning**; give it the playlist condition `weather_warnings.active` **set** so it only shows during a warning.

### Water level (`pegel`, built-in mod)
Water level of a gauge on German federal waterways from [PEGELONLINE](https://www.pegelonline.wsv.de); free, no API key. **Station:** gauge name (e.g. `DRESDEN`) or UUID. Values: `level` (cm), `change` (cm in the last hour), `trend` (rising, falling, steady), `trend_text`, `time`, `station`, `water` and `_history` (last 24 h) for a `graph`. Templates: **Water level** and **Water in motion** (element `water_level`: waves as high as the level lies between the lowest and highest one of the last 24 hours, not the real depth).

### Sensors on the Pi (`bme280`, `light_sensor`, `motion`, built-in mod `sensors`)
Sensors wired to the Pi. I²C (SDA GPIO 2, SCL GPIO 3) has to be turned on with `sudo raspi-config`.
- `bme280`: Bosch BME280 or BMP280 (0x76/0x77) → `temp` (°C), `humidity` (%, BME280 only), `pressure` (hPa). *Temperature offset* corrects self-heating next to the matrix, *altitude* gives sea-level pressure. Template: **Indoor climate**.
- `light_sensor`: BH1750 (0x23/0x5C) → `lux`. *Auto brightness* maps lux min..max onto a brightness range (logarithmic, never off, not saved).
- `motion`: PIR sensor on a GPIO pin (default 19, free with one chain on common adapters; needs `python3-libgpiod` v2 or `python3-lgpio`) → `motion`, `last_motion`. Turns the display off after *off after* minutes without motion and restores it at the next motion. A display you turned off stays off, and so does one the brightness schedule turned off.

Dotstage drops root rights after start, so its process needs the `i2c` and `gpio` groups:
`sudo systemctl edit dotstage`, add `[Service]` and `SupplementaryGroups=i2c gpio`, then restart.

## Calendar, tasks and mail

### iCal calendar (`ical`, built-in mod)
Upcoming events from any iCal/ICS address – Google Calendar ("Secret address in iCal format"),
Nextcloud ("Copy subscription link"), Outlook/Microsoft 365 ("Publish a calendar" → ICS link) or
iCloud ("Public Calendar"); `webcal://` works too. No sign-in. Under **Calendars** enter one address
per row, optionally with a marker color such as `#ff7a59`. Recurring events (daily, weekly incl.
weekdays, monthly incl. "2nd Tuesday" or "last day", yearly), all-day events, time zones and excluded
dates are supported. With the ID `calendar` the keys match the Google Calendar service
(`next_title`, `next_when`, `count`, `_events`), so the templates **Upcoming**, **Next event** and
**Events** all work. `next_color` is the calendar's color, `_later` the list without the next event. `today` counts the events of today; a birthdays-only calendar with the ID
`birthdays` drives the template **Birthday** (mod `seasonal`).

### Bin day (`ical`, built-in mod)
Most cities publish their waste collection calendar as an iCal address. Add a second `ical` service
with the id `waste` and use the template **Bin day** or the element `waste_pickup`: the next
pickups with a bin in the matching color (residual, organic, paper, packaging, glass, detected from
words like "Rest", "Bio", "Papier", "Gelber Sack", "Glas") and "today", "tomorrow" or weekday and
date. A pickup tomorrow is highlighted. Own words and colors go into **Bin types**.

### Public holidays (`holidays`, built-in mod)
Next holidays from [Nager.Date](https://date.nager.at), no key. **Region** `DE` (nationwide only) or `DE-BY`. Values: `name`, `date`, `when`, `days`, `countdown`, `is_today`, `count`, lists `_items` and `_later` (without the next one). Template: **Next holiday**.

### On this day (`onthisday`, built-in mod)
Historic events of today's date from Wikipedia (de/en), no key. Each fetch shows the next one. Values: `year`, `text`, `years_ago`, `count`, list `_items`. Template: **On this day**.

### Todoist (`todo`, built-in mod)
Open tasks matching a Todoist filter (default `today | overdue`); token from Settings → Integrations → Developer. Values: `count`, `title`, list `_items` (`{title, due, priority}`). Template: **Tasks**.

### Mail (`mail`, built-in mod)
Unread count of an IMAP folder (SSL). Never downloads mails; optional **Preview** shows sender and subject of the newest unread mail (it stays unread). Gmail needs an app password; Outlook.com needs OAuth and does not work. Values: `unread`, `color`, `from`, `subject`. Template: **Mail**.

### Phone notifications (`ntfy`, built-in mod)
Notifications from your phone through [ntfy](https://ntfy.sh) (ntfy.sh or your own server, no account
needed). The phone publishes to a topic, Dotstage fetches it every 10 s, so it works from anywhere
without opening ports. On ntfy.sh anyone who knows the topic can read it: pick a long random name,
e.g. `dotstage-k3v9q2xh7m`. A protected topic on your own server takes an access token.

- **Android, every notification:** in MacroDroid a macro with the trigger *Notification received*
  (pick the apps) and the action *HTTP request*: POST to `https://ntfy.sh/<topic>`, headers
  `Title: [notification_title]` and `Tags: [app_name]`, body `[notification]`. Tasker works the same.
- **iPhone:** iOS does not let apps read other apps' notifications; a Shortcuts automation (e.g.
  *Message received*) can send single events with *Get contents of URL*.
- **By hand:** `curl -H "Title: Front door" -H "Tags: Doorbell" -d "Someone rang" ntfy.sh/<topic>`.

Convention: title = notification title, message = its text, first tag = app name (each app gets its
own color; ntfy priority 5 is red). **Pop-up** also shows new messages as Dotstage
[notifications](webhooks.md#notifications) (overlay and `notification_list`); messages from before the
start only fill the card. Values: `app`, `title`, `text`, `time`, `color`, `count` (messages of the
last *Keep* minutes), `more` (`+2`), list `_items`. Element: `phone_card`. Template: **Phone**.

## Getting around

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
`departure_board`, template **Departures**; `stop_view`, template **At the stop**: the next buses and
trains come closer during their last 10 minutes, wait at the stop while the board says "now" and leave
on time.

**Destination** (optional, a stop ID found the same way): instead of everything leaving the
station, the board lists the next connections from the station to there. Each row shows the first
line, "<destination> · <travel time> min" plus the lines you change to (e.g. `+U2 +100`) and the
minutes until it leaves. Connections using a switched-off product are left out. Extra values:
`transit.destination`, `transit.next_duration` (minutes), `transit.next_transfers` and
`transit.next_arrival` (HH:MM); rows also carry `duration`, `transfers` and `arrival`.

### Aircraft overhead (`flights`, built-in mod)
Aircraft near a place from [adsb.lol](https://adsb.lol), free and without an API key. The data is under the [ODbL](https://opendatacommons.org/licenses/odbl/) (© adsb.lol contributors). Set `latitude`, `longitude` and `radius_km`; planes on the ground are not counted. Values: `count` and the nearest aircraft's `callsign`, `type` (ICAO code, e.g. A320), `altitude` (m), `speed` (km/h over ground), `distance` (km) and `heading` (degrees, 0 = north). They are empty while nothing is in range. Interval: 15 s by default, at least 10 s. Templates: **Plane overhead** and **Sky with planes**, drawn by the element `flight_sky`: north is at the top, you are the pulsing dot in the middle, the ring is the radius, the nearest plane is yellow. Between two fetches the planes fly on with their last speed and heading. In the playlist, give both the condition `flights.count > 0` so they only show when something is flying over.

### ISS tracker (`iss`, built-in mod)
Current ISS position from [wheretheiss.at](https://wheretheiss.at); free, no API key. Values: `latitude`, `longitude`, `altitude` (km), `speed` (km/h), `distance` (km from your place), `night`, `sunlit` and `visible` (within 1500 km, dark at your place, ISS in sunlight; a rough hint, not a pass prediction). Templates: **ISS** (show it with the playlist condition `iss.visible` **set**), **ISS on the world map** (element `iss_map`: day and night, your place, the ISS and the track of its next orbit) and **ISS around the globe** (element `iss_globe`: the same on a turning earth). The track is calculated and appears after the second fetch; it needs an interval of 10 minutes or less.

### Aurora alert (`spaceweather`, built-in mod)
Planetary Kp index from the [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov/products/planetary-k-index); free, no API key. **Threshold** is the Kp from which aurora is likely at your place; empty = estimated from the latitude in the settings (about 6 in northern Germany, 7 in the south). Values: `kp` (now), `kp_max` (highest value of the next 24 hours, forecast included), `level` (quiet, active, storm G1-G5), `storm` (G1-G5 of `kp_max`, empty below), `threshold` and `aurora_likely` (`kp_max` reaches the threshold). Template: **Aurora alert**, on the aurora effect; show it with the playlist condition `spaceweather.aurora_likely` **set**.

### Rocket launches (`launches`, built-in mod)
The next launches worldwide from [The Space Devs Launch Library 2](https://thespacedevs.com/llapi); free, no API key, but only 15 requests an hour, so the interval is one hour by default (at least 10 minutes). Values of the next launch: `name`, `rocket`, `mission`, `provider`, `pad`, `location`, `status` (Go, TBD, TBC, Hold …), `net` (local start time), `net_ts` (Unix time for the countdown element), `countdown` (text as of the last fetch), `count` and the list `_launches` with the same fields. Templates: **Next launch** with a live countdown and **Launch pad** (element `launch_pad`: the rocket steams on its pad and lifts off at T-0 if the status is Go).

### Earthquakes (`quakes`, built-in mod)
Recent earthquakes from the [USGS](https://earthquake.usgs.gov/earthquakes/map/) catalog; free, no API key. Set a minimum magnitude (default 4.5), a radius in km around your place (0 = worldwide) and how many days back to look. Values of the strongest quake: `mag`, `place` (English, from the USGS), `time`, `ts` (Unix time), `depth` (km), `distance` (km from your place), `latitude`, `longitude`; of the newest: `latest_mag`, `latest_place`, `latest_time`; `count` and the list `_quakes` (newest first). The values are empty while there is none. Templates: **Earthquake** and **Earthquake map** (element `quake_map`: every quake as a dot, waves around the strongest one); show them with the playlist condition `quakes.count > 0`.

### Fuel prices (`fuel`, built-in mod)
Prices of German petrol stations from [Tankerkönig](https://creativecommons.tankerkoenig.de) (data from the MTS-K, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). You need a free API key from creativecommons.tankerkoenig.de. Enter the coordinates of your place, a search radius in km (max. 25) and the fuel type (`e5`, `e10` or `diesel`); the minimum interval is 5 minutes, as Tankerkönig asks. Values: `price` (EUR/l at the cheapest open station), `brand`, `name`, `street`, `place`, `dist` (km), `open`, `count`, `level`/`color`, and the list `_stations` (cheapest first; each with `level` cheap, normal or expensive and a `color`, compared with the other stations). Template: **Fuel price**.

### Motorway traffic (`autobahn`, built-in mod)
Jams, warnings and closures on German motorways from the official [Autobahn API](https://autobahn.api.bund.dev) of Die Autobahn GmbH; free, no API key, messages in German. Enter the motorways (e.g. `A3`, `A5`) and optionally a filter: only messages whose section or direction contains it (e.g. `Frankfurt`). Values: `count` (warnings), `jams`, `closures` (current ones, also of exits and entries); of the warning with the longest delay: `road`, `location`, `direction`, `event` (e.g. "Im Stillstand"), `delay` (minutes) and `text`; `ticker` (all warnings in one line) and the list `_items`. Templates: **Motorway traffic** and **On the motorway** (element `road_view`: the lower side shows your roads, dense and slow in a jam, slower the longer the delay); show them only on jams with the playlist condition `autobahn.jams` **set**.

### DHL parcels (`parcels`, built-in mod)
Tracks DHL shipments with the "Shipment Tracking - Unified" API; the free API key comes from
[developer.dhl.com](https://developer.dhl.com) (My Apps → create app). One tracking number per row
with an optional name. The free plan allows 250 requests a day, i.e. up to 5 parcels at the default
interval of 30 minutes. Values: `count`, `delivered_count`, `next` and the list `_items` with
`{label, status, status_code, eta, color}`. Templates: **Parcels** and
**Parcel on its way** (element `delivery_view`: a van drives from the depot to your house; it shows the
status, not the real position, DHL doesn't tell that).

## Smart home and homelab

### Home Assistant (`homeassistant`, built-in mod)
How it fits together with MQTT, notifications and cameras: [Home Assistant](home-assistant.md).

States of selected [Home Assistant](https://www.home-assistant.io) entities via the REST API.
Needs the address (e.g. `http://homeassistant.local:8123`), a long-lived access token (HA profile →
Security) and the entity ids, one per line. Values: `{homeassistant.sensor.outdoor_temperature}`
(numbers stay numbers, so they can be formatted and compared in playlist conditions; `on`/`off`
as text), plus `….unit` and `….name`. For `https://` with a self-signed certificate, turn off
**Verify TLS**. The template **Home Assistant** uses example ids that you adjust in the editor.

### MQTT (`mqtt`, built-in mod)
Subscribes to topics on an MQTT broker (host, port, optional user/password and TLS). Each **Topics** entry maps a name to a topic, optionally followed by a space and a JSON path: `temp` → `zigbee2mqtt/living temperature` gives `{mqtt.temp}`; wildcards work. A **notification topic** turns messages (plain text or JSON `{"title", "text", "color"}`) into notifications. **Home Assistant** publishes the matrix via MQTT discovery: a light (on/off, brightness), a scene select (`playlist` = none pinned), a playlist select and a sensor with the current scene. The connection stays open while the display is off, so Home Assistant can switch it back on. Turning discovery off later leaves the retained configs on the broker; delete them there. Template: **MQTT value**.

### FRITZ!Box (`fritzbox_calls`, `fritzbox`, built-in mod `fritzbox`)
**Calls** (`fritzbox_calls`): the call monitor of an AVM FRITZ!Box (TCP port 1012; switch it on once by dialing `#96*5*` on a phone at the box, `#96*4*` switches it off). Dotstage keeps the connection open, reconnects with a growing pause (up to 5 minutes) and stays connected while the display is off, so no call is lost. Each incoming call can pop up as a notification. **Names** maps phone numbers to names (`+49…` and `0…` both match). Values: `ringing`, `who` (name, number or *withheld*), `caller`, `name`, `callee` (your number that was called), `time` (HH:MM of the last call) and `missed` (today; calls the answering machine took count as missed). With the playlist condition `fritzbox_calls.ringing` **set** the template shows while the phone rings.

**Internet** (`fritzbox`): the box's UPnP status on port 49000, no password; tick **Home Network → Network → Network Settings → Transmit status information over UPnP**. Values: `online`, `color` (green/red), `down`/`up` (Mbit/s right now), `down_max`/`up_max` (link rate, with DSL the sync rate), `down_pct`/`up_pct` (use of the link in %) and, with **External IP** on, `ip`. Interval: 5 s by default. Templates: **Phone call**, **Internet** and **Data flow** (element `data_flow`: packets run faster the more of the line is in use).

### Camera snapshot (`camera_snapshot`, built-in mod `widgets`)
A still picture from a snapshot URL every `interval` seconds (at least 3), with basic auth or a bearer token. Home Assistant: `http://homeassistant.local:8123/api/camera_proxy/camera.front_door` with a long-lived token. Only a copy downscaled to the matrix size stays in RAM (image `<id>_image`); nothing is fetched while the display is off. Shown with the `camera` element.

### Server status (`uptime`, built-in mod)
Checks whether your servers are reachable, one target per row with an optional name: an http(s) address is up when it answers with a status below 400 (redirects are followed), `host:port` (e.g. `192.168.1.1:53`, `[::1]:22`) when a TCP connection opens. No ping (ICMP needs root); each check waits at most 5 seconds. Values: `up`, `down`, `all_up`, `down_names` (comma-separated), `status` (`OK` or `2 DOWN`), `color` (green/red) and the list `_checks` with `{name, up, ms, color}`, down ones first. Template: **Server status**; with the playlist condition `uptime.down` *is set* it only shows when something is down.

### Ad blocker (`adblock`, built-in mod)
Stats from Pi-hole v6 (sign in with the web password or an app password; empty if the Pi-hole has none), older Pi-hole v5 (`pihole5`, with the API token) or AdGuard Home (`adguard`, user and password). Values: `queries`, `blocked`, `percent` (blocked share, one decimal), `enabled` (blocking on) and `color` (green when on, red when off). Pi-hole counts today; AdGuard Home counts over its statistics period (24 h by default). With `https://` and the self-signed certificate of Pi-hole v6, turn off **Verify TLS**. Template: **Ad blocker**.

### 3D printer (`printer3d`, built-in mod)
Print progress from OctoPrint (API key from Settings → Application Keys) or Klipper via Moonraker (Mainsail/Fluidd; key only if Moonraker requires sign-in). Values: `state` (`idle`, `printing`, `paused`, `done`, `error`), `printing` (true while printing), `progress` (0-100), `file`, `time_left` (e.g. `1h05m`, empty when unknown), `hotend` and `bed` (°C, `--` when the printer is offline). For `https://` with a self-signed certificate (e.g. OctoPi), turn off **Verify TLS**. Templates: **3D printer** (progress bar and time left) and **Print in progress** (element `print_view`: a little boat grows with the progress, whatever you print); with the playlist condition `printer3d.printing` *is set* they only show while printing.

### Homelab (`proxmox`, `docker`, `speedtest_tracker`, built-in mod `homelab`)
Proxmox VE (API token with PVEAuditor; **Verify TLS** is off by default because of Proxmox' self-signed certificate, turn it on if yours is valid): `cpu`, `mem` (%), `mem_used`/`mem_total` (GB), `nodes_online`/`nodes`, `vms_running`/`vms`, `lxcs_running`/`lxcs`, `running`/`guests` (both together), `status`, `color`, lists `_guests`, `_nodes`. Docker (`unix:///var/run/docker.sock`, or a read-only socket proxy over http): `total`, `running`, `stopped`, `unhealthy`, `status`, `color`, list `_containers`. Speedtest Tracker (API token with results:read; Dotstage runs no tests itself): `download`, `upload` (Mbit/s), `ping`, `time`, `healthy`. Template: **Homelab** (service ids `proxmox`, `docker`, `speedtest`).

### GitHub (`github`, built-in mod)
Status of a repository (`owner/name`): the latest Actions run on the default branch as `ci`
(`success`, `failure`, `running`) with `ci_color` and the workflow name `ci_name`, plus `open_prs`,
`open_issues` (without pull requests), `stars` and `repo`. Public repositories work without a token.
Without a token GitHub allows 60 requests per hour and one fetch needs three, so the interval
defaults to 5 minutes. Template: **GitHub**.

## Money and energy

### Stocks & crypto (`markets`, built-in mod)
Prices of cryptocurrencies from CoinGecko or of stocks, ETFs and indices from Yahoo Finance, free
and without an API key. Per service choose the `source` (`crypto` or `stock`) and comma-separated
symbols, e.g. `bitcoin,ethereum` or `AAPL,SAP.DE,^GDAXI`; for both, create two services. Each
symbol gives `<symbol>_name`, `<symbol>_price`, `<symbol>_change_pct`, `<symbol>_color` (green/red) and
the list `_<symbol>` (field `price`) for a `graph`. The symbol is written in lowercase with `_` for
other characters: `SAP.DE` → `{markets.sap_de_price}`. The same values by position: `s1_name`,
`s1_price` … `_s1`, `s2_name` …; plus `count`. The template **Ticker** shows the first two symbols.

### Electricity price (`energy`, built-in mod)
Hourly day-ahead electricity prices for Germany or Austria from aWATTar, free and without an API
key, in ct/kWh. With a surcharge (grid fees, taxes) and VAT you get close to the real price of a
dynamic tariff. Values: `now`, `min`, `max`, `cheapest_at`, `level` (cheap/normal/expensive),
`color` and the list `_hours` for a bar chart. Template: **Electricity price**.

### Green power (`gridmix`, built-in mod)
How green the German electricity is right now, from [Energy-Charts](https://www.energy-charts.info)
by Fraunhofer ISE; free, no API key, Germany only. Values: `share` (renewable share of the load,
%), `signal` (Energy-Charts traffic light: 2 green, 1 yellow, 0 red, -1 red for grid congestion),
`level` (green/yellow/red), `color`, `best_hour` and `best_share` (the hour with the highest share in
the forecast, e.g. for the washing machine), `solar`, `wind` (% of the load), `co2` (g CO2 per kWh)
and the list `_hours` for a bar chart. Templates: **Green power** and **Power
landscape** (element `power_landscape`: wind turbines, sun and a smoking power station follow the
shares of wind, solar and non-renewable power); show them only on green power with
the playlist condition `gridmix.level` **=** `green`.

### Solar power (`solar`, built-in mod)
What your PV system or balcony power plant delivers, read from the device on your network, no
cloud. `source`: `opendtu` ([OpenDTU](https://www.opendtu.solar) for Hoymiles micro inverters),
`fronius` (Solar API v1; turn it on under Communication → Solar API), `shelly` (a Plus/Pro/Gen3/Gen4
plug, PM or EM measuring the inverter) or `shelly_gen1` (Plug S, 1PM, EM, 3EM). User and password
only if the device asks (basic auth: OpenDTU user `admin`, Shelly Gen1); Shelly Gen2+ with a password
is not supported. Values: `power` (W), `producing`, `percent` (of the `peak` setting, 800 W by
default), `energy_today` and `energy_total` (kWh), the list `_history` (power every 10 minutes, kept
in RAM) and, from Fronius only, `grid` (W, + = from the grid, - = feeding in), `load` (W) and
`battery` (%). A Shelly or Fronius GEN24 has no daily counter, so today counts from midnight or from Dotstage's
start. SMA (Modbus/Speedwire) and AhoyDTU are not supported; AhoyDTU can publish to the `mqtt`
service. Templates: **Solar power**, **Sun power now** and **Energy flow** (element `solar_flow`: lights
run between sun, house, grid and battery; without a Fronius only from the sun to the house).

## Music, video and news

### Now playing from other players (`media`, built-in mod)
`jellyfin` (server URL + API key), `plex` (server URL + token), `lastfm` (user + API key), `mpd` (host, port, password) and `sonos` (speaker IP, no account) publish the same values as `spotify` (`title`, `artist`, `album`, `is_playing`, `progress_ms`, `duration_ms`, `track_id`, `position`, `length`, `progress`, `tint`, `accent`; see [Spotify](accounts.md#spotify)) and the cover as image `<id>_cover`, so the **Now playing** element works with any of them. Give the service the id `media` for the template **media/now-playing**. Last.fm has no progress, MPD no cover; for grouped Sonos speakers use the group coordinator.

### Twitch & YouTube (`twitch`, `youtube`, built-in mod `streams`)
**`twitch`:** whether a channel is live. It needs the client ID and client secret of a free app from the [Twitch developer console](https://dev.twitch.tv/console/apps) (client type *Confidential*) and the channel's login name. The app access token is cached until it expires. Values: `live`, `viewers`, `title`, `game`, `name`. Template: **Live on Twitch**; show it with the playlist condition `twitch.live` is set.

**`youtube`:** channel statistics from the YouTube Data API v3. It needs an API key from the Google Cloud console with the API enabled, and the channel ID (starts with `UC`). Values: `subscribers` (empty if the channel hides it; YouTube rounds it), `views`, `videos`, `name`. Template: **Subscribers**. Both services poll every 60 s at most; 5 minutes is the YouTube default.

### Mastodon & Bluesky (`mastodon`, `bluesky`, built-in mod `social`)
Follower counts of public profiles, without login or API key. **`mastodon`:** the full account address, e.g. `@Gargron@mastodon.social`; asked from the account's own instance. **`bluesky`:** the handle, e.g. `name.bsky.social`, from Bluesky's public API. Values of both: `followers`, `following`, `posts`, `name` (display name), `handle` and `change` (followers gained since the end of yesterday, negative when lost; kept in RAM, so after a restart it counts from then). Templates: **Mastodon followers** and **Bluesky followers**.

### Picture of the day (`picture_of_day`, built-in mod)
A new picture every day from NASA's [Astronomy Picture of the Day](https://apod.nasa.gov) (works with the shared `DEMO_KEY`; an own free key comes from [api.nasa.gov](https://api.nasa.gov)) or the [Wikimedia Commons picture of the day](https://commons.wikimedia.org/wiki/Commons:Picture_of_the_day) (no key). On APOD video days the video's preview picture is shown, or the latest picture before it. The picture is downloaded only when it changes, checked by decoding it (up to 8 MB) and kept in RAM, downscaled to the matrix size, as the image `<id>_image`. Values: `title`, `source`, `date`, `credit` (author or copyright; for Commons with the licence) and `image`. Template: **Picture of the day**.

### RSS (`rss`, built-in mod)
Headlines from any RSS or Atom feeds (one address per line), no API key; several feeds are merged
by date. Values: `headlines` (all titles, for a scrolling ticker), `title`, `source`, `count` and
the list `_items` with `{title, source, time}`. Template: **News ticker**.

## Sports

### Football (`bundesliga`, built-in mod)
Scores and fixtures from [OpenLigaDB](https://www.openligadb.de), a free community database; no API key needed. **League** is the OpenLigaDB shortcut: `bl1` Bundesliga, `bl2` 2. Bundesliga, `bl3` 3. Liga, `dfb` DFB-Pokal. **Team** is part of a team name, e.g. `Bayern` or `St. Pauli`. The service then shows that team's running match, otherwise its last result for one day, otherwise its next match, plus its table position. Without a team it shows a match of the current matchday. Results are entered by volunteers and can lag a little; the minute is estimated from the kickoff. Values: `home`, `away`, `home_goals`, `away_goals`, `score` ("2:1", "-:-" before kickoff), `state` (upcoming, live, finished), `minute`, `kickoff`, `status` (minute, kickoff or date, ready to show), `color` (by state), `round` (e.g. "12. Spieltag"), `position` and `points`. Template: **Match**.

### Formula 1 (`f1`, built-in mod)
Next race, last podium and driver standings from the [Jolpica API](https://github.com/jolpica/jolpica-f1) (Ergast successor); no API key. **Standings** sets the number of drivers in the list. Values: `race`, `race_short`, `season`, `round`, `circuit`, `locality`, `country`, `race_time`, `quali_time`, `race_ts` and `quali_ts` (Unix time for the countdown element), `last_race`, `p1`–`p3`, `leader`, `leader_points`, lists `_standings` and `_podium`. Between seasons the next-race values are empty (use the condition `f1.race` *is set*). Templates: **Next race** (needs the `clocks` mod), **Driver standings**.

### Scores (`scores`, built-in mod)
Live scores from ESPN's public scoreboard (unofficial, no API key). **Sport**/**League** are ESPN names, e.g. `basketball`/`nba`, `soccer`/`eng.1`. **Team** is an abbreviation or part of a name. Shows the team's running game, else its last result for a day, else its next game (current day only; NFL: the week). Values: `home`, `away`, `home_abbr`, `away_abbr`, `home_score`, `away_score`, `score`, `state`, `clock`, `kickoff`, `status`, `color`, `league`, list `_games`. Template: **Game**.
