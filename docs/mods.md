# Mods schreiben

Ein Mod erweitert Pyxel um **Elemente** (für Szenen), **Services** (Datenquellen, auch mit
OAuth-Anmeldung), **Szenen-Vorlagen** und **Assets**. Die eingebauten Typen nutzen dieselbe API.
Spotify und Google Kalender sind selbst Mods (`src/pyxel/mods_builtin/`).

Der schnellste Einstieg ist eine Kopie von [`examples/mods/hello`](../examples/mods/hello):
ein hüpfender Text und ein Würfel-Service.

## Aufbau

```
mein_mod/
├── mod.json            # Pflicht
├── __init__.py         # Pflicht: def setup(api)
├── templates/*.json    # optional: Szenen-Vorlagen ("mein_mod/<datei>")
└── assets/
    ├── fonts/*.bdf     # optional: Fonts, im Editor per Name nutzbar
    └── images/*.png    # optional: Bilder
```

```json
{"name": "mein_mod", "version": "1.0.0", "description": "Was er tut", "min_pyxel": "0.1.0"}
```

`name`: Buchstaben, Ziffern, `-`, `_`. `min_pyxel`: ältere Pyxel-Versionen laden den Mod nicht.

## Entwickeln ohne Hardware

```sh
python -m pyxel --data data run --backend preview --mods pfad/zu/mein_mod
```

Die Live-Vorschau im Browser zeigt das Ergebnis. Mods werden beim Start geladen: nach Änderungen
neu starten. Ein Fehler in `setup()` stoppt Pyxel nicht, er steht unter **Mods**. Auch Fehler in
`update()`/`draw()` landen nur im Log, die Anzeige läuft weiter.

## `setup(api)`

```python
def setup(api):
    @api.register_node("mein_element")
    class MeinElement(api.Widget): ...

    @api.register_service("meine_quelle")
    class MeineQuelle(api.Service): ...
```

| `api.` | Zweck |
|---|---|
| `register_node(name)` | Decorator: Element-Typ registrieren (Name = `"type"` im JSON) |
| `register_service(name)` | Decorator: Service-Typ registrieren |
| `Node`, `Widget`, `Group`, `Service`, `Context` | Basisklassen |
| `get_json(url, headers)`, `get_bytes(...)`, `post_form(url, data)` | async HTTP-Helfer (Timeout, Größenlimit) |
| `bind(text, data)` | Platzhalter `{key:fmt}` auflösen |
| `data` | Datenspeicher (dict, Schlüssel `"weather.temp"`) |
| `assets` | `assets.image(name)`, `assets.font(name)`, `assets.put_memory(name, PIL.Image)` |
| `scenes` | Szenenverwaltung: `scenes.pin("id")`, `scenes.pin(None)`, `scenes.scenes` |
| `show_overlay(scene_dict_oder_id, sekunden)` | Szene mit Vorrang anzeigen |
| `notify(titel, text, color, duration)` | Benachrichtigung (Liste + Overlay) |
| `add_template(name, scene_dict)` | Vorlage aus Code (zusätzlich zu `templates/`) |
| `log`, `mod_dir`, `name` | Logger, Ordner und Name des Mods |

Den `api`-Parameter in einer Variable behalten, wenn er später gebraucht wird (z. B. in `fetch()`):
die Klassen in `setup()` sehen ihn ohnehin über die Closure.

## Elemente

Felder sind **pydantic-Felder**. Daraus entstehen automatisch Speicherung und das Formular im Editor:

| Annotation | Editor |
|---|---|
| `str`, `int`, `float`, `bool` | Text-, Zahlen-, Checkbox-Feld |
| `Literal["a", "b"]` | Auswahlliste |
| `X \| None` | optional („Standard“) |
| Name endet auf `color`, `fill`, `outline`, `background`, `border` | Farbwähler |
| Name `font` / `asset` | Vorschläge aus Fonts / Bildern |
| `SecretStr` | Passwortfeld, wird nie an die UI zurückgegeben |
| `Field(10, ge=0, description="…")` | Grenzen werden geprüft, Beschreibung als Tooltip |

Interner Zustand gehört in `PrivateAttr` (wird nicht gespeichert).

### Widget (aus Primitives zusammengesetzt) – empfohlen

```python
from pydantic import Field, PrivateAttr
from pyxel.nodes.primitives import Rect, Text

def setup(api):
    @api.register_node("progress_bar")
    class ProgressBar(api.Widget):
        """Balken für einen Wert 0..100 aus dem Datenspeicher."""

        key: str = "system.load"
        color: str = "#33dd66"
        update_hz: float = Field(2, ge=0)

        _width: int = PrivateAttr(0)

        def build(self, ctx, size):          # bei jeder Feldänderung neu
            self._width = size[0]
            return [Rect(w=size[0], h=size[1], outline="#444444", fill=None),
                    Rect(w=1, h=size[1], fill=self.color, outline=None, width=0)]

        def update(self, now, ctx):          # update_hz-mal pro Sekunde
            value = float(ctx.data.get(self.key) or 0)
            width = max(1, int(self._width * min(value, 100) / 100))
            bar = self._parts[1]
            if bar.w != width:
                bar.w = width                # Änderung markiert automatisch "neu zeichnen"
```

