# Referenz: Elemente und Services

_Automatisch erzeugt von `scripts/gen_docs.py` - nicht von Hand ändern. Die Beschreibungen stammen aus dem Code (englisch)._

Gemeinsame Felder aller Elemente: `name`, `x`, `y`, `visible`, `update_hz`, `render_hz` (siehe [Szenen](scenes.md)).

## Elemente (Kern)

### `circle`

(x, y) is the center, like DrawCircle in rpi-rgb-led-matrix.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `r` | int | `4` |  |
| `fill` | str \| None | `None` |  |
| `outline` | str \| None | `#ffffff` |  |
| `width` | int | `1` |  |

### `clock`

Local time via strftime, e.g. "%H:%M:%S".

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `format` | str | `%H:%M` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `align` | `left` \| `center` \| `right` | `center` |  |
| `shadow` | str \| None | `None` | 1px shadow color for text on images |

### `data_list`

Lines from a list in the data store, e.g. key "calendar._events" with format "{when} {title}". Each item's own "color" wins over the widget color.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `key` | str | `calendar._events` |  |
| `format` | str | `{when} {title}` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `lines` | int | `3` |  |
| `empty_text` | str | `-` |  |

### `date`



| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `format` | str | `%d.%m.%Y` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `align` | `left` \| `center` \| `right` | `center` |  |
| `shadow` | str \| None | `None` | 1px shadow color for text on images |

### `gif`

Animated GIF/WebP; frame timing comes from the file.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `asset` | str |  |  |
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `fit` | `none` \| `stretch` \| `cover` \| `contain` | `stretch` |  |

### `group`



| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |

### `image`

Image from the asset manager. fit "none" keeps the original size; otherwise it is scaled to w x h (0 = parent size).

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `asset` | str |  |  |
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `fit` | `none` \| `stretch` \| `cover` \| `contain` | `stretch` |  |

### `label`

Text in a box with optional background and border. w/h of 0 = parent size.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `text` | str | `Label` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `background` | str \| None | `None` |  |
| `border` | str \| None | `None` |  |
| `border_width` | int | `1` |  |
| `radius` | int | `0` |  |
| `align` | `left` \| `center` \| `right` | `center` |  |
| `padding` | int | `1` |  |
| `shadow` | str \| None | `None` | 1px shadow color for text on images |

### `line`



| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `x2` | int | `0` |  |
| `y2` | int | `0` |  |
| `color` | str | `#ffffff` |  |
| `width` | int | `1` |  |

### `notification_list`

Latest notifications, one per line: "HH:MM title" in the notification's color.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `font` | str |  |  |
| `lines` | int | `3` |  |
| `show_time` | bool | `True` |  |
| `empty_text` | str | `Keine Nachrichten` |  |

### `pixel`



| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `color` | str | `#ffffff` |  |

### `polygon`

points are relative to (x, y).

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `points` | list[list[any]] | `[[0, 0], [4, 0], [2, 4]]` |  |
| `fill` | str \| None | `None` |  |
| `outline` | str \| None | `#ffffff` |  |
| `width` | int | `1` |  |

### `rect`

w/h of 0 = up to the parent's edge.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `8` |  |
| `h` | int | `8` |  |
| `fill` | str \| None | `None` |  |
| `outline` | str \| None | `#ffffff` |  |
| `width` | int | `1` |  |
| `radius` | int | `0` |  |

### `scene`

Root of what is on screen. duration is the default time in the playlist.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `background` | str | `#000000` |  |
| `duration` | float | `10` |  |

### `scrolling_text`

Marquee. The text is drawn twice so the loop has no hole.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `text` | str | `Hello from Pyxel` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `speed` | float | `20` | pixels per second |
| `gap` | int | `16` |  |
| `shadow` | str \| None | `None` | 1px shadow color for text on images |

### `sky`

Animated background: sky color by time of day, stars at night, drifting clouds, rain or snow depending on the weather service.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `service` | str | `weather` |  |
| `particles` | int | `24` | raindrops / snowflakes / stars |

### `slideshow`

Images one after another with a cross-fade. Empty list = all uploaded images.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `assets` | list[str] | `[]` |  |
| `interval` | float | `8` | seconds per image |
| `fade` | float | `1` | cross-fade seconds |
| `fit` | `none` \| `stretch` \| `cover` \| `contain` | `cover` |  |
| `w` | int | `0` |  |
| `h` | int | `0` |  |

### `text`

Text with data placeholders, e.g. "{weather.temp:.0f}°C". Set update_hz to refresh them.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `text` | str | `Pyxel` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `align` | `left` \| `center` \| `right` | `left` |  |
| `shadow` | str \| None | `None` | 1px shadow color, keeps text readable on images |

### `video`

Video from Assets -> Videos (mp4, webm, mkv, mov). Needs ffmpeg on the system.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `asset` | str |  |  |
| `fit` | `none` \| `stretch` \| `cover` \| `contain` | `cover` |  |
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `fps` | float | `25` |  |
| `loop` | bool | `True` |  |

### `weather_icon`

Animated icon for the current weather. size 0 = height of the parent.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `service` | str | `weather` |  |
| `size` | int | `0` |  |

## Elemente aus Mods

### `bouncing_text`

Text bouncing around its area (DVD-logo style).

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `text` | str | `Hello!` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `speed` | float | `12` | pixels per second |

### `now_playing`

Cover, scrolling title, artist and a progress bar.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `service` | str | `spotify` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `artist_color` | str | `#1db954` |  |
| `bar_color` | str | `#1db954` |  |

## Services

Gemeinsame Felder: `id` (Präfix der Daten-Keys), `enabled`, `interval` (Sekunden).

### `dice` (Mod)

Rolls a die.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `interval` | float | `5` |  |
| `sides` | int | `6` |  |

### `google_calendar` (Mod)

Upcoming events of one calendar.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `interval` | float | `300` |  |
| `client_id` | str |  | OAuth client ID (type: Desktop app) |
| `client_secret` | str |  | OAuth client secret |
| `calendar_id` | str | `primary` | 'primary' or the calendar's ID |
| `days` | int | `7` | look ahead this many days |
| `max_events` | int | `10` |  |

### `http_json`

Fetch JSON and expose selected fields, e.g. fields={"price": "data.0.price"}.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `interval` | float | `60` | seconds between fetches |
| `url` | str | `https://` |  |
| `headers` | dict | `{}` |  |
| `fields` | dict | `{}` |  |

### `spotify` (Mod)

Current track: title, artist, album, is_playing, progress_ms, duration_ms, track_id. The cover is available as image asset "<id>_cover".

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `interval` | float | `5` |  |
| `client_id` | str |  | Client ID of your Spotify developer app |

### `system`

cpu_temp (°C), load, ip, hostname, uptime_h.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `interval` | float | `10` |  |

### `weather`

Current weather from open-meteo.com (no API key): temp, feels_like, humidity, wind, code, text, is_day, today_min, today_max, sunrise, sunset (HH:MM), sunrise_h, sunset_h.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `interval` | float | `900` |  |
| `latitude` | float | `52.52` |  |
| `longitude` | float | `13.41` |  |
