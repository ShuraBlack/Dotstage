<p align="center"><img src="docs/brand/dotstage-wordmark.gif" alt="Dotstage" width="520"></p>

<p align="center">
  <a href="https://github.com/ShuraBlack/Dotstage/releases"><img src="https://img.shields.io/github/downloads/ShuraBlack/Dotstage/total?style=for-the-badge&color=blue" alt="Downloads"></a>
  <a href="https://github.com/ShuraBlack/Dotstage/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ShuraBlack/Dotstage/ci.yml?style=for-the-badge&logo=github" alt="CI"></a>
  <a href="https://github.com/ShuraBlack/Dotstage/releases"><img src="https://img.shields.io/github/v/release/ShuraBlack/Dotstage?style=for-the-badge" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/ShuraBlack/Dotstage?style=for-the-badge" alt="License: MIT"></a>
</p>

# Dotstage

Formerly known as Pyxel.

Modular scene framework for HUB75 RGB LED matrices on the Raspberry Pi (3, Zero 2 W, 4, 5),
built on [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix).

Scenes made of text, shapes, images, GIFs, videos and live data (weather, Spotify, calendar,
notifications …) are put together in the browser and run as a playlist on the matrix.
New elements and data sources are added as **mods**: a folder with a bit of Python.

> **Status:** early (0.x). Developed and tested on a Raspberry Pi 3; other boards and panel
> setups are less tested. Settings and the mod API may still change between minor versions.

| | | | |
|---|---|---|---|
| ![Clock](docs/img/dotstage_clock-date.png) | ![Weather](docs/img/dotstage_weather.png) | ![Dashboard](docs/img/dotstage_dashboard.png) | ![Spotify](docs/img/spotify_now-playing.png) |
| Clock & date | Weather (animated, time of day) | Dashboard with notifications | Spotify now playing |
| ![Image with clock](docs/img/dotstage_image-clock.png) | ![Calendar](docs/img/google_calendar_agenda.png) | ![Slideshow](docs/img/dotstage_slideshow.png) | ![Mod](docs/img/hello_bounce.png) |
| Image/GIF with clock | Google Calendar | Slideshow | Example mod |

64×64 matrices get their own variants:

| | | | |
|---|---|---|---|
| ![Clock 64×64](docs/img/dotstage_clock-date_64x64.png) | ![Weather 64×64](docs/img/dotstage_weather_64x64.png) | ![Dashboard 64×64](docs/img/dotstage_dashboard_64x64.png) | ![Calendar 64×64](docs/img/google_calendar_agenda_64x64.png) |

Built-in mods add clocks, effects and more data sources:

| | | | |
|---|---|---|---|
| ![Word clock](docs/img/clocks_word-clock_64x64.png) | ![Nixie](docs/img/clocks_nixie_64x64.png) | ![Plasma clock](docs/img/effects_plasma-clock_64x64.png) | ![Fireplace](docs/img/effects_fireplace_64x64.png) |
| Word clock | Nixie tubes | Plasma clock | Fireplace |
| ![Forecast](docs/img/dotstage_forecast_64x64.png) | ![Departures](docs/img/transit_departures_64x64.png) | ![Air quality](docs/img/air_air_64x64.png) | ![System](docs/img/dotstage_system_64x64.png) |
| Forecast | Departures (Transitous) | Air quality & pollen | System monitor |
| ![Pong clock](docs/img/clocks_pong_64x64.png) | ![Rain forecast](docs/img/nowcast_rain_64x64.png) | ![Homelab](docs/img/homelab_dashboard_64x64.png) | ![Wi-Fi guest](docs/img/widgets_wifi-guest_64x64.png) |
| Pong clock | Rain in the next 2 h | Homelab | Wi-Fi QR code |

## Features

- **Web interface** (runs on the Pi): live preview, scene editor, playlist, services,
  assets, mods, settings, updates. Login with an admin password.
  
<img width="664" height="360" alt="Overview" src="https://github.com/user-attachments/assets/7bd33ac8-90f2-4b5d-aa9b-08425c4f7879" />
  
- **Scene tree:** primitives (text, line, rectangle, circle, polygon, image) → widgets
  (label, scrolling text, clock, date, weather icon, slideshow, video, lists …) → groups → scene.
  Every element has its own **update and render rates**; only what changes is redrawn.

<img width="603" height="360" alt="Scene" src="https://github.com/user-attachments/assets/67d8ca29-c8d5-4556-aa24-c1782358301a" />
  
- **Live data** via placeholders: `{weather.temp:.0f}°C`, `{spotify.title}`, `{calendar.next_when}` …
- **Services:** system, any JSON API, weather with sun & moon (open-meteo, no key), Home Assistant,
  public transport, iCal incl. bin days, air quality, stocks & crypto, electricity prices, RSS,
  DHL parcels, GitHub, MQTT (with Home Assistant discovery), formulas over other services,
  sensors on the Pi (climate, light, motion), rain nowcast, water levels, Jellyfin/Plex/Sonos/MPD/
  Last.fm, holidays, mail, Todoist, Formula 1 and live scores, Proxmox/Docker, Spotify and Google
  Calendar (OAuth), notifications via webhook.
