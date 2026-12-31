# Scenes and the editor

For anyone designing their own scenes or changing a template. At the end you know how the editor
works and what every part of a scene can do: placeholders for live data, fonts, filters, animation and
transitions. To start from a ready-made design, see [Built-in scenes](built-in-scenes.md).

A **scene** is a tree of elements, stored as JSON in `<data>/scenes/<id>.json`.
All element types and their fields are listed in the [reference](../reference/elements-and-services.md).

![The scene editor: layers, live canvas and properties](../img/ui/editor.png)

The **editor** in the web UI has three areas: layers on the left, the canvas in the middle,
and the properties of the selected element on the right. On small screens the canvas stays at the top
and you switch between **Layers** and **Properties** below it. The canvas renders the scene live,
even without saving and even while something else is running on the matrix. Click elements
to select them and **drag them to move them**. Shortcuts: arrow keys (1 px, with Shift 5 px),
Del, Ctrl+Z/Y (undo/redo), Ctrl+D (duplicate), Ctrl+C/V (copy, paste), Ctrl+S (save). JSON mode
shows the scene as text (**⋯** menu). **Save & show** saves the scene and pins it on the matrix.

- **View**: **LED** above the canvas shows the picture as single LEDs, **Outlines** the frame of every
  element. The eye in the layer list hides an element, on the matrix too.
- **Data from**, below the title, lists the services the scene reads and sets up missing ones
  ([Data sources](../integrations/data-sources.md)).
- **Snapping**: a dragged element snaps to the edges and the middle of the matrix and of other
  elements; green lines show what it is aligned with. Hold Alt to move it freely. The buttons below
  the canvas (on small screens in the **Layers** tab) align the selected element on the matrix.
- **Resizing**: drag the handles of the selected element (right edge, bottom edge, corner; a line has
  one at each end). Elements without a size of their own, such as text, have none: use the font or
  *scale* there.
- **Several elements**: Ctrl or Shift + click, on the canvas or in the layer list. Move, align (with
  each other), copy, duplicate or delete them together.
- **Copying to another scene**: Ctrl+C or the button below the layers, open the other scene, Ctrl+V.
  Elements keep their place on the matrix and land right on top of the selected one, or of all if none is
  selected. This works in the same browser; for another Dotstage use the export below.

