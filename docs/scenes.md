# Scenes

A **scene** is a tree of elements, stored as JSON in `<data>/scenes/<id>.json`.
All element types and their fields are listed in the [reference](reference.md).

The **editor** in the web UI has three areas: layers on the left, the canvas in the middle,
and the properties of the selected element on the right. The canvas renders the scene live,
even without saving and even while something else is running on the matrix. Click elements
to select them and **drag them to move them**. Shortcuts: arrow keys (1 px, with Shift 5 px),
Del, Ctrl+Z/Y (undo/redo), Ctrl+D (duplicate), Ctrl+S (save). JSON mode shows the scene as text.

```json
{
  "type": "scene",
  "name": "Weather",
  "duration": 15,
  "background": "#000000",
  "children": [
    {"type": "sky"},
    {"type": "weather_icon", "size": 32},
    {"type": "label", "text": "{weather.temp:.0f}°", "x": 32, "w": 32, "h": 15, "font": "5x7", "scale": 2, "shadow": "#000"},
    {"type": "scrolling_text", "text": "{weather.text}", "x": 32, "y": 26, "w": 32, "h": 6, "font": "4x6"}
  ]
}
```

## The three levels

| Level | Examples | Behavior |
|---|---|---|
| **Primitives** | `text`, `pixel`, `line`, `rect`, `circle`, `polygon`, `gradient`, `icon`, `progress`, `image`, `gif`, `slideshow`, `video`, `sky`, `weather_icon` | draw directly onto their parent's surface |
| **Widgets** | `label`, `scrolling_text`, `clock`, `date`, `data_list`, `notification_list`, `now_playing` | are built from primitives internally (`build()`); only their own fields are saved |
| **Groups** | `group`, `scene` | hold any children (including groups) and have their own cached layer |

The order of the children is the drawing order: later ones are on top (▲/▼ in the editor).

## Coordinates and sizes

- `x`, `y` are relative to the parent; (0, 0) is the top left. Negative values and overhang
  are clipped.
- Groups and widgets have `w`/`h`; **0 means "as large as the parent"**. Everything outside
  their area is clipped, so a scrolling text stays inside its box.
- `circle` uses (x, y) as its center, like the library's `DrawCircle`.
- The scene is as large as the whole matrix (panel size × chain × parallel, or as set by the pixel mapper).

## Update and render rates

Every element has two rates:

| Field | Meaning |
|---|---|
| `update_hz` | How often `update()` runs: read data, move positions, get the time. **0** = only once when the scene starts. |
| `render_hz` | A change is redrawn at most this often. **0** = every time something changed. |

Only what changed is drawn: every group keeps its finished image and only redraws when a child
reports a change. A new frame is only sent to the matrix when something changed. Examples:

- Clock with `%H:%M`: `update_hz` 1, but it only changes once a minute → one redraw per minute.
- Scrolling text: `update_hz` 30 for smooth movement.
- A logo: `update_hz` 0 → drawn exactly once.
- Cap a group with many moving parts at `render_hz` 10 to save CPU.

The engine's overall frame rate is `fps` in the settings (default 60).

## Placeholders

Texts (and colors) can contain values from the data store:

| Syntax | Result |
|---|---|
| `{weather.temp}` | `21.36` |
| `{weather.temp:.0f}°C` | `21°C` (Python format spec after the colon) |
| `{system.load:.1f}` | `0.4` |
| `{unknown}` | `--` |

The **Services** page shows the available values (clicking a value copies its placeholder).
Important: a text only evaluates placeholders in `update()`. For the text to change when new
data arrives, `update_hz` must be greater than 0 (e.g. 1).

Colors with placeholders (`"outline": "{notify.last_color}"`) work the same way in every color
field of every element (also from mods); invalid colors are shown in magenta.

**Global values** (Services page, top): your own colors and texts, e.g. `akzent = #ff2d78` or
`stadt = Berlin`, usable anywhere as `{global.akzent}` / `{global.stadt}`. Global colors also
appear in every color picker; change one centrally and every scene using it follows. Stored in
`<data>/globals.json`; API: `GET`/`PUT /api/globals` (login required, the whole set at once).

