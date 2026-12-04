# Architektur

## Prozess und Threads

```
pyxel (ein Prozess, startet als root, läuft danach als User "pyxel")
├── C++-Refresh-Thread (rpi-rgb-led-matrix)   isolierter CPU-Kern 3, ohne GIL: schiebt Bits an die Panels
├── Engine-Thread (engine.py)                 Render-Loop: Szenen ticken, Ebenen zusammensetzen, Frame tauschen
├── asyncio-Hauptthread                       uvicorn/FastAPI (Web-UI, API, Vorschau-WebSocket), Services
└── ffmpeg-Leser-Threads (nur bei Video)
```

- **Nur der Engine-Thread fasst Szenen-Objekte an.** Die Web-API ersetzt Szenen als Ganzes
  (neues Objekt, atomarer Referenztausch) statt sie zu verändern. Dadurch braucht der Szenenbaum keine Locks.
- **Services** laufen als asyncio-Tasks und schreiben in den Datenspeicher (ein dict). Der Engine-Thread liest nur.
- Netzwerk und Blockierendes gehören in Services, nie in `update()`/`draw()`.

## Render-Loop

Pro Tick (Standard 60 fps, `fps`):

1. `SceneManager.current(now)`: Overlay vor festgehaltener Szene vor Playlist-Rotation.
   Neue Szene → `reset()` (Timer zurück, alles neu zeichnen).
2. `scene.tick(now, ctx, size)` rekursiv:
   - `update()` nur, wenn `update_hz` fällig ist (beim Start einmal).
   - Änderungen setzen `dirty`. Jede Feld-Zuweisung tut das automatisch.
   - Ein Element meldet „geändert“ nur, wenn es dirty ist **und** `render_hz` es erlaubt.
   - Container (Gruppen, Widgets) zeichnen ihre RGBA-Ebene nur neu, wenn ein Kind etwas meldet,
     und setzen sie dann aus den Kindern zusammen. Unveränderte Teilbäume kosten nur den Vergleich.
3. Hat sich die Szene geändert: Ebene → RGB → `canvas.SetImage()` → `SwapOnVSync()`
   (Double-Buffering der Bibliothek). Sonst wird nichts an die Matrix geschickt; der
   C++-Thread zeigt das letzte Bild weiter an.

Gezeichnet wird ausschließlich mit **Pillow**. `SetPixel()` ist in Python etwa 8-mal langsamer als
in C++, ein `SetImage()` pro Frame dagegen günstig. Dasselbe Bild geht an die Web-Vorschau, die damit
gleichzeitig der Emulator für die Entwicklung ist.

Fehler in Elementen (z. B. aus Mods) werden geloggt; die Anzeige läuft weiter.

## Ausgabe-Backends

`display.py`: `RGBMatrixDisplay` (Hardware) oder `PreviewDisplay` (keine Hardware).
`backend = auto` nimmt die Hardware, wenn das Modul `rgbmatrix` installiert ist.
Hardware-Optionen (`rows`, `chain_length`, `hardware_mapping` …) lassen sich nur beim Start setzen,
weil die Bibliothek danach die root-Rechte abgibt. Eine Änderung braucht deshalb einen Neustart
(die UI zeigt das an). Die Helligkeit geht live.

## Rechte

| Schritt | Benutzer |
|---|---|
| systemd startet `pyxel.service` | root (die Bibliothek braucht direkten Hardware-Zugriff) |
| `RGBMatrix()` initialisiert die Hardware und gibt Rechte ab | → `pyxel` (`drop_priv_user`) |
| Mods laden, Szenen, Services, Webserver | `pyxel` |
| Updates installieren | root, aber in einem **eigenen** Dienst (`pyxel-update.service`) |

Der Programmcode unter `/opt/pyxel` gehört root; der User `pyxel` kann nur in `/var/lib/pyxel`
schreiben. Ein gekaperter Pyxel-Prozess kann also weder den Code ändern, der beim nächsten Start
als root läuft, noch den Updater auf ein fremdes Repo lenken (Repo und Token liegen in
root-eigenen Dateien).