`build(ctx, size)` bekommt die Größe des Widgets (`w`/`h` bzw. Elternelement). Teile in
`self._parts` lassen sich in `update()` verändern; jede Zuweisung an ein Feld löst das Neuzeichnen aus.

### Eigenes Primitive (direkt zeichnen)

```python
    @api.register_node("dot_grid")
    class DotGrid(api.Node):
        step: int = 4
        color: str = "#222222"

        def draw(self, img, draw, ctx):      # img: RGBA-Ebene des Elternelements, draw: ImageDraw
            for x in range(self.x, img.width, self.step):
                for y in range(self.y, img.height, self.step):
                    draw.point((x, y), fill=self.color)
```

Für Animationen in `update()` einen Zustand ändern und `self.mark_dirty()` aufrufen; `draw()`
wird dann beim nächsten erlaubten Render-Zeitpunkt aufgerufen.

**Regeln für Elemente** (sie laufen im Render-Thread):
- In `update()`/`draw()` nichts Blockierendes: kein Netzwerk, keine großen Dateien. Dafür gibt es Services.
- Nur lesen aus `ctx.data`; schreiben tun Services.
- `ctx.font(name)`, `ctx.image(name)`, `ctx.frames(name)` sind gecacht und günstig.

## Services

```python
from pydantic import Field

def setup(api):
    @api.register_service("bahn")
    class Bahn(api.Service):
        """Nächste Abfahrten."""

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

- Rückgabe-Schlüssel werden zu `<id>.<schlüssel>`, also `{bahn.next}`. Schlüssel mit `_` sind
  für Listen und Interna gedacht (in der UI ausgeblendet, z. B. für `data_list`).
- `fetch()` läuft in der asyncio-Schleife des Webservers: **nie blockieren**. HTTP über die
  `api`-Helfer; Rechenarbeit oder blockierende Bibliotheken über `await asyncio.to_thread(...)`.
- Eine Exception wird als Fehler am Service angezeigt; der nächste Versuch kommt nach `interval`.
- Services haben über `api` vollen Zugriff, z. B. als **Eingabe-Mods**:

```python
    @api.register_service("nachtmodus")
    class Nachtmodus(api.Service):
        """Zeigt nachts die Szene 'nacht'."""
        interval: float = 60

        async def fetch(self):
            import time
            night = not 6 <= time.localtime().tm_hour < 22
            api.scenes.pin("nacht" if night and "nacht" in api.scenes.scenes else None)
            return {"active": night}
```

### Mit Anmeldung (OAuth2 + PKCE)

```python
from typing import ClassVar
from pydantic import SecretStr
from pyxel.auth_oauth import OAuth2PKCE, access_token

    @api.register_service("mein_dienst")
    class MeinDienst(api.Service):
        oauth: ClassVar = OAuth2PKCE(
            auth_url="https://example.com/oauth/authorize",
            token_url="https://example.com/oauth/token",
            scopes=("read",),
            redirect_uri="http://127.0.0.1:8888/callback",        # beim Anbieter eintragen
            extra_params=(("access_type", "offline"),),            # falls der Anbieter das braucht
        )
        client_id: str = ""
        client_secret: SecretStr = SecretStr("")                   # nur wenn der Anbieter eins verlangt

        async def fetch(self):
            token = await access_token(self)                      # erneuert abgelaufene Tokens selbst
            return await api.get_json("https://example.com/api/me", {"Authorization": f"Bearer {token}"})
```

Die UI zeigt dann **Verbinden** und den Ablauf mit dem Einfügen der Adresse (siehe [Services](services.md#dienste-mit-anmeldung-oauth)).
Vollständige Beispiele: `src/pyxel/mods_builtin/spotify` und `google_calendar`.

## Vorlagen und Assets

- `templates/*.json`: normale Szenen-JSONs. Sie erscheinen als `mein_mod/<dateiname>` unter „Neue Szene“.
  Eine Datei `<name>@64x64.json` ist die Variante derselben Vorlage für eine 64×64-Matrix; die UI
  wählt automatisch die Variante, die zur Matrixgröße passt, sonst die Datei ohne Größe.
- `assets/fonts`, `assets/images`: per Name nutzbar, als ob sie hochgeladen wären (nur lesend).
- Bilder zur Laufzeit (z. B. Cover) ohne Schreibzugriffe auf die SD-Karte:
  `api.assets.put_memory("mein_bild", pil_image)` → im Editor als Asset `mein_bild`.

## Packen und installieren

```sh
cd examples/mods && zip -r hello.zip hello        # mod.json im Wurzelverzeichnis oder in genau einem Ordner
```

**Mods → Mod installieren** lädt das ZIP hoch, danach **Einstellungen → Neu starten**.
Mods lassen sich dort auch deaktivieren und löschen (eingebaute nur deaktivieren).

> **Sicherheit:** Mods sind Python-Code und laufen mit den Rechten des Users `pyxel`.
> Nur Mods aus vertrauenswürdigen Quellen installieren.

## Was sonst als Mod geht

Übergänge zwischen Szenen sind noch nicht als Erweiterungspunkt vorhanden. Gut als Mod umsetzbar:
Effekt-Generatoren (Plasma, Feuer, Game of Life), MQTT/Home-Assistant-Anbindung, GPIO-Taster zum
Szenenwechsel (als Service, z. B. mit `gpiozero`, dann in den venv installieren),
Börsen-/Krypto-Ticker, ÖPNV-Abfahrten.