## Live edit

**Live edit** in the editor's header puts the scene you are editing on the matrix, unsaved, and
every change shows up there right away. The playlist pauses (the top bar says *Live edit*) until
you switch it off or leave the editor; if the browser just closes, it ends after 5 seconds. Saving
is separate: switching it off without saving throws nothing away in the editor, but the matrix goes
back to the playlist. API: `PUT /api/editor/scene?live=true`, `DELETE /api/editor/live`.

## Conditions on elements

Every element can have a `when`: it is only drawn while a data key matches, with the same
operators as playlist conditions (`set`, `unset`, `==`, `!=`, `>`, `<`), e.g. a text only while a
song plays: `"when": {"key": "spotify.is_playing", "op": "set"}`. On a `group` it hides everything
inside. In the editor: **Condition** under *General*; elements with one get a funnel in the layer
list. The editor preview uses the live data, so a hidden element stays selectable in the list.

## Fonts

| Name | Meaning |
|---|---|
| *(empty)* | Default: `6x10` |
| `4x6`, `5x7`, `6x10`, `7x13`, `9x18` | bundled BDF bitmap fonts (public domain) |
| `name` | your own BDF file from *Assets → Fonts* (on the Pi also all fonts of the library) |
| `name:12` | TrueType/OpenType file at 12 px |

BDF fonts look best on LEDs. TrueType is drawn without anti-aliasing.
Bitmap fonts support Latin-1 (ä, ö, ü, ß, ° …).

## Design tools

