# Development

## Setup

Requirements: Python ≥ 3.11, Node ≥ 20, optionally ffmpeg (video tests).

```sh
python -m venv .venv
.venv/Scripts/pip install -e .[dev]          # Linux/macOS: .venv/bin/pip
cd web && npm ci && npm run build && cd ..   # builds the UI into src/dotstage/web/dist
```

## Running without a matrix

```sh
python -m dotstage --data data config web_port=8765 web_host=127.0.0.1
python -m dotstage --data data run --backend preview
python -m dotstage --data data run --backend preview --mods examples/mods/hello   # with a mod folder
```

Open `http://127.0.0.1:8765` and set a password on the first visit. `data/` is in `.gitignore`.

**UI with hot reload:** run the backend as above, plus `cd web && npm run dev` →
`http://localhost:5173` (proxies `/api` including the WebSocket to port 8765).

## CLI

| Command | Purpose |
|---|---|
| `dotstage run [--backend auto\|rgbmatrix\|preview] [--mods DIR]` | start (default) |
| `dotstage config [key=value …]` | show/change settings, e.g. `matrix.rows=16` |
| `dotstage set-password` | set the admin password (reads stdin when piped) |
| `dotstage update [run\|check\|apply\|rollback]` | updater (root, normally via systemd) |

Always run as `python -m dotstage --data <folder> …`; without `--data`, `/var/lib/dotstage` is used if it
exists, otherwise `./data`.

## Tests & quality

```sh
pytest                    # ~180 tests: rendering, scheduler, API, mods, OAuth, updater, video
ruff check src tests examples
python scripts/gen_docs.py   # regenerates docs/reference.md + docs/img/*.png
```

The updater test needs symlinks and is skipped on Windows without developer mode;
the video tests need ffmpeg. CI (`.github/workflows/ci.yml`) tests Python 3.11 and 3.13,
checks the installer script with shellcheck and builds the UI.

## Project structure

```
src/dotstage/
├── __main__.py        CLI
├── app.py             wires everything together
├── config.py          settings (pydantic) ↔ settings.json
├── display.py         hardware and preview backend
├── engine.py          render thread
├── editor.py          live canvas and thumbnails for the web editor
├── scenes.py          scene files, playlist, pinning, overlays
├── nodes/             base (Node, Container, Widget, Group, registry, placeholders),
│                      primitives, decor (gradient, icon, progress, EPX scaling),
│                      groups (widgets, Scene), media, video, weather
├── services/          base (Service, ServiceManager, HTTP helpers), builtin
├── assets.py          fonts/images/videos, caches, in-memory images
├── mods.py            mod loader and mod API
├── auth_oauth.py      OAuth2 + PKCE for services
├── notifications.py   notifications and the built-in overlay
├── secrets_store.py   secrets.json
├── updater.py         self-update (root)
├── web/               api.py (FastAPI), auth.py (password, sessions), dist/ (built UI)
├── templates/         built-in scene templates (name.json, name@64x64.json)
├── mods_builtin/      Spotify, Google Calendar
└── assets_builtin/    bundled BDF fonts
web/                   Svelte 5 UI (Vite)
scripts/               install.sh, build-image.sh, gen_docs.py
packaging/             systemd units, dotstage.conf.example
examples/mods/hello    example mod
```

## Release

1. Bump `__version__` in `src/dotstage/__init__.py` (e.g. `0.2.0`) and commit.
2. `git tag v0.2.0 && git push --tags`
3. GitHub Actions builds the UI and publishes `dotstage-0.2.0.tar.gz` + `.sha256` (plus a copy named
   `pyxel-0.2.0.tar.gz` for installs from before the rename).
   Installed Pis see the update under **System → Updates**, or install it automatically
   depending on `auto_update`.

The matrix library is pinned to a commit in the installer (`RGBMATRIX_COMMIT`).
To update it, change the commit and test on real hardware. The wheel is rebuilt on the next
installer run.