- **Playlist with rules:** time windows per weekday and data conditions (e.g. only while music
  plays); **schedule** for brightness, display off at night pauses rendering.
- **Mods:** your own elements, services, scene templates and assets; install as a ZIP from the UI.
- **Installer** with OS tuning, systemd service, **auto-updater** with rollback, and a script
  that builds a **ready-to-flash SD card image**.
- Development without hardware: the browser preview is the emulator (Windows works too).

## Quick start

**Option A – ready-made image** (easiest): build or download the image, flash it with
Raspberry Pi Imager, edit `dotstage.conf` on the SD card, boot.
→ [docs/image.md](docs/image.md)

**Option B – on an existing Raspberry Pi OS Lite (64-bit):**

```sh
curl -sSL https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/scripts/install.sh | sudo bash
# or from a checkout:  git clone https://github.com/ShuraBlack/Dotstage.git && sudo Dotstage/scripts/install.sh --local
```

Then open `http://<hostname>.local` in a browser. → [docs/installation.md](docs/installation.md)

**Option C – try it on your PC (no matrix):**

```sh
python -m venv .venv && .venv/Scripts/pip install -e .[dev]     # Linux/macOS: .venv/bin/pip
python -m dotstage --data data config web_port=8765 web_host=127.0.0.1
cd web && npm ci && npm run build && cd ..
python -m dotstage --data data run --backend preview
```

Open `http://127.0.0.1:8765` and set a password on the first visit. → [docs/development.md](docs/development.md)

## Coming from Pyxel?

The project was renamed because "Pyxel" is already a well-known Python game engine. Installed Pis
follow with the normal updater, in two steps:

- **0.8.0 renamed the software.** The Python package and command are `dotstage`
  (`python -m dotstage …`). Mods with `from pyxel…` imports and `min_pyxel` in `mod.json` still
  load; new mods use `dotstage` and `min_dotstage`.
- **0.9.0 renames what lives on the Pi.** Right after the update, the updater moves `/opt/pyxel`,
  `/var/lib/pyxel` and `/etc/pyxel` to `/opt/dotstage`, `/var/lib/dotstage` and `/etc/dotstage`,
  renames the `pyxel` user and the `pyxel*` systemd services to `dotstage`, and `pyxel.conf` on the
  boot partition to `dotstage.conf`. It takes a few seconds; the matrix restarts once. The old
  paths stay as links to the new ones, so scripts and paths you entered keep working, and so does
  a rollback to 0.8 from System → Updates (and back again). Your scenes,
  settings, saved Wi-Fi networks and the Home Assistant devices of the MQTT mod stay as they are.
  The setup hotspot is now called `Dotstage-<hostname>`. A Pi without the updater (installed
  with "no" to the systemd service) is renamed the next time you run `install.sh`.

From 0.9 on, the commands in these docs use the new names (`systemctl status dotstage`, …).
Old links to `github.com/ShuraBlack/Pyxel` and the old install URL forward to this repository.

## Documentation

| Topic | Contents |
|---|---|
| [Installation](docs/installation.md) | Hardware, installer, OS tuning, service, updates, troubleshooting |
| [Ready-made Pi image](docs/image.md) | Building the SD image, `dotstage.conf`, first boot |
| [Scenes](docs/scenes.md) | Elements, rates, placeholders, fonts, design tools, images, playlist, overlays |
| [Services & data](docs/services.md) | Built-in services, webhook, setting up Spotify/Google |
| [Writing mods](docs/mods.md) | Your own elements, services, OAuth, templates, packaging & installing |
| [Reference](docs/reference.md) | All elements and services with their fields (generated) |
| [Architecture](docs/architecture.md) | Threads, render loop, privileges, data layout, updater, API |
| [Development](docs/development.md) | Setup, tests, UI development, releases |

## Contributing

Bug reports, ideas, mods and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).
Security issues please report privately, see [SECURITY.md](SECURITY.md).

## Credits & data sources

- [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix) drives the panel (GPL-2.0).
- Weather and air quality: [Open-Meteo](https://open-meteo.com) (data under CC BY 4.0, free for
  non-commercial use).
- Public transport: [Transitous](https://transitous.org) and [its data sources](https://transitous.org/sources/)
  (non-commercial use; please keep the fetch interval at 2 minutes or more).
- Water levels: [PEGELONLINE](https://www.pegelonline.wsv.de) (WSV); holidays: [Nager.Date](https://date.nager.at);
  ISS: [wheretheiss.at](https://wheretheiss.at); Formula 1: [Jolpica](https://github.com/jolpica/jolpica-f1);
  "On this day": Wikipedia (CC BY-SA); scores: ESPN's public, unofficial scoreboard.
- Spotify and Google Calendar need your own developer app; see [Services](docs/services.md).
  Dotstage is not affiliated with Spotify, Google or any data provider.

## License

MIT (see [LICENSE](LICENSE)). The matrix library is GPL-2.0 and is not bundled: the installer
downloads it and keeps its source code in `/opt/dotstage/vendor/`.
The bundled BDF fonts (`src/dotstage/assets_builtin/fonts`) are public domain.
