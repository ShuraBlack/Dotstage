# Built-in scenes

For anyone who wants a good-looking display without designing from scratch. At the end you know
which templates exist, what the clock, effect and text elements can do, and how to adapt a template.

Dotstage comes with 130 scene templates. A few of them on a 64×64 panel (rendered from the software;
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

Nine clock and timer elements with templates for 64x32 and 64x64 (`clocks/word-clock`, `clocks/analog`,
`clocks/binary`, `clocks/nixie`, `clocks/countdown`, `clocks/timer`, `clocks/pomodoro`, `clocks/pong`,
`clocks/sunrise-alarm`, `clocks/year-progress`):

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
- `sunrise` (template `clocks/sunrise-alarm`, "Sunrise alarm"): a night sky with stars that slowly
  turns into a sunrise during the `duration` minutes (30) before `wake` (`"06:30"`, or a placeholder
  such as `{var.wake}` set by a webhook) and stays light for `hold` minutes after it. It only changes
  the picture: to make the LEDs themselves brighter, add windows under **System → Schedule**, e.g.
  06:00-06:10 at 20 %, 06:10-06:20 at 50 % and 06:20-08:00 at 100 % (the schedule switches in steps,
  it doesn't fade). Show the scene in the playlist with a `time` window as condition.
- `year_progress` (template `clocks/year-progress`): how much of the year is over, big in percent,
  with a bar (quarter marks), "Day 345/365", ISO week and quarter; leap years count 366 days.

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
| `wireframe` | A 3D wireframe solid tumbles; near edges bright, far ones dark | `shape` (`cube`, `octahedron`, `icosahedron`, `torus`), `palette`, `speed` |
| `curves` | Line art: a spirograph draws itself, holds and fades for a new one; a Lissajous figure morphs with an afterglow; or a pendulum wave drifts in and out of step | `mode` (`spirograph`, `lissajous`, `pendulum_wave`), `palette`, `speed` |
| `sorting` | Rainbow bars get shuffled, then sorted step by step with the compared bars lit; a sweep checks the order, a pause, and it starts over | `algorithm` (`bubble`, `insertion`, `quick`, `merge`, `heap`, `random`), `speed` |
| `hourglass` | Sand sinks in the top chamber with a funnel, trickles through the neck and piles up below; then the glass turns over and it starts again | `duration` (seconds), `color` (sand), `glass_color` |
| `metaballs` | Blobs merge and split, with a crisp glowing edge whose color drifts through the palette | `palette`, `speed`, `count` |
| `swarm` | Boids: a flock of birds that keep apart, align and stay together, with short trails; or fireflies that wander slowly and blink with a soft glow | `style` (`birds`, `fireflies`), `color` (empty = per style), `count` (up to 40), `speed`, `trail` |
| `automaton` | Other cellular automata: Langton's ants painting colored trails; rule 30, 90 or 110 rows growing upward; Wireworld electrons running from clock loops through copper wires. Starts over when stuck, crowded or old | `rule` (`langton`, `rule30`, `rule90`, `rule110`, `wireworld`), `palette`, `cell`, `speed` |
| `reaction` | Gray-Scott reaction-diffusion: maze and coral patterns grow from a few seeds until they settle, then it starts over with the other pattern | `palette`, `speed` (up to 3) |
| `bounce` | An image (the Dotstage logo by default) glides diagonally and changes its color at every edge, like the old screensavers | `asset`, `height` (0 = its own size, at most half the area), `speed`, `color_change` |

Palettes: `rainbow`, `sunset`, `ocean`, `neon`, `ember`, `aurora`, `vu`. `update_hz` sets the frame rate
(20 by default, 10 for Life, 30 for sand and the hourglass). All effects are built from whole-image Pillow operations, so a Pi 3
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

## Seasonal (built-in mod `seasonal`)

- `advent_wreath`: a fir wreath with ribbons and four candles. With `candles` -1 the lit candles
  follow the date: one more on each Advent Sunday (the 4th Advent is the last Sunday before
  December 25), all four until January 6, none from January 7 until the 1st Advent; 0-4 sets them
  by hand. The flames flicker. Template `seasonal/advent` (wreath, time and date).
- `seasonal/new-year` ("New Year's Eve"): a `countdown` to `01-01` that shows "Happy New Year!" on
  New Year's Day, with `fireworks` behind it on January 1. The fireworks use the conditions
  `time.month` == 1 (on a group) and `time.day` == 1 (on the fireworks), so they need the `time`
  service with the ID `time` ([Data sources](../integrations/data-sources.md#time)); an element has
  one condition, nesting it in a group with another one combines both.
- `seasonal/birthday` ("Birthday"): add a calendar that holds only birthdays as an iCal service with
  the ID `birthdays` (mod `ical`; its `today` value counts today's events). While `birthdays.today` is
  set, the scene shows a cake, "Happy Birthday!" and the event title (e.g. "Anna's birthday") over
  sparkles, otherwise the next birthday and when it is. In the playlist give it the condition
  `birthdays.today` **set**, so it only appears on the day. The iCal service has no title filter: a
  mixed calendar would greet every event of the day.

More templates for everyday routines: `sensors/ventilate` ("Ventilate") shows the indoor humidity
of the `bme280` service and "Open window!" above 60 % (to move the threshold, change 60 in the
elements' conditions `bme280.humidity` > 60 and < 60.1); `transit/commute` ("Commute") puts the next departures, the
temperature and the rain of the next two hours (services `transit`, `weather` and `nowcast`) on one
screen.

## More data elements

- `sky`: animated background with the weather on top. `background` empty = sky colors by time of day
  (sunrise and sunset from the weather service, stars on clear nights, greyer when overcast), or one
  fixed color. `kind` `auto` follows the weather service's `code`; or always `clear`, `clouds`, `rain`,
  `storm` (with lightning), `snow`, `fog`, `leaves` or `blossoms`. `intensity` sets how much falls. A
  clear day stands still, so it costs no CPU. Template `dotstage/weather`.
- `forecast`: daily forecast columns from `weather._daily`. `days` sets the number of columns and
  `start` the first day (0 = today). Each column has a weekday, a 12 px pixel icon, the high and the
  low, plus the chance of rain if there is room. Template `dotstage/forecast`.
- `departure_board` (mod `transit`): one row per departure with a colored line badge (official line
  colors when available, `line_colors`), the destination (long ones scroll) and the minutes. Late
  departures are red and cancelled ones are struck through. `rows` 0 = as many as fit.
- `event_countdown` (mod `ical`): time until the next calendar event ("in 2h 15m", "now").
- `aqi_gauge` and `pollen_bars` (mod `air`): air quality on the official color scale, pollen levels.
- `iss_map`, `iss_globe`, `flight_sky`, `quake_map`, `solar_flow`, `water_level`, `print_view`,
  `launch_pad`, `stop_view`, `road_view`, `power_landscape`, `delivery_view` and `data_flow` (mods
  `iss`, `flights`, `quakes`, `solar`, `pegel`, `printer3d`, `launches`, `transit`, `autobahn`,
  `gridmix`, `parcels` and `fritzbox`): moving pictures of live data, see
  [Data sources](../integrations/data-sources.md).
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