## Datenablage

```
/opt/pyxel/                      (root)
├── current -> releases/<ver>    aktive Version (Symlink, atomar umgeschaltet)
├── releases/<ver>/{src,venv}    aktuelle + vorherige Version (Rollback)
├── wheels/rgbmatrix-*.whl       einmal gebaute Matrix-Bibliothek
├── vendor/rpi-rgb-led-matrix/   deren Quellcode (GPL)
└── install.state                repo, previous, deaktivierte Dienste …
/etc/pyxel/github-token          (root, 0600, nur bei privatem Repo)
/var/lib/pyxel/                  (pyxel)
├── settings.json                Einstellungen (Matrix, Port, Passwort-Hash, notify_token …)
├── scenes/<id>.json, playlist.json
├── services.json, secrets.json (0600: OAuth-Tokens)
├── assets/{fonts,images,videos}/, assets/.cache/ (konvertierte BDF-Fonts)
├── mods/<name>/, mods.json (deaktivierte Mods)
├── session.key                  Schlüssel der Login-Sessions
└── update-request, update-status.json
```

## Erweiterbarkeit

- Element- und Service-Typen sind **pydantic-Modelle** mit einem `type`-Feld und landen per
  Decorator in einer Registry. Daraus folgen JSON-(De)Serialisierung, Validierung und
  das JSON-Schema, aus dem die UI ihre Formulare baut (`GET /api/types`).
- Mods (`mods.py`) werden **vor** Szenen und Services geladen, damit deren Typen schon bekannt sind.
  Eingebaute Mods liegen in `src/pyxel/mods_builtin/`, Nutzer-Mods in `<data>/mods/`.

## Web-API

Alle Routen außer Status, Login, Setup und Webhook brauchen eine Session (HttpOnly-Cookie,
SameSite=Strict, HMAC-signiert, 30 Tage). Interaktive Doku: `http://<pi>/api/docs`.

| Bereich | Routen |
|---|---|
| Auth | `GET /api/status`, `POST /api/setup`, `/login`, `/logout`, `/password` |
| Szenen | `GET/PUT/DELETE /api/scenes/{id}`, `POST /api/scenes/{id}/pin`, `POST /api/unpin`, `GET/PUT /api/playlist`, `GET /api/templates` |
| Typen & Daten | `GET /api/types`, `GET /api/data` |
| Services | `GET /api/services`, `PUT/DELETE /api/services/{id}`, `POST …/refresh`, `POST …/oauth/{start,finish,disconnect}` |
| Benachrichtigungen | `POST /api/notify` (Session oder Token), `GET/DELETE /api/notifications` |
| Assets | `GET/POST /api/assets/{fonts,images,videos}`, `GET/DELETE /api/assets/{kind}/{name}` |
| Mods | `GET/POST /api/mods`, `POST /api/mods/{name}/{enable,disable}`, `DELETE /api/mods/{name}` |
| System | `GET/PUT /api/settings`, `POST /api/brightness`, `POST /api/restart`, `GET /api/update`, `POST /api/update/{check,apply,rollback}` |
| Vorschau | `WS /api/preview`: Binärframes `[u16 Breite][u16 Höhe][RGB…]`, max. 15 fps |

## Updater

```
UI "Update installieren" → POST /api/update/apply → Datei /var/lib/pyxel/update-request
        → pyxel-update.path (systemd) startet pyxel-update.service (root)
        → GitHub-API: neuestes Release → pyxel-X.Y.Z.tar.gz + .sha256 laden, Prüfsumme prüfen
        → sicher entpacken (keine Links, keine Pfade außerhalb) → releases/X.Y.Z/src
        → neues venv: rgbmatrix-Wheel + Pyxel installieren
        → current-Symlink atomar umschalten, alte Version als "previous" merken, ältere löschen
        → systemctl restart pyxel → Status in update-status.json (zeigt die UI an)
```

`pyxel-update.timer` startet denselben Dienst täglich; ohne Anfrage gilt `auto_update`.
Releases baut `.github/workflows/release.yml` bei einem Tag `v*` (inklusive Web-UI).
