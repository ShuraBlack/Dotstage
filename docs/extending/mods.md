# Writing mods

For developers who want a data source, an element or a page that Dotstage doesn't have. At the end
you have a mod folder that loads in the PC preview and installs on a Pi as a ZIP file.

A mod extends Dotstage with **elements** (for scenes), **services** (data sources, including ones
with an OAuth login), **scene templates**, **assets**, **transitions** and its own **web page**. It is a
folder with a `mod.json` and a bit of Python. The built-in features use the same API: all 52 built-in
mods live in [`src/dotstage/mods_builtin/`](../../src/dotstage/mods_builtin/), and Spotify and Google
Calendar there are complete examples of a sign-in.

The quickest start is a copy of [`examples/mods/hello`](../../examples/mods/hello):
a bouncing text and a dice service.

<p align="center"><img src="../img/scenes/hello_bounce.png" width="300" alt="The hello example mod's bouncing text on a 64×32 panel"></p>

From Dotstage 1.0 on, what this page describes keeps working in all 1.x versions
([what stays compatible](../using/updates-and-maintenance.md#what-stays-compatible-in-1x)). Anything else you
import from `dotstage` can change with every update.

## Layout

```
my_mod/
├── mod.json            # required
├── __init__.py         # required: def setup(api)
├── templates/*.json    # optional: scene templates ("my_mod/<file>")
└── assets/
    ├── fonts/*.bdf     # optional: fonts, usable by name in the editor
    └── images/*.png    # optional: images
```

```json
{
  "name": "printer_status",
  "version": "1.2.0",
  "description": "Shows OctoPrint progress",
  "min_dotstage": "0.12.0",
  "author": "someone",
  "homepage": "https://github.com/someone/dotstage-printer-status",
  "license": "MIT",
  "tags": ["3d-printing", "home"],
  "sizes": ["64x64", "64x32"],
  "preview": "preview.png"
}
```

| Field | |
|---|---|
| `name` | required: letters, digits, `-`, `_` |
| `version` | the mod's own version, e.g. `1.2.0` |
| `description` | one or two sentences, shown on the mod's card under **Mods** |
| `min_dotstage` | older Dotstage versions don't load the mod (`min_pyxel` from mods written for Pyxel works too) |
| `author`, `homepage`, `license` | who made it, where it lives (`https://…`), its license as an SPDX id (`MIT`, `GPL-3.0-only`, …) |
| `tags` | lowercase words with `-`, e.g. `3d-printing` |
| `sizes` | panel sizes you made or tested it for, `<width>x<height>` |
| `preview` | an image in the mod folder (PNG, GIF, JPG, WebP), e.g. a screenshot of the PC preview |

Only `name` is required. Fill in the rest for mods you share: the mod's card under **Mods** shows
them (the preview on top, tags to click for similar mods, a link to the homepage), and a mod catalog
will read them later. The built-in mods' `mod.json` files are examples.

## Developing without hardware

```sh
python -m dotstage --data data run --backend preview --mods path/to/my_mod
```

This works with the [PC preview](../getting-started/try-on-your-pc.md) install as well as a
[Git checkout](development.md). The live preview in the browser shows the result. Mods are loaded at startup: restart after
changes. An error in `setup()` does not stop Dotstage; it is shown under **Mods**. Errors in
`update()`/`draw()` only end up in the log too, and the display keeps running.

## `setup(api)`

```python
def setup(api):
    @api.register_node("my_element")
    class MyElement(api.Widget): ...

    @api.register_service("my_source")
    class MySource(api.Service): ...
```

| `api.` | Purpose |
|---|---|
| `register_node(name)` | Decorator: register an element type (name = `"type"` in the JSON) |
| `register_service(name)` | Decorator: register a service type |
| `register_transition(name)` | Decorator: register a scene transition (see below) |
| `Node`, `Widget`, `Group`, `Service`, `Context` | Base classes |
| `get_json(url, headers)`, `get_bytes(...)`, `post_form(url, data)`, `post_json(url, data)`, `post_bytes(url, data, headers)` | async HTTP helpers (timeout, size limit); `verify=False` accepts self-signed certificates, only behind a `verify_tls` switch the user turns off |
| `bind(text, data)` | Resolve `{key:fmt}` placeholders |
| `data` | Data store (dict, keys like `"weather.temp"`) |
| `assets` | `assets.image(name)`, `assets.font(name)`, `assets.put_memory(name, PIL.Image)` |
| `scenes` | Scene manager: `scenes.pin("id")`, `scenes.pin(None)`, `scenes.scenes` |
| `show_overlay(scene_dict_or_id, seconds)` | Show a scene with priority |
| `notify(title, text, color, duration)` | Notification (list + overlay) |
| `brightness`, `set_brightness(0-100)` | Current brightness; set it temporarily (not saved, 0 = display off) |
| `scheduled_brightness` | What the brightness schedule asks for right now |
| `has_service(svc)` | Whether this service object is still active (stop background threads when not) |
| `add_template(name, scene_dict)` | Template from code (in addition to `templates/`) |
| `router` | FastAPI router for the mod's own routes ([below](#own-web-page-and-routes)) |
| `storage_dir` | Folder for the mod's own files, kept across updates |
| `display_size` | `(width, height)` of the matrix |
| `log`, `mod_dir`, `name` | Logger, folder and name of the mod |
| `self.place()` (in a service) | `(latitude, longitude)`: the service's own fields, or the place from the settings while they are `None` |

Never log secrets (API keys, tokens, passwords, URLs that contain them): the log can be read in
the web UI under **System → Log** and often ends up in bug reports.

On the Pi, Dotstage may only write to its data folder (`/var/lib/dotstage`) and a private `/tmp`;
everything else is read-only and `/home` is hidden. Keep your files in `api.storage_dir`. If a mod
really needs another folder: `sudo systemctl edit dotstage`, add `[Service]` and
`ReadWritePaths=/that/folder`, then restart. Network access works over IPv4/IPv6 and Unix sockets
(D-Bus); for Bluetooth add `RestrictAddressFamilies=AF_BLUETOOTH` in the same way. System calls
outside systemd's `@system-service` set (mount, kernel modules, ptrace, setting the clock …) fail
with "Operation not permitted".

Keep the `api` parameter in a variable if you need it later (e.g. in `fetch()`); classes defined
in `setup()` see it through the closure anyway.

## Elements

Fields are **pydantic fields**. Saving and the editor form are derived from them automatically:

| Annotation | Editor |
|---|---|
| `str`, `int`, `float`, `bool` | Text, number, toggle |
| `Literal["a", "b"]` | Selection |
| `X \| None` | Optional ("default") |
| Name ends in `color`, `fill`, `outline`, `background`, `border`, `shadow`, `track`, `marker` (optionally followed by `2`) | Color picker |
| Name ends in `font` / is `asset` | Picker for fonts / images |
| `colors: list[str]` | List of color pickers |
| `SecretStr` | Password field, never sent back to the UI |
| `Field(10, ge=0, description="…")` | Limits are validated; bounded numbers get a slider, the description becomes a tooltip |

Internal state belongs in `PrivateAttr` (not saved).

### Widget (built from primitives) – recommended

Dotstage already has a `progress` element; this example shows how a widget works.

```python
from pydantic import Field, PrivateAttr
from dotstage.nodes.primitives import Rect, Text

def setup(api):
    @api.register_node("load_bar")
    class LoadBar(api.Widget):
        """Bar for a value 0..100 from the data store."""

        key: str = "system.load"
        color: str = "#33dd66"
        update_hz: float = Field(2, ge=0)

        _width: int = PrivateAttr(0)

        def build(self, ctx, size):          # again after every field change
            self._width = size[0]
            return [Rect(w=size[0], h=size[1], outline="#444444", fill=None),
                    Rect(w=1, h=size[1], fill=self.color, outline=None, width=0)]

        def update(self, now, ctx):          # update_hz times per second
            value = float(ctx.data.get(self.key) or 0)
            width = max(1, int(self._width * min(value, 100) / 100))
            bar = self._parts[1]
            if bar.w != width:
                bar.w = width                # assigning marks it for redrawing
```

`build(ctx, size)` receives the widget's size (`w`/`h`, or the parent's). Parts in
`self._parts` can be changed in `update()`; every assignment to a field triggers a redraw.

### Custom primitive (draw directly)

```python
    @api.register_node("dot_grid")
    class DotGrid(api.Node):
        step: int = 4
        color: str = "#222222"

        def draw(self, img, draw, ctx):      # img: the parent's RGBA layer, draw: ImageDraw
            for x in range(self.x, img.width, self.step):
                for y in range(self.y, img.height, self.step):
                    draw.point((x, y), fill=self.color)
```

For animations, change some state in `update()` and call `self.mark_dirty()`; `draw()` is then
called at the next allowed render time.

Useful helpers in `dotstage.nodes.decor`: `gradient(size, colors, direction)` returns an RGBA
gradient image, `paint(img, mask, x, y, color, color2)` fills a mask with a color or gradient,
`scale_mask(mask, k)` enlarges a 1-bit mask with EPX smoothing, `ICONS` holds the pixel icons and
`icon_mask(name, size)` returns the mask of any icon (also `lucide:<name>`). The Lucide atlas in
`assets_builtin/icons/` is rebuilt with `python scripts/build_icons.py` after updating `@lucide/svelte`.

**Rules for elements** (they run in the render thread):
- Nothing blocking in `update()`/`draw()`: no network, no large files. That is what services are for.
- Only read from `ctx.data`; services write.
- `ctx.font(name)`, `ctx.image(name)`, `ctx.frames(name)` are cached and cheap.

## Services

```python
from pydantic import Field

def setup(api):
    @api.register_service("trains")
    class Trains(api.Service):
        """Next departures."""

        station: str = "8000105"
        interval: float = Field(60, ge=30)

        async def fetch(self):
            data = await api.get_json(f"https://v6.db.transport.rest/stops/{self.station}/departures?results=3")
            deps = data.get("departures", [])
            return {
                "next": deps[0]["line"]["name"] if deps else "",
                "_list": [{"title": d["line"]["name"], "when": d["when"][11:16]} for d in deps],
            }
```

- A `help` class attribute is shown in the web UI when the service is created or edited: a string,
  or `{"en": ..., "de": ...}`. It supports a small Markdown subset (paragraphs, `- ` lists,
  `**bold**`, `*italic*`, `` `code` ``, `[links](https://...)`); everything else is shown as plain text.

  ```python
  from typing import ClassVar

      class Trains(api.Service):
          help: ClassVar = {"en": "Find your station ID on [db.transport.rest](https://v6.db.transport.rest).",
                            "de": "Die Stations-ID findest du auf [db.transport.rest](https://v6.db.transport.rest)."}
  ```

- Returned keys become `<id>.<key>`, i.e. `{trains.next}`. Keys starting with `_` are meant for
  lists and internals (hidden in the UI, e.g. for `data_list`).
- `fetch()` runs in the web server's asyncio loop: **never block**. Use the `api` helpers for HTTP;
  run computation or blocking libraries via `await asyncio.to_thread(...)`.
- An exception is shown as an error on the service; the next attempts follow after 30
  seconds, then at growing gaps up to the `interval`.
- If a field names other services (e.g. `weather.temp`), override `renamed_refs(self, old, new)` and
  return the changed fields as a dict: it is called when a service gets a new ID.
- The IDs `var`, `global`, `notify` and `wifi` are taken by Dotstage's own values.
- Services have full access through `api`, e.g. as **input mods**:

```python
    @api.register_service("night_mode")
    class NightMode(api.Service):
        """Shows the scene 'night' at night."""
        interval: float = 60

        async def fetch(self):
            import time
            night = not 6 <= time.localtime().tm_hour < 22
            api.scenes.pin("night" if night and "night" in api.scenes.scenes else None)
            return {"active": night}
```

### With login (OAuth2 + PKCE)

```python
from typing import ClassVar
from pydantic import SecretStr
from dotstage.auth_oauth import OAuth2PKCE, access_token

    @api.register_service("my_service")
    class MyService(api.Service):
        oauth: ClassVar = OAuth2PKCE(
            auth_url="https://example.com/oauth/authorize",
            token_url="https://example.com/oauth/token",
            scopes=("read",),
            redirect_uri="http://127.0.0.1:8888/callback",        # register this with the provider
            extra_params=(("access_type", "offline"),),            # if the provider needs it
        )
        client_id: str = ""
        client_secret: SecretStr = SecretStr("")                   # only if the provider requires one

        async def fetch(self):
            token = await access_token(self)                      # refreshes expired tokens itself
            return await api.get_json("https://example.com/api/me", {"Authorization": f"Bearer {token}"})
```

The UI then shows **Connect** and the paste-the-address flow (see [Spotify and Google Calendar](../integrations/accounts.md#how-the-sign-in-works)).
Complete examples: `src/dotstage/mods_builtin/spotify` and `google_calendar`.

## Templates and assets

- `templates/*.json`: regular scene JSONs. They appear as `my_mod/<file name>` under "New scene".
  A file `<name>@64x64.json` is the variant of the same template for a 64×64 matrix; the UI
  automatically picks the variant matching the matrix size; on other sizes the best fitting one,
  scaled by a whole number or centered (`dotstage/fit.py`). Elements at x/y 0 with `w`/`h` 0 (or the
  full template size) keep spanning the whole matrix, so use that for backgrounds.
- Write templates in English and add translations in an `i18n` block. When a scene is created,
  every string that exactly matches a key is replaced, and every element type with a `lang`
  field gets the UI's language:

  ```json
  {"type": "scene", "name": "Events", "children": [{"type": "text", "text": "No events"}],
   "i18n": {"de": {"Events": "Termine", "No events": "Keine Termine"}}}
  ```

- Give your own elements and services a `lang: Lang = "en"` field (`from dotstage.i18n import Lang`)
  if they produce text; `dotstage.i18n.strftime(fmt, lang)` formats dates with translated day and
  month names. The UI sets `lang` automatically when it creates them.
- `assets/fonts`, `assets/images`: usable by name as if they had been uploaded (read-only).
- Images at runtime (e.g. covers) without writing to the SD card:
  `api.assets.put_memory("my_image", pil_image)` → available in the editor as asset `my_image`.

## Packaging and installing

```sh
cd examples/mods && zip -r hello.zip hello        # mod.json at the root or in exactly one folder
```

Drop the ZIP on the area at the top of the **Mods** page (or click there), then **System → Restart**.
Mods can also be disabled and deleted there (built-in ones can only be disabled).

> **Security:** mods are Python code and run with the privileges of the user `dotstage`.
> Only install mods from sources you trust.

## Transitions

A transition is a function `(old, new, t) -> image`: two RGB images of the matrix size and the
progress `t` from 0 to 1 (already eased). It must return `old` at 0 and `new` at 1. It then shows up
in the transition lists of the settings and the scene editor.

```python
def setup(api):
    @api.register_transition("curtain")
    def curtain(old, new, t):
        """The old scene splits in the middle and both halves slide out to the sides."""
        w, h = old.size
        half = round(w / 2 * (1 - t))
        out = new.copy()
        out.paste(old.crop((0, 0, w // 2, h)), (half - w // 2, 0))
        out.paste(old.crop((w // 2, 0, w, h)), (w - half, 0))
        return out
```

## Own web page and routes

A mod can bring its own page and API, e.g. a game controller or a settings screen of its own:

- `web/index.html` (plus any files next to it) is served at `/ext/<mod>/`; the Mods page shows an
  **Open** button and the page is listed under **Apps** (sidebar and overview). The page is plain
  HTML/JS (no build step); it shares the login cookie with the UI. Built-in mods name the app in
  their `web/src/lib/meta/<mod>.js` (`label`, `icon`, `page`: a short description, `app`: its name in the menu); other mods
  appear with their name.
- `api.router` is a FastAPI `APIRouter`; its routes live under `/api/ext/<mod>/` and require the
  login, WebSockets included.
- The files in `web/` are served **without** a login: anyone in your network can open them. Keep
  private data behind `api.router`.
- To stream pictures from the page to the matrix, use what `live`, `retro` and `doom` share:
  `/ext/page.js` in the page and `dotstage.browser_screen` (`BrowserScreen`, `add_stream`) in Python.

```python
from fastapi import WebSocket

def setup(api):
    @api.router.get("/hello")            # GET /api/ext/<mod>/hello
    async def hello():
        return {"size": api.display_size}

    @api.router.websocket("/live")       # WS /api/ext/<mod>/live
    async def live(ws: WebSocket):
        await ws.accept()
        ...
```

`api.storage_dir` is a folder for the mod's own files (`<data>/mod-data/<mod>/`, kept across
updates); `api.display_size` is the matrix size; `api.show_overlay(scene, seconds)` puts something on top of
the playlist. The built-in `retro` mod is a complete example. Disabling the mod removes its page and
routes after the restart.

## What else works as a mod

Clocks, effects, MQTT, Home Assistant, tickers and departures used to be ideas for mods and are now
built in, so look at the [Mods page](../using/web-interface.md#mods) first. Good candidates that are not:
GPIO buttons to switch scenes (as a service, e.g. with `gpiozero`, installed into the venv), a data
source for a local service or sensor, your own effect or transition.

Sharing a mod: put the folder in its own repository or share the ZIP (up to 10 MB, unpacked 20 MB and
2000 files). Mods that are useful to almost
everyone and need no account can become built-in mods; see [CONTRIBUTING.md](../../CONTRIBUTING.md).