In the layer list, drag a layer to reorder it, onto the middle of a group to put it inside, or
onto *Scene* to take it out again. Without a mouse (phone, keyboard), the buttons below the list
do the same: up/down, *into the group above* and *out of the group*. The layer keeps its place on
the matrix (its position is converted to the group's).
**Export scene** in the **⋯** menu downloads the scene as a file; **Import scene** loads one into the open
scene (unsaved until you save, undo brings the old one back). Images and fonts it uses are not in
the file: upload them on the other Dotstage too.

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

## Live edit

**Live edit** in the editor's header puts the scene you are editing on the matrix, unsaved, and
every change shows up there right away. The playlist pauses (the top bar says *Live edit*) until
you switch it off or leave the editor; if the browser just closes, it ends after 5 seconds. Saving
is separate: switching it off without saving throws nothing away in the editor, but the matrix goes
back to the playlist. API: `PUT /api/editor/scene?live=true`, `DELETE /api/editor/live`.

## The three levels

| Level | Examples | Behavior |
|---|---|---|
| **Primitives** | `text`, `pixel`, `line`, `rect`, `circle`, `polygon`, `gradient`, `icon`, `progress`, `image`, `gif`, `slideshow`, `video`, `sky`, `weather_icon`, `moon`, `graph` | draw directly onto their parent's surface |
| **Widgets** | `label`, `scrolling_text`, `rotating_text`, `clock`, `date`, `data_list`, `notification_list`, `now_playing` | are built from primitives internally (`build()`); only their own fields are saved |
| **Groups** | `group`, `scene` | hold any children (including groups) and have their own cached layer |

`forecast` draws the next days in columns (weekday, icon, high and low, chance of rain) from the
`weather` service.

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
| `{spotify.position:m:ss}` | `1:05` (seconds as minutes:seconds) |
| `{unknown}` | `--` |

The **Services** page shows the available values (clicking a value copies its placeholder).
Important: a text only evaluates placeholders in `update()`. For the text to change when new
data arrives, `update_hz` must be greater than 0 (e.g. 1).

Colors with placeholders (`"outline": "{notify.last_color}"`) work the same way in every color
field of every element (also from mods); invalid colors are shown in magenta.

**Global values** (Services page, top): your own colors and texts, e.g. `accent = #ff2d78` or
`city = Berlin`, usable anywhere as `{global.accent}` / `{global.city}`. Global colors also
appear in every color picker; change one centrally and every scene using it follows. Stored in
`<data>/globals.json`; API: `GET`/`PUT /api/globals` (login required, the whole set at once).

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
| **Large text** | `scale` 2–4 on `text`, `label`, `clock`, `date`, `scrolling_text`, `rotating_text`. Enlarged with EPX/Scale2x, so diagonals stay round instead of jagged. `5x7` × 2 makes a bold clock for 64×32, `6x10` × 2 one for 64×64. |
| **Gradient text** | `color2`: gradient from `color` at the top to `color2` at the bottom. |
| **Gradient** | `gradient` with 1–6 `colors`, `vertical`/`horizontal`/`diagonal`. Colors with alpha (`#000000b0` → `#00000000`) darken photos behind text. |
| **Icons** | `icon`: small pixel icons (`bell`, `music`, `calendar`, `clock`, `home`, `mail`, `heart`, `thermo`, `drop`, `snow`, `wind`, `sun`, `moon`, `cloud`, `up`, `down`, `play`, `pause`, `dot`) or any of the 2000+ [Lucide](https://lucide.dev/icons) icons as `lucide:<name>` (e.g. `lucide:gamepad-2`) at `size` px (16 or 24 look sharpest), single color or with `color2`. The editor has a picker with search. |
| **Bars** | `progress`: `value` is a placeholder (`{system.load}`) or a time format (`%S` = seconds), plus `min`/`max`. |
| **Graphs** | `graph` draws a list from a service (`key` `weather._hourly`, `field` `temp`) or a single value over time (`value` `{system.cpu_temp}`, sampled every `every` seconds while the scene is shown; to keep hours or days, record it with the [History service](../integrations/data-sources.md) and use `key` `history._<name>`) as `area`, `line` or `bars`; `min`/`max` empty = automatic. |
| **Clock** | `blink` makes the colon blink (use `update_hz` 2). `%a %A %b %B` are written in the element's `lang`, regardless of the system locale. |
| **Scrolling text** | stays centered when it fits its box (`always` forces scrolling). |
| **Rotating text** | `rotating_text` shows its `texts` (one per line in the editor, each with placeholders such as `{weather.temp:.0f}°C`) one after another in a single line, each for `interval` seconds. `animation` sets how the next one comes in: `up`, `down`, `left`, `right`, `fade` or `off`. With `scroll` `auto`, a text wider than the box rests, scrolls to its end and rests again before the next one comes; `always` lets every text run through once; `off` cuts it. |
| **Lists** | `data_list` and `notification_list` draw a colored marker and the prefix (time) in its own color and font; `stacked` puts it above the text. |

## Images, GIFs, slideshow, video

- Upload under **Assets**. In the editor an asset is chosen by its file name without extension.
- `fit`: `none` (original size), `stretch`, `cover` (fills, crops), `contain` (fits inside, transparent borders).
  Shrunk photos are smoothed, enlarged pixel art stays crisp.
- `gif` plays animated GIF/WebP with the timing from the file. Long or large ones are shrunk on load to
  save memory: 100 frames to about 200x200 pixels, 300 frames to about 118x118.
- `slideshow` cross-fades images (`interval`, `fade`); empty list = all images.
- `video` needs ffmpeg and decodes directly at matrix size. On a Pi 3 use small videos (≤ 480p).
  When the scene is not visible, ffmpeg is stopped.
- Text on images: `shadow` (e.g. `#000000`) adds a 1 px shadow.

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
| `ring` | shakes briefly like a ringing bell, then pauses (e.g. the bell of a notification) | px (1) |
| `slide_in` | comes in from `edge` (`left`, `right`, `top`, `bottom`) | px; empty = from off screen |
| `fade_in` | fades in | – |

`speed` is cycles per second (default 1). For `slide_in`/`fade_in` it is 1 / seconds the
entrance takes; the editor shows it in seconds. An element is only redrawn when its pixel offset or
opacity changes, so a slow bob costs a few redraws per second. Many moving elements on a Pi 3: limit
the scene with `render_hz`.

```json
{"type": "text", "text": "{weather.temp}°", "motion": [{"type": "bob", "amount": 1, "speed": 0.5}]}
```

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
| `iris` | a circle with a soft edge opens from the center |
| `pixelate` | the old scene breaks up into big blocks, the new one resolves from them |
| `blinds` | venetian blinds: horizontal stripes open from top to bottom |
| `zoom` | the new scene grows from the center over the old one |
| `glitch` | a short digital glitch (jumping rows, split colors), cut in the middle |

The default is set under **System → Display & server** (`transition`, `transition_time`, 0.6 s). A scene can
choose its own with `transition` and `transition_time`; this applies whenever that scene appears.
Mods can add more (see [Writing mods](../extending/mods.md#transitions)).

## Languages

Dotstage ships English and German. Elements and services that produce text have a `lang` field
(`en` by default), for example `clock` and `date` (day and month names), `notification_list` (empty text),
the `weather` service (condition text) and the calendar services ("Today", "Tomorrow", date labels). Whatever the web UI creates (new elements, services, scenes from templates) starts
in the language of the UI.

The web UI follows the browser's language; the toggle at the bottom of the navigation switches it
and remembers the choice in the browser.