| Tool | How |
|---|---|
| **Large text** | `scale` 2–4 on `text`, `label`, `clock`, `date`, `scrolling_text`. Enlarged with EPX/Scale2x, so diagonals stay round instead of jagged. `5x7` × 2 makes a bold clock for 64×32, `6x10` × 2 one for 64×64. |
| **Gradient text** | `color2`: gradient from `color` at the top to `color2` at the bottom. |
| **Gradient** | `gradient` with 1–6 `colors`, `vertical`/`horizontal`/`diagonal`. Colors with alpha (`#000000b0` → `#00000000`) darken photos behind text. |
| **Icons** | `icon`: small pixel icons (`bell`, `music`, `calendar`, `clock`, `home`, `mail`, `heart`, `thermo`, `drop`, `wind`, `sun`, `moon`, `cloud`, `up`, `down`, `play`, `pause`, `dot`) or any of the 2000+ [Lucide](https://lucide.dev/icons) icons as `lucide:<name>` (e.g. `lucide:gamepad-2`) at `size` px (16 or 24 look sharpest), single color or with `color2`. The editor has a picker with search. |
| **Bars** | `progress`: `value` is a placeholder (`{system.load}`) or a time format (`%S` = seconds), plus `min`/`max`. |
| **Graphs** | `graph` draws a list from a service (`key` `weather._hourly`, `field` `temp`) or a single value over time (`value` `{system.cpu_temp}`, sampled every `every` seconds while the scene is shown) as `area`, `line` or `bars`; `min`/`max` empty = automatic. |
| **Clock** | `blink` makes the colon blink (use `update_hz` 2). `%a %A %b %B` are written in the element's `lang`, regardless of the system locale. |
| **Scrolling text** | stays centered when it fits its box (`always` forces scrolling). |
| **Lists** | `data_list` and `notification_list` draw a colored marker and the prefix (time) in its own color and font; `stacked` puts it above the text. |

## Languages

Dotstage ships English and German. Elements and services that produce text have a `lang` field
(`en` by default): `clock` and `date` (day and month names), `notification_list` (empty text),
the `weather` service (condition text) and the `google_calendar` service ("Today", "Tomorrow",
date labels). Whatever the web UI creates (new elements, services, scenes from templates) starts
in the language of the UI.

The web UI follows the browser's language; the toggle at the bottom of the navigation switches it
and remembers the choice in the browser.

## Images, GIFs, slideshow, video

- Upload under **Assets**. In the editor an asset is chosen by its file name without extension.
- `fit`: `none` (original size), `stretch`, `cover` (fills, crops), `contain` (fits inside, transparent borders).
  Shrunk photos are smoothed, enlarged pixel art stays crisp.
- `gif` plays animated GIF/WebP with the timing from the file.
- `slideshow` cross-fades images (`interval`, `fade`); empty list = all images.
- `video` needs ffmpeg and decodes directly at matrix size. On a Pi 3 use small videos (≤ 480p).
  When the scene is not visible, ffmpeg is stopped.
- Text on images: `shadow` (e.g. `#000000`) adds a 1 px shadow.

## Transitions

When the scene changes (playlist, pinning, notifications), the last frame of the old scene is frozen
and blended into the new one, which keeps running during the transition.

| Name | Effect |
|---|---|
| `none` | hard cut |
| `fade` | cross-fade (default) |
| `slide-left`, `slide-right`, `slide-up`, `slide-down` | the new scene pushes the old one out |
| `wipe` | a soft edge reveals the new scene from left to right |
| `dissolve` | pixels flip one by one in random order |

The default is set under **System → Display** (`transition`, `transition_time`, 0.6 s). A scene can
choose its own with `transition` and `transition_time`; this applies whenever that scene appears.
Mods can add more (see [Writing mods](mods.md)).

## Boot animation

While Dotstage starts (loading mods, scenes and services takes a few seconds on a Pi 3), the matrix
plays the Dotstage logo. `boot_animation` in the settings: `dotstage` (built-in), the name of any uploaded
image or GIF, or empty for off. The built-in animation is also available as the image asset
`dotstage-boot`, e.g. for a `gif` element.

## Screens (boot, notification, update)

System → **Screens** lets you redesign three built-in screens as ordinary scenes: **Edit** creates
the scene from the built-in look (in your matrix size) and opens it in the editor, **Reset** deletes
it again. The scene ids are fixed:

| Id | Shown | Notes |
|---|---|---|
| `boot` | while Dotstage starts | replaces the boot animation setting; shown for its *duration* (at most 6 s more than starting takes). It starts once the mods are loaded, so the matrix stays dark for about a second first |
| `notification` | over everything when a notification comes in | placeholders `{notify.last_title}`, `{notify.last_text}`, `{notify.last_color}`, `{notify.last_time}`; **Test** sends one |
| `update` | while an update installs | until the update is done |

They never play in the normal rotation (only if you add them to a playlist yourself).

## Clocks (built-in mod `clocks`)

Seven clock faces, each with templates for 64x32 and 64x64 (`clocks/word-clock`, `clocks/analog`,
`clocks/binary`, `clocks/nixie`, `clocks/countdown`, `clocks/timer`, `clocks/pomodoro`, `clocks/pong`):

- `word_clock`: the time in words in 5-minute steps ("IT IS HALF PAST TWO", with `lang: "de"`
  "ES IST HALB DREI"); corner dots count the minutes in between. From 64x64 it shows the classic
  letter grid with dim unlit letters, smaller areas show only the lit words.
- `analog_clock`: dial with hour marks, smooth hands and a seconds dot running around the rim.
- `binary_clock`: one column per digit of HH MM SS (bits 8-4-2-1), optionally with the digits below.
- `nixie_clock`: glowing digits in glass tubes; `format` is strftime, e.g. `%H:%M:%S`.
- `countdown`: days/hours/minutes/seconds until `target`: `"2026-12-24 18:00"`, a yearly date
  `"12-24"` (next occurrence) or a placeholder with Unix time or ISO. Shows `done_text` when the time
  is up (blinking for a minute); `bar_color` adds a bar of the time left.
- `pomodoro`: focus/break timer: the phase (focus, break, long break), the time left and a progress
  ring (a bar on 64x32) in the phase's color, with dots for the rounds. `focus`, `short_break` and
  `long_break` are minutes; `rounds` is the number of focus rounds until the long break. The digits
  dim while paused.
- `pong_clock`: two paddles play Pong by themselves; the score shows hours (left) and minutes
  (right). When a number changes, the other paddle misses the ball, so the score always equals the time.

Timer from anywhere (phone shortcut, Home Assistant …): the `clocks/timer` template counts down to
`{var.timer_end}`, which the [variables webhook](services.md#variables) sets to "now + 25 minutes":

    curl -X POST "http://dotstage.local/api/vars?token=<notify_token>" \
         -H 'Content-Type: application/json' -d '{"timer_end": "+25m"}'

`+90s`, `+2h` and `+1d` work too; `null` clears the timer.

Pomodoro from your phone: **Apps → Pomodoro** (`/ext/clocks/`) has big Start/Pause, Skip and Reset
buttons. The timer runs on Dotstage, so it survives page reloads but not a restart. When a phase runs
out, Dotstage shows a notification and the next phase waits for Start; Skip keeps it running. The minutes
come from the `pomodoro` element of the scene on screen (or else of any saved scene). Routes (login
required): `GET /api/ext/clocks/pomodoro/state` and `POST /api/ext/clocks/pomodoro/{start|pause|skip|reset}`.
The data keys `pomodoro.phase` (`focus`, `short`, `long`) and `pomodoro.running` work in playlist
conditions, e.g. give the Pomodoro scene the condition `pomodoro.running` *is set* so it stays on
while the timer runs.

## Effects (built-in mod `effects`)

Animated, procedural elements. They work as a whole scene or as a background under other elements:
put them first in the layer list; `w`/`h` 0 fills the parent.

| Element | What it does | Main fields |
|---|---|---|
| `plasma` | Flowing demo-scene plasma | `palette`, `speed` |
| `lava_lamp` | Wax blobs rise, merge and sink | `palette`, `speed`, `blobs` |
| `fire` | Flickering flames | `palette`, `intensity` (flame height), `speed` |
| `matrix_rain` | Falling glyph trails with bright heads | `color`, `head_color`, `density`, `speed`, `trail` |
| `life` | Conway's Game of Life with color aging and trails; starts over when stuck | `palette`, `cell`, `density`, `trail` |
| `starfield` | Flight through the stars; `speed` 5+ is warp | `color`, `speed`, `stars` |
| `fireworks` | Rockets burst into falling, fading sparks | `rate`, `trail` |
| `aurora` | Northern lights swaying over a starry sky | `palette`, `speed` |
| `ripples` | Raindrops on water with spreading rings | `palette`, `rate` |
| `tunnel` | Flight through a striped, twisting tunnel | `palette`, `speed`, `twist` |
| `sparkle` | Pixels flash up and fade out | `color`, `density`, `trail` |
| `equalizer` | Dancing spectrum bars with falling peaks (random, not real audio) | `palette`, `bars`, `speed` |
| `sand` | Colored grains rain from a wandering spout and pile up in layers; when full, the sand drains away and it starts over | `palette`, `speed`, `grain` |
| `aquarium` | Pixel fish, rising bubbles and swaying seaweed over a sand bottom in dark water | `water`, `fish`, `bubbles`, `speed` |
| `maze` | A maze carves itself, then a solver finds the way out, backing out of dead ends; starts over | `color`, `head_color`, `path_color`, `cell`, `speed` |
| `mandelbrot` | Endless slow zoom into the Mandelbrot set, visiting a few spots in turn | `palette`, `speed` |

Palettes: `rainbow`, `sunset`, `ocean`, `neon`, `ember`, `aurora`, `vu`. `update_hz` sets the frame rate
(25 by default, 10 for Life, 30 for sand, 20 for the aquarium). All effects are built from whole-image Pillow operations, so a Pi 3
keeps up. For text on top, add a `gradient` with transparent colors (e.g.
`["#00000000", "#000000c8", "#000000c8", "#00000000"]`) as a darkened band, as the templates
`effects/plasma-clock`, `effects/matrix-clock` and `effects/fireplace` do.

## Filters

Every element (and groups and the scene) has a `filters` list, applied top to bottom to what the
element draws; in the editor under **Filters**. Each entry is `{"type", "amount", "color"}`:

| `type` | `amount` (default) | Effect |
|---|---|---|
| `threshold` | brightness 0–255 (64) | darker pixels become transparent |
| `color_key` | tolerance 0–255 (40) | `color` ± tolerance becomes transparent, e.g. a green screen or white image background |
| `outline` | 1–4 px (1) | outline in `color` around the shape; keeps text readable on images |
| `glow` | 0.5–6 px (2) | soft halo around bright parts |
| `opacity` | 0–100 % (50) | more transparent |
| `brightness`, `contrast`, `saturation` | % (150 / 150 / 0) | 100 % = unchanged; saturation 0 = grayscale |
| `hue` | degrees (90) | rotates all colors around the color wheel |
| `tint` | 0–100 % (100) | colors the element in `color`, keeping its light and dark |
| `invert` | – | inverts the colors |
| `posterize` | 1–8 bits (3) | fewer color levels, poster look |
| `pixelate` | 1–16 px (2) | coarser pixels |
| `blur` | 0–6 px (1) | softens |

Example: `"filters": [{"type": "color_key", "color": "#ffffff", "amount": 30}, {"type": "outline"}]`
cuts out a white image background and draws a black outline around what is left. Filters that make
pixels transparent have no effect on the scene itself (there is nothing behind it).

## Animation

Every element (and group) has a `motion` list; in the editor under **Animation**. Several entries
add up, e.g. bob + pulse. The time starts when the scene appears. Each entry is
`{"type", "amount", "speed", "edge"}`; an empty `amount` uses the default of the type.

| `type` | Effect | `amount` (default) |
|---|---|---|
| `wiggle` | restless jitter | px (1) |
| `bob` | floats up and down | px (2) |
| `sway` | moves left and right | px (2) |
| `bounce` | hops up like a ball | px (3) |
| `pulse` | fades out and back in | % faded at the low point (70) |
| `blink` | on half of the time, off the other half | – |
| `slide_in` | comes in from `edge` (`left`, `right`, `top`, `bottom`) | px; empty = from off screen |
| `fade_in` | fades in | – |

`speed` is cycles per second (default 1). For `slide_in`/`fade_in` it is 1 / seconds the
entrance takes; the editor shows it in seconds. An element is only redrawn when its pixel offset or
opacity changes, so a slow bob costs a few redraws per second. Many moving elements on a Pi 3: limit
the scene with `render_hz`.

```json
{"type": "text", "text": "{weather.temp}°", "motion": [{"type": "bob", "amount": 1, "speed": 0.5}]}
```

## Animated text (built-in mod `textfx`)

`animated_text` is text (with placeholders, `font`, `scale`, `align`, `shadow`) plus two settings
that combine freely:

| `animation` | | `color_fx` | |
|---|---|---|---|
| `typewriter` | letters appear one by one with a cursor | `solid` | plain `color` |
| `decode` | scrambled characters resolve into the text | `rainbow` | colors run through the letters |
| `drop` | letters fall in and bounce | `pulse` | brightness breathes |
| `fade` | fades in, holds, fades out | `flicker` | neon sign with short dips |
| `wave` | letters bob on a wave | `shine` | a highlight sweeps across |
| `glitch` | slices jump sideways, color fringes | | |

`typewriter`, `decode`, `drop` and `fade` are intros: they start when the scene comes on and repeat
after `hold` seconds (0 = once). `accent` colors the cursor, the scrambled characters and the shine;
`speed` 1 = normal. Dimming works through transparency, so text fades over images instead of turning
dark. Templates: **Neon sign**, **Typewriter**, **Decode**, **Rainbow wave**, **Gold shine**, **Glitch**.

## More data elements

- `forecast`: daily forecast columns from `weather._daily`. `days` sets the number of columns and
  `start` the first day (0 = today). Each column has a weekday, a 12 px pixel icon, the high and the
  low, plus the chance of rain if there is room. Template `dotstage/forecast`.
- `departure_board` (mod `transit`): one row per departure with a colored line badge (official line
  colors when available, `line_colors`), the destination (long ones scroll) and the minutes. Late
  departures are red and cancelled ones are struck through. `rows` 0 = as many as fit.
- `event_countdown` (mod `ical`): time until the next calendar event ("in 2h 15m", "now").
- `aqi_gauge` and `pollen_bars` (mod `air`): air quality on the official color scale, pollen levels.
- The `dotstage/system` template shows CPU, temperature, RAM and SD card with `graph` and `progress`.

## Generic elements (built-in mod `widgets`)

- `qr_code`: QR code of `text` (placeholders, e.g. `WIFI:T:WPA;S:{global.wifi_ssid};P:{global.wifi_password};;`),
  one LED per module, centered in `w`/`h`; `quiet_zone` is the light border in modules. A red X means
  it doesn't fit: on 64x32 keep it to about 35 characters. Template `widgets/wifi-guest`.
- `gauge`: ring for `value` between `min`/`max` (like `progress`); `start_angle`/`end_angle`
  (0 = top), `thickness`, `thresholds` + `colors` (e.g. `[60, 85]`), `color2` gradient, centered
  `text`. Template `widgets/gauges`.
- `odometer`: `text` whose changed digits roll over `roll_time` seconds.
- `sprite`: spritesheet animation: `frame_w`/`frame_h` (0 = sheet height), `frames`, `fps`,
  `loop`/`ping-pong`. Images over 512 px are shrunk on load, so keep sheets smaller.
- `camera`: latest picture of a `camera_snapshot` service (see [Services](services.md); `fit`; add
  the `pixelate` filter for a coarse look).

## Playlist, pinning, overlays

- **Playlist** (its own page): scenes in order, each with its own or an overridden duration.
  Empty playlist = all scenes alphabetically.
- **Several playlists** (selector at the top of the Playlist page), e.g. "Day" and "Night": one
  plays, the others wait. **Play this one** switches; new, rename, delete (not the playing one),
  **Export** (a `.dotstage-playlist.json` with the scenes it uses) and **Import** (adds the scenes
  that are missing, never overwrites your own). Stored in `<data>/playlists/<id>.json`; the single
  `playlist.json` of older versions becomes the playlist `default` (the old file stays as a backup).
  API: `GET /api/playlists`, `GET/PUT/DELETE /api/playlists/<id>`, `POST /api/playlists/<id>/activate`,
  `GET /api/playlists/<id>/export`, `POST /api/playlists/import`.
- **Time window** (clock button): an entry only plays between two times, optionally on certain
  weekdays, e.g. a commute scene Mon–Fri 06:00–09:00. Windows over midnight count for the day of
  the evening.
- **Condition** (funnel button): an entry only plays if a data key matches, e.g.
  `spotify.is_playing` *is set*, or `homeassistant.sensor.washer_power` `>` `5`. *Is set* means
  present and not empty, `0` or `false`; numbers are compared as numbers, text ignores case.
  Entries are checked when the scene changes and skipped otherwise. If no entry qualifies, the
  current scene stays. The menu in front of the condition changes what it does:
  - *Only if* (default): as above.
  - *Jump in when*: the moment the condition becomes true, the playlist switches to this entry
    right away for its duration, then continues (e.g. `door.ring` *is set*). It fires again only
    after the condition was false in between.
  - *Only this while*: as long as the condition holds, only such entries play, in turn (e.g.
    `printer3d.printing` *is set*, `weather_warnings.active` *is set*); afterwards the normal
    rotation continues. A *Jump in* entry still gets its turn in between.
- **Pinning:** from the overview page or with the editor's "show on matrix" button a scene runs
  permanently until "Playlist" is selected again.
- **Overlays** take priority for a certain time, e.g. notifications. Afterwards the playlist
  continues. The look of a notification is a regular scene with the id `notification`
  (see [Screens](#screens-boot-notification-update)).

## Templates

"New scene" offers templates: built-in ones (`dotstage/…`) and ones from mods (`spotify/…`,
`google_calendar/…`). A template is a copy that can be edited freely afterwards.
Most templates exist for 64×32 and 64×64 (`name@64x64.json`); the UI offers the variant that
matches the matrix. Image, GIF, video and Spotify scenes adapt by themselves.
Templates are written in English and carry their German texts in an `i18n` block (see
[Writing mods](mods.md#templates-and-assets)).

![Templates](img/dotstage_weather.png)
