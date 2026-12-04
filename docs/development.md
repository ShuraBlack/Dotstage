# Entwicklung

## Setup

Voraussetzungen: Python ≥ 3.11, Node ≥ 20, optional ffmpeg (Video-Tests).

```sh
python -m venv .venv
.venv/Scripts/pip install -e .[dev]          # Linux/macOS: .venv/bin/pip
cd web && npm ci && npm run build && cd ..   # baut die UI nach src/pyxel/web/dist
```

## Starten ohne Matrix

```sh
python -m pyxel --data data config web_port=8765 web_host=127.0.0.1
python -m pyxel --data data run --backend preview
python -m pyxel --data data run --backend preview --mods examples/mods/hello   # mit Mod-Ordner
```

`http://127.0.0.1:8765`, beim ersten Aufruf Passwort festlegen. `data/` ist in `.gitignore`.

**UI mit Hot-Reload:** Backend wie oben laufen lassen, dazu `cd web && npm run dev` →
`http://localhost:5173` (leitet `/api` inkl. WebSocket an Port 8765 weiter).

## CLI

| Befehl | Zweck |
|---|---|
| `pyxel run [--backend auto\|rgbmatrix\|preview] [--mods DIR]` | starten (Standard) |
| `pyxel config [key=value …]` | Einstellungen zeigen/ändern, z. B. `matrix.rows=16` |
| `pyxel set-password` | Admin-Passwort setzen (liest stdin, wenn gepipt) |
| `pyxel update [run\|check\|apply\|rollback]` | Updater (root, normalerweise per systemd) |

Immer mit `python -m pyxel --data <ordner> …`; ohne `--data` gilt `/var/lib/pyxel`, falls vorhanden, sonst `./data`.

## Tests & Qualität

```sh
pytest                    # ~60 Tests: Rendering, Scheduler, API, Mods, OAuth, Updater, Video
ruff check src tests examples
python scripts/gen_docs.py   # docs/reference.md + docs/img/*.png neu erzeugen
```

Der Updater-Test braucht Symlinks und wird unter Windows ohne Entwicklermodus übersprungen;
die Video-Tests brauchen ffmpeg. Die CI (`.github/workflows/ci.yml`) testet Python 3.11 und 3.13,
prüft das Installer-Skript mit shellcheck und baut die UI.

## Projektstruktur

```
src/pyxel/
├── __main__.py        CLI
├── app.py             verdrahtet alles
├── config.py          Settings (pydantic) ↔ settings.json
├── display.py         Hardware- und Vorschau-Backend
├── engine.py          Render-Thread
├── scenes.py          Szenen-Dateien, Playlist, Pin, Overlays
├── nodes/             base (Node, Container, Widget, Group, Registry, Platzhalter),
│                      primitives, groups (Widgets, Scene), media, video, weather
├── services/          base (Service, ServiceManager, HTTP-Helfer), builtin
├── assets.py          Fonts/Bilder/Videos, Caches, In-Memory-Bilder
├── mods.py            Mod-Loader und Mod-API
├── auth_oauth.py      OAuth2 + PKCE für Services
├── notifications.py   Benachrichtigungen
├── secrets_store.py   secrets.json
├── updater.py         Self-Update (root)
├── web/               api.py (FastAPI), auth.py (Passwort, Sessions), dist/ (gebaute UI)
├── templates/         eingebaute Szenen-Vorlagen
├── mods_builtin/      Spotify, Google Kalender
└── assets_builtin/    mitgelieferte BDF-Fonts
web/                   Svelte-5-UI (Vite)
scripts/               install.sh, build-image.sh, gen_docs.py
packaging/             systemd-Units, pyxel.conf.example
examples/mods/hello    Beispiel-Mod
```

## Release

1. `__version__` in `src/pyxel/__init__.py` erhöhen (z. B. `0.2.0`), committen.
2. `git tag v0.2.0 && git push --tags`
3. GitHub Actions baut die UI und veröffentlicht `pyxel-0.2.0.tar.gz` + `.sha256`.
   Installierte Pis sehen das Update unter **Einstellungen → Updates** bzw. installieren es
   je nach `auto_update`.

Die Matrix-Bibliothek ist im Installer auf einen Commit festgelegt (`RGBMATRIX_COMMIT`).
Zum Aktualisieren den Commit ändern und auf echter Hardware testen. Beim nächsten Installer-Lauf
wird das Wheel neu gebaut.
