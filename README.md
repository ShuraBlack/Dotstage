# Pyxel

Modulares Szenen-Framework für HUB75-RGB-LED-Matrizen am Raspberry Pi (3, Zero 2 W, 4, 5),
aufgebaut auf [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix).

Szenen aus Texten, Formen, Bildern, GIFs, Videos und Live-Daten (Wetter, Spotify, Kalender,
Benachrichtigungen …) werden im Browser zusammengeklickt und laufen als Playlist auf der Matrix.
Neue Elemente und Datenquellen kommen als **Mods** dazu: ein Ordner mit etwas Python.

| | | | |
|---|---|---|---|
| ![Uhr](docs/img/pyxel_clock-date.png) | ![Wetter](docs/img/pyxel_weather.png) | ![Dashboard](docs/img/pyxel_dashboard.png) | ![Spotify](docs/img/spotify_now-playing.png) |
| Uhr & Datum | Wetter (animiert, Tageszeit) | Dashboard mit Benachrichtigungen | Spotify Now Playing |
| ![Bild mit Uhr](docs/img/pyxel_image-clock.png) | ![Kalender](docs/img/google_calendar_agenda.png) | ![Diashow](docs/img/pyxel_slideshow.png) | ![Mod](docs/img/hello_bounce.png) |
| Bild/GIF mit Uhr | Google Kalender | Diashow | Beispiel-Mod |

Für 64×64-Matrizen gibt es eigene Varianten:

| | | | |
|---|---|---|---|
| ![Uhr 64×64](docs/img/pyxel_clock-date_64x64.png) | ![Wetter 64×64](docs/img/pyxel_weather_64x64.png) | ![Dashboard 64×64](docs/img/pyxel_dashboard_64x64.png) | ![Kalender 64×64](docs/img/google_calendar_agenda_64x64.png) |

## Funktionen

- **Web-Oberfläche** (läuft auf dem Pi): Live-Vorschau, Szenen-Editor, Playlist, Services,
  Assets, Mods, Einstellungen, Updates. Login mit Admin-Passwort.
- **Szenen-Baum:** Primitives (Text, Linie, Rechteck, Kreis, Polygon, Bild) → Widgets
  (Label, Lauftext, Uhr, Datum, Wetter-Icon, Diashow, Video, Listen …) → Gruppen → Szene.
  Jedes Element hat eigene **Update- und Render-Frequenzen**; gezeichnet wird nur, was sich ändert.
- **Live-Daten** über Platzhalter: `{weather.temp:.0f}°C`, `{spotify.title}`, `{calendar.next_when}` …
- **Services:** System, beliebige JSON-APIs, Wetter (open-meteo, ohne Key), Spotify und Google
  Kalender (OAuth), Benachrichtigungen per Webhook (z. B. aus Home Assistant).
- **Mods:** eigene Elemente, Services, Szenen-Vorlagen und Assets; Installation als ZIP über die UI.
- **Installer** mit OS-Optimierung, systemd-Service, **Auto-Updater** mit Rollback und ein Skript
  für ein **fertiges SD-Karten-Image**.
- Entwicklung ohne Hardware: die Vorschau im Browser ist der Emulator (auch unter Windows).

## Schnellstart

**Variante A – fertiges Image** (am einfachsten): Image bauen bzw. herunterladen, mit dem
Raspberry Pi Imager flashen, `pyxel.conf` auf der SD-Karte anpassen, booten.
→ [docs/image.md](docs/image.md)

**Variante B – auf ein vorhandenes Raspberry Pi OS Lite (64-Bit):**

```sh
curl -sSL https://raw.githubusercontent.com/ShuraBlack/Pyxel/main/scripts/install.sh | sudo bash
# oder aus einem Checkout:  git clone https://github.com/ShuraBlack/Pyxel.git && sudo Pyxel/scripts/install.sh --local
```

Danach im Browser `http://<hostname>.local` öffnen. → [docs/installation.md](docs/installation.md)

**Variante C – am PC ausprobieren (ohne Matrix):**

```sh
python -m venv .venv && .venv/Scripts/pip install -e .[dev]     # Linux/macOS: .venv/bin/pip
python -m pyxel --data data config web_port=8765 web_host=127.0.0.1
cd web && npm ci && npm run build && cd ..
python -m pyxel --data data run --backend preview
```

`http://127.0.0.1:8765` öffnen, beim ersten Aufruf ein Passwort festlegen. → [docs/development.md](docs/development.md)

## Dokumentation

| Thema | Inhalt |
|---|---|
| [Installation](docs/installation.md) | Hardware, Installer, OS-Optimierungen, Service, Updates, Fehlersuche |
| [Fertiges Pi-Image](docs/image.md) | SD-Image bauen, `pyxel.conf`, erster Start |
| [Szenen](docs/scenes.md) | Elemente, Frequenzen, Platzhalter, Fonts, Bilder, Playlist, Overlays |
| [Services & Daten](docs/services.md) | Eingebaute Services, Webhook, Spotify/Google einrichten |
| [Mods schreiben](docs/mods.md) | Eigene Elemente, Services, OAuth, Vorlagen, Packen & Installieren |
| [Referenz](docs/reference.md) | Alle Elemente und Services mit Feldern (automatisch erzeugt) |
| [Architektur](docs/architecture.md) | Threads, Render-Loop, Rechte, Datenablage, Updater, API |
| [Entwicklung](docs/development.md) | Setup, Tests, UI-Entwicklung, Releases |

## Lizenz

MIT (siehe [LICENSE](LICENSE)). Die Matrix-Bibliothek steht unter GPL-2.0 und wird nicht
mitgeliefert: Der Installer lädt sie und legt ihren Quellcode unter `/opt/pyxel/vendor/` ab.
Die mitgelieferten BDF-Fonts (`src/pyxel/assets_builtin/fonts`) sind gemeinfrei.
