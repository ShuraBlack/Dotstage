# Architecture

For contributors and anyone curious how Dotstage works inside. At the end you know its threads,
the render loop, what runs with which rights, where data lives, how updates are installed and what
the web API offers.

## Process and threads

```
dotstage (one process, starts as root, then runs as user "dotstage")
├── C++ refresh thread (rpi-rgb-led-matrix)   isolated CPU core 3, no GIL: shifts bits out to the panels
├── engine thread (engine.py)                 render loop: tick scenes, compose layers, swap frames
├── editor preview thread (editor.py)         only while the web editor is open: renders the edited scene
├── asyncio main thread                       uvicorn/FastAPI (web UI, API, preview WebSocket), services
└── ffmpeg reader threads (video only)
```

- **Only the engine thread touches scene objects.** The web API replaces scenes as a whole
  (new object, atomic reference swap) instead of mutating them, so the scene tree needs no locks.
  The editor renders its own copy of a scene in its own thread.
- **Services** run as asyncio tasks and write into the data store (a dict). The engine thread only reads.
- Network access and anything blocking belongs in services, never in `update()`/`draw()`.

## Startup

The matrix is initialized first (as root, then privileges are dropped). Right after that a boot thread
plays the boot animation (`boot.py`) while mods, scenes and services load; when the engine starts,
the boot animation finishes its current loop and hands the display over.

## Render loop

Per tick (60 fps by default, `fps`):

1. `SceneManager.current(now)`: overlay before pinned scene before playlist rotation.
   New scene → `reset()` (timers back to zero, redraw everything) and a transition starts
   (`transitions.py`): the old frame is frozen and blended with the running new scene.
2. `scene.tick(now, ctx, size)` recursively:
   - `update()` only when `update_hz` is due (once at the start).
   - Changes set `dirty`. Every field assignment does that automatically.
   - An element only reports "changed" when it is dirty **and** `render_hz` allows it.
   - Containers (groups, widgets) only redraw their RGBA layer when a child reports something,
     and then compose it from their children. Unchanged subtrees only cost the comparison.
