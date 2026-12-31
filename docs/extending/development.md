# Development

For contributors and mod authors who want to run Dotstage from the source code. At the end you have a
working checkout with the backend, the web UI (with hot reload if you like), the tests and the docs
generators. To just try Dotstage on a PC, [Try it on your PC](../getting-started/try-on-your-pc.md) is
quicker and needs no Node.js.

## Setup

Requirements: Python ≥ 3.11, Node 20.19+ or 22.12+, optionally ffmpeg (video tests).

```sh
python -m venv .venv
.venv\Scripts\activate                       # Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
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
| `dotstage run [--backend auto\|rgbmatrix\|preview] [--mods DIR]` | start (default); `--mods` can be given several times |
| `dotstage config [key=value …]` | show/change settings, e.g. `matrix.rows=16` |
| `dotstage set-password` | set the admin password (reads stdin when piped) |
| `dotstage update [run\|check\|apply\|rollback]` | updater (root, normally via systemd) |
| `dotstage --version` | show the version |

Always run as `python -m dotstage --data <folder> …`; without `--data`, `/var/lib/dotstage` is used if it
exists, otherwise `./data`.

## Tests & quality

```sh
pytest                    # more than 600 tests: rendering, scheduler, API, mods, OAuth, updater, video
UPDATE_GOLDEN=1 pytest tests/test_golden.py   # after a wanted change to how templates look
(cd web && npm run check) # svelte-check: compiler and accessibility warnings
(cd web && npm test)      # unit tests of the editor's helpers
ruff check src tests examples scripts
python scripts/gen_docs.py   # regenerates docs/reference/*.md and docs/img/scenes/*.png
python scripts/make_media.py # all of the above plus UI screenshots, docs/img/hero.gif, social preview
```

`make_media.py` needs the built UI, `pip install -e .[docs]` and a browser for Playwright
(`playwright install chromium`, or an installed Microsoft Edge). It starts Dotstage on a temporary data
folder with sample data, so no service fetches anything; run it after UI changes and check the
pictures before committing.

The updater test needs symlinks and is skipped on Windows without developer mode;
the video tests need ffmpeg. CI (`.github/workflows/ci.yml`) tests Python 3.11 and 3.13,
checks the installer script with shellcheck, runs svelte-check and the web tests and builds the UI.

**Golden images:** `tests/test_golden.py` renders every scene template the way `gen_docs.py` does (frozen
clock, fixed random numbers, demo data) and compares the raw frames pixel by pixel with
`tests/golden/*.png`. When a template, element or font changes on purpose, write new references with
`UPDATE_GOLDEN=1 pytest tests/test_golden.py`, look at the changed files in the diff and commit them
with the change.

## Project structure

```
src/dotstage/
├── __main__.py        CLI
├── app.py             wires everything together
├── config.py          settings (pydantic) ↔ settings.json
├── display.py         hardware and preview backend
├── engine.py          render thread
├── boot.py            boot animation while starting
├── editor.py          live canvas and thumbnails for the web editor
├── scenes.py          scene files, playlists, pinning, overlays
├── screens.py         the boot/notification/update screens as editable scenes
├── transitions.py     scene transitions
├── fit.py             templates on panels of other sizes
├── playback.py        "now playing" values: running position, colors from the cover
├── sun.py             sunrise and sunset, computed offline
├── transfer.py        export and import of the whole setup
├── backup.py          automatic backups
├── browser_screen.py  pictures streamed from a mod's web page (live, retro, doom)
├── util.py            small helpers for mods and services (times, prices, distances, basic auth)
├── nodes/             base (Node, Container, Widget, Group, registry, placeholders),
│                      primitives, decor (gradient, icon, progress, EPX scaling),
│                      groups (widgets, Scene), media, video, weather, sky, charts, filters, motion,
│                      live (bases for animated pictures of a service's data)
├── services/          base (Service, ServiceManager, HTTP helpers), builtin
├── assets.py          fonts/images/videos, caches, in-memory images
├── mods.py            mod loader and mod API
├── auth_oauth.py      OAuth2 + PKCE for services
├── notifications.py   notifications and the built-in overlay
├── secrets_store.py   secrets.json
├── i18n.py            languages for text on the matrix
├── wifi.py            Wi-Fi via NetworkManager, setup hotspot
├── tls.py             HTTPS: own CA and certificate
├── sysinfo.py         SD card, RAM, CPU and Python figures
├── updater.py         self-update (root)
├── web/               api.py (FastAPI: login, preview, web pages), routes/ (the REST API by area:
│                      scenes, services, variables, library, system), auth.py (password, sessions), page.js (shared by the mods' pages), dist/ (built UI)
├── templates/         built-in scene templates (name.json, name@64x64.json)
├── mods_builtin/      the 52 built-in mods (clocks, effects, weather warnings, Spotify …)
└── assets_builtin/    bundled BDF fonts, icons, boot animation
src/pyxel/             alias package: old "pyxel" imports map to dotstage
web/                   Svelte 5 UI (Vite)
scripts/               install.sh, build-image.sh, imager_manifest.py, gen_docs.py, make_media.py, make_video.py, make_brand.py, build_icons.py
packaging/             systemd units, dotstage.conf.example
examples/mods/hello    example mod
```

## Release

1. Bump `__version__` in `src/dotstage/__init__.py` (e.g. `1.0.0`) and commit. Update the version in
   the download link of [Try it on your PC](../getting-started/try-on-your-pc.md).
2. `git tag v1.0.0 && git push --tags`
3. GitHub Actions runs the CI checks first; if they fail, nothing is released. Then it builds the UI and publishes `dotstage-1.0.0.tar.gz` + `.sha256` (plus a copy named
   `pyxel-1.0.0.tar.gz` for installs from before the rename). A second job then builds the SD card
   image `dotstage-1.0.0.img.xz` + `.sha256` and `dotstage.rpi-imager-manifest` (Raspberry Pi Imager 2
   offers user/Wi-Fi/SSH only through it) from that archive and adds them (about 10 minutes). To
   rebuild only the image of an existing release (it failed, or a newer Raspberry Pi OS is out):
   **Actions → Release → Run workflow**, tag `v1.0.0`. That uses the workflow of the chosen branch;
   **Re-run failed jobs** uses the one of the tag.
   Only the three newest releases keep their image (`KEEP` in the workflow); older images are
   removed with each release, their archives stay. A manually rebuilt image stays until the next release.
   Another job publishes the package to PyPI (Trusted Publishing).
   Installed Pis see the update under **System → Updates**, or install it automatically
   depending on `auto_update`.

A tag with a suffix such as `v1.0.0-rc.1` (`__version__ = "1.0.0-rc.1"`) becomes a GitHub
pre-release without an SD card image; on PyPI, pip installs it only with `--pre`. The installer, Raspberry Pi Imager and the updater skip it;
only Pis with **System → Updates → Include pre-releases** get it. Versions sort as
`1.0.0-rc.1 < 1.0.0-rc.2 < 1.0.0`, so the final release reaches those Pis as an update too.

To try a change on your own Pi without a release: build the web UI, copy the checkout (without
`node_modules`, `.venv` and `data`) to the Pi and run `sudo bash scripts/install.sh --local --skip-os`
there. That version is called `local-…` and the updater treats every release as newer: set automatic
updates to `off` or `check` meanwhile.

The matrix library is pinned to a commit in the installer (`RGBMATRIX_COMMIT`).
To update it, change the commit and test on real hardware. The wheel is rebuilt on the next
installer run.
