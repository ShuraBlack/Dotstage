# Built-in scenes

For anyone who wants a good-looking display without designing from scratch. At the end you know
which templates exist, what the clock, effect and text elements can do, and how to adapt a template.

Dotstage comes with 88 scene templates. A few of them on a 64×64 panel (rendered from the software;
data scenes show sample values):

| | | | |
|---|---|---|---|
| <img src="../img/scenes/clocks_word-clock_64x64.png" width="180" alt="Word clock spelling out the time in lit letters"><br>Word clock | <img src="../img/scenes/clocks_nixie_64x64.png" width="180" alt="Clock with glowing Nixie tube digits"><br>Nixie tubes | <img src="../img/scenes/clocks_analog_64x64.png" width="180" alt="Analog clock face with hands"><br>Analog clock | <img src="../img/scenes/clocks_pong_64x64.png" width="180" alt="Two paddles playing Pong, the score shows the time"><br>Pong clock |
| <img src="../img/scenes/effects_plasma-clock_64x64.png" width="180" alt="Clock over a flowing plasma background"><br>Plasma clock | <img src="../img/scenes/effects_fireplace_64x64.png" width="180" alt="Flickering fire with the time on top"><br>Fireplace | <img src="../img/scenes/effects_aquarium_64x64.png" width="180" alt="Pixel fish and bubbles in dark water"><br>Aquarium | <img src="../img/scenes/effects_matrix-clock_64x64.png" width="180" alt="Falling green glyphs behind a clock"><br>Matrix clock |
| <img src="../img/scenes/textfx_neon-sign_64x64.png" width="180" alt="Flickering neon text"><br>Neon sign | <img src="../img/scenes/widgets_gauges_64x64.png" width="180" alt="Ring gauges for CPU and temperature"><br>Gauges | <img src="../img/scenes/widgets_wifi-guest_64x64.png" width="180" alt="QR code for the guest Wi-Fi"><br>Guest Wi-Fi | <img src="../img/scenes/clocks_countdown_64x64.png" width="180" alt="Countdown in days, hours and minutes"><br>Countdown |

**Every template, for both panel sizes: [All scene templates](../reference/templates.md).** Templates
that show your data are listed with their data source in [Data sources](../integrations/data-sources.md).

## Templates

"New scene" offers templates: built-in ones (`dotstage/…`) and ones from mods (`spotify/…`,
`google_calendar/…`). A template is a copy that can be edited freely afterwards.
Most templates exist for 64×32 and 64×64 (`name@64x64.json`); the UI offers the variant that
matches the matrix. On other sizes it takes the variant that fits best and scales it by a whole
number (positions, sizes, fonts up to 4×) or centers it; elements spanning the whole template
(backgrounds, effects) span the whole matrix.
Templates are written in English and carry their German texts in an `i18n` block (see
[Writing mods](../extending/mods.md#templates-and-assets)).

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

The `clocks/timer` template can be started from a phone shortcut or Home Assistant
([Timer from anywhere](../integrations/webhooks.md#timer-from-anywhere)), and the Pomodoro timer has its own
remote page ([Apps → Pomodoro](apps.md#pomodoro)).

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
- `camera`: latest picture of a `camera_snapshot` service (see [Data sources](../integrations/data-sources.md#camera-snapshot-camera_snapshot-built-in-mod-widgets); `fit`; add
  the `pixelate` filter for a coarse look).
