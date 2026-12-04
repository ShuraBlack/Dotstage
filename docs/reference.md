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

Local time via strftime, e.g. "%H:%M:%S"; %a/%A/%b/%B in German with lang "de".

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `format` | str | `%H:%M` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `color2` | str \| None | `None` | second color: gradient from top to bottom |
| `scale` | int | `1` | enlarge the font; smoothed (EPX) |
| `blink` | bool | `False` | colon blinks every second |
| `lang` | `de` \| `en` | `de` |  |
| `align` | `left` \| `center` \| `right` | `center` |  |
| `shadow` | str \| None | `None` | 1px shadow color for text on images |

### `data_list`

Lines from a list in the data store, e.g. key "calendar._events" with prefix "{when}" and format "{title}". An item's own "color" wins over the marker color.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `key` | str | `calendar._events` |  |
| `format` | str | `{title}` |  |
| `prefix` | str | `{when}` | drawn first in prefix_color, e.g. the time |
| `font` | str |  |  |
| `prefix_font` | str |  | font of the prefix; empty = same as font |
| `stacked` | bool | `False` | prefix on its own line above the text |
| `color` | str | `#ffffff` |  |
| `prefix_color` | str | `#ffb224` |  |
| `marker` | str \| None | `None` | color of a small bar at the start of each line |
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
| `color2` | str \| None | `None` | second color: gradient from top to bottom |
| `scale` | int | `1` | enlarge the font; smoothed (EPX) |
| `blink` | bool | `False` | colon blinks every second |
| `lang` | `de` \| `en` | `de` |  |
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

### `gradient`

Color gradient over w x h (0 = to the parent's edge). Colors may be transparent, e.g. ["#00000000", "#000000d0"] darkens the bottom of a photo so text stays readable.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `colors` | list[str] |  |  |
| `direction` | `vertical` \| `horizontal` \| `diagonal` | `vertical` |  |

### `group`



| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |

### `icon`

Small built-in pixel icon in one color (optionally a gradient). scale enlarges it.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `icon` | `bell` \| `music` \| `calendar` \| `clock` \| `home` \| `mail` \| `heart` \| `thermo` \| `drop` \| `wind` \| `sun` \| `moon` \| `cloud` \| `up` \| `down` \| `play` \| `pause` \| `dot` | `bell` |  |
| `color` | str | `#ffb224` |  |
| `color2` | str \| None | `None` | second color: gradient from top to bottom |
| `scale` | int | `1` |  |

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
| `color2` | str \| None | `None` | second color: gradient from top to bottom |
| `scale` | int | `1` | enlarge the font; smoothed (EPX) |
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

Latest notifications, one per line: marker in the notification's color, time, title.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `font` | str |  |  |
| `lines` | int | `3` |  |
| `show_time` | bool | `True` |  |
| `color` | str | `#e8e8e8` |  |
| `time_color` | str | `#7a7f88` |  |
| `time_font` | str | `4x6` |  |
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

### `progress`

Bar for a value between min and max: a placeholder like "{system.load}" or a time format like "%S" (seconds of the minute). w of 0 = to the parent's edge.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `value` | str | `%S` |  |
| `min` | float | `0` |  |
| `max` | float | `59` |  |
| `w` | int | `0` |  |
| `h` | int | `1` |  |
| `color` | str | `#ffb224` |  |
| `color2` | str \| None | `None` | end color: gradient along the bar |
| `track` | str \| None | `#1c1c1c` |  |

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

Marquee. The text is drawn twice so the loop has no hole. Text that fits stays centered unless always is set.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `text` | str | `Hello from Pyxel` |  |
| `font` | str |  |  |
| `color` | str | `#ffffff` |  |
| `color2` | str \| None | `None` | second color: gradient from top to bottom |
| `scale` | int | `1` | enlarge the font; smoothed (EPX) |
| `speed` | float | `20` | pixels per second |
| `gap` | int | `16` |  |
| `always` | bool | `False` | scroll even if the text fits |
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
| `color2` | str \| None | `None` | second color: gradient from top to bottom |
| `scale` | int | `1` | enlarge the font; smoothed (EPX) |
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

Cover, title, artist, progress bar; the background takes its tint from the cover. Wide areas put the cover left, tall ones (e.g. 64x64) put it on top.

| Feld | Typ | Standard | Beschreibung |
|---|---|---|---|
| `w` | int | `0` |  |
| `h` | int | `0` |  |
| `service` | str | `spotify` |  |
| `font` | str | `5x7` |  |
| `small_font` | str | `4x6` |  |
| `color` | str | `#ffffff` |  |
| `artist_color` | str | `#1ed760` |  |
| `bar_color` | str | `#1ed760` |  |
| `tint` | bool | `True` | background gradient in the cover's color |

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