3. If the scene changed: layer → RGB → `canvas.SetImage()` → `SwapOnVSync()`
   (the library's double buffering). Otherwise nothing is sent to the matrix; the
   C++ thread keeps showing the last frame.

All drawing is done with **Pillow**. `SetPixel()` is about 8 times slower in Python than in C++,
while one `SetImage()` per frame is cheap. The same image goes to the web preview, which also
serves as the emulator during development.

Errors in elements (e.g. from mods) are logged; the display keeps running.

**Watchdog:** every 10 seconds the app tells systemd that the render thread and the asyncio thread
still run. After 2 minutes without that, systemd restarts Dotstage; the stacks of all threads are in
`journalctl -u dotstage`.

## Output backends

`display.py`: `RGBMatrixDisplay` (hardware) or `PreviewDisplay` (no hardware).
`backend = auto` uses the hardware if the `rgbmatrix` module is installed.
Hardware options (`rows`, `chain_length`, `hardware_mapping` …) can only be set at startup,
because the library drops root privileges afterwards. Changing them therefore needs a restart
(the UI says so). Brightness changes live.

**Schedule** ([Brightness schedule](../using/playlist.md#brightness-schedule)): the app applies it when a
window starts or ends. At brightness 0 (scheduled or manual) the engine stops rendering and all services stop fetching;
when the display comes back the scene is redrawn and every service fetches whose interval has passed since its last fetch. While an
update installs, the app plays the "update" screen (`screens.py`: the logo with "Updating"; the root updater has no access
to the matrix).

## Privileges

| Step | User |
|---|---|
| systemd starts `dotstage.service` | root (the library needs direct hardware access) |
| `RGBMatrix()` initializes the hardware and drops privileges | → `dotstage` (`drop_priv_user`) |
| Loading mods, scenes, services, web server | `dotstage` |
| Installing updates | root, but in a **separate** service (`dotstage-update.service`) |

The program code in `/opt/dotstage` is owned by root; the user `dotstage` can only write to
`/var/lib/dotstage`. A hijacked Dotstage process can therefore neither change the code that runs as
root on the next start, nor point the updater at a different repo (repo and token live in
root-owned files).

## Data layout

```
/opt/dotstage/                      (root)
├── current -> releases/<ver>    active version (symlink, switched atomically)
├── releases/<ver>/{src,venv}    current + previous version (rollback)
├── wheels/rgbmatrix-*.whl       matrix library, built once
├── vendor/rpi-rgb-led-matrix/   its source code (GPL)
└── install.state                repo, previous, disabled services …
/etc/dotstage/github-token          (root, 0600, only for a private fork)
/var/lib/dotstage/                  (dotstage)
├── tls/                         own CA and HTTPS certificate (ca.crt, server.crt, keys)
├── settings.json                settings (matrix, port, password hash, notify_token …)
├── scenes/<id>.json, playlists/<id>.json (+ playlists/active)
├── services.json, secrets.json (0600: OAuth tokens), globals.json (global values)
├── assets/{fonts,images,videos}/, assets/.cache/ (converted BDF fonts)
├── mods/<name>/, mods.json (disabled mods), mod-data/<mod>/ (files mods keep, e.g. ROMs)
├── backups/dotstage-<time>.zip  automatic backups (0600, settings.backup*, see backup.py)
├── session.key                  key for login sessions
└── update-request, update-status.json, update.log
```

## Extensibility

- Element and service types are **pydantic models** with a `type` field and are added to a
  registry by a decorator. That gives JSON (de)serialization, validation and the JSON schema
  from which the UI builds its forms (`GET /api/types`).
- Mods (`mods.py`) are loaded **before** scenes and services so their types are already known.
  Built-in mods live in `src/dotstage/mods_builtin/`, user mods in `<data>/mods/`.
- Scene templates are JSON files; `name@WxH.json` is a size variant, and `App.templates_for(size)`
  picks the one matching the display.

## Web API

All routes except status, login, setup, the API docs, the CA certificate and the webhooks (`/api/notify`, `POST /api/vars`) need a session (HttpOnly cookie,
SameSite=Strict, HMAC-signed, 30 days). Interactive docs: `http://<pi>/api/docs`
(the browser loads Swagger UI from the internet).

| Area | Routes |
|---|---|
| Auth | `GET /api/status`, `POST /api/setup`, `/login`, `/logout`, `/password` |
| Scenes | `GET /api/scenes`, `GET/PUT/DELETE /api/scenes/{id}`, `POST /api/scenes/{id}/pin`, `POST /api/unpin`, `GET /api/templates`, `GET /api/templates/thumb.png`, `GET /api/screens`, `POST /api/screens/{screen}` |
| Playlists | `GET/PUT /api/playlist` (the active one), `GET /api/playlists`, `GET/PUT/DELETE /api/playlists/{id}`, `POST /api/next`, `POST /api/previous`, `POST …/activate`, `GET …/export`, `POST /api/playlists/import` |
| Editor | `PUT /api/editor/scene` (live canvas, returns element boxes; `?live=true` puts it on the matrix), `DELETE /api/editor/live`, `POST /api/render` (PNG of any scene), `GET /api/scenes/{id}/thumb.png` |
| Types & data | `GET /api/types`, `GET /api/data`, `GET/PUT /api/globals`, `GET /api/vars`, `POST /api/vars` (session or token), `GET /api/icons`, `GET /api/icons/{name}.png` |
| Services | `GET /api/services`, `PUT/DELETE /api/services/{id}`, `POST …/refresh`, `POST …/rename`, `POST …/oauth/{start,finish,disconnect}` |
| Notifications | `POST /api/notify` (session or token), `GET/DELETE /api/notifications` |
| Assets | `GET/POST /api/assets/{fonts,images,videos}`, `GET/DELETE /api/assets/{kind}/{name}`, `GET /api/fonts/{name}.png` (sample text) |
| Mods | `GET/POST /api/mods`, `POST /api/mods/{name}/{enable,disable}`, `DELETE /api/mods/{name}`, `GET /api/mods/{name}/preview` |
| System | `GET/PUT /api/settings`, `POST /api/brightness`, `POST /api/schedule`, `POST /api/restart`, `POST /api/poweroff`, `GET /api/update`, `POST /api/update/{check,apply,rollback}`, `GET /api/system/{storage,memory,cpu,python,logs}`, `GET /api/tls/ca.crt` |
| Backup | `GET /api/export`, `POST /api/import`, `GET/POST /api/backups`, `GET /api/backups/{name}` |
| Wi-Fi | `GET/POST /api/wifi`, `GET /api/wifi/scan`, `POST /api/wifi/{name}/connect`, `DELETE /api/wifi/{name}` |
| Preview | `WS /api/preview` (`?source=editor` for the editor canvas): binary frames `[u16 width][u16 height][RGB…]`, max. 15 fps |

## Updater

```
UI "install update" → POST /api/update/apply → file /var/lib/dotstage/update-request
        → dotstage-update.path (systemd) starts dotstage-update.service (root)
        → GitHub API: latest release → download dotstage-X.Y.Z.tar.gz + .sha256, verify checksum
        → extract safely (no links, no paths outside) → releases/X.Y.Z/src
        → new venv: install the rgbmatrix wheel + Dotstage
        → switch the current symlink atomically, remember the old version as "previous", delete older ones
        → bring the systemd units up to date
        → systemctl restart dotstage → status in update-status.json (shown in the UI)
```

`dotstage-update.timer` starts the same service daily; without a request, `auto_update` applies.
Releases are built by `.github/workflows/release.yml` on a `v*` tag (including the web UI).
