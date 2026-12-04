# Szenen

Eine **Szene** ist ein Baum aus Elementen und wird als JSON in `<data>/scenes/<id>.json`
gespeichert. Alle Elementtypen mit ihren Feldern stehen in der [Referenz](reference.md).

Der **Editor** in der Web-UI hat drei Bereiche: links die Ebenen, in der Mitte die
Arbeitsfläche, rechts die Eigenschaften des gewählten Elements. Die Arbeitsfläche rendert die
Szene live, auch ohne Speichern und auch wenn auf der Matrix gerade etwas anderes läuft.
Elemente lassen sich dort anklicken und **per Drag & Drop verschieben**. Tastenkürzel:
Pfeiltasten (1 px, mit Shift 5 px), Entf, Strg+Z/Y (Rückgängig/Wiederholen), Strg+D
(Duplizieren), Strg+S (Speichern). Der JSON-Modus zeigt die Szene als Text.

```json
{
  "type": "scene",
  "name": "Wetter",
  "duration": 15,
  "background": "#000000",
  "children": [
    {"type": "sky"},
    {"type": "weather_icon"},
    {"type": "label", "text": "{weather.temp:.0f}°", "x": 32, "w": 32, "h": 14, "font": "7x13", "shadow": "#000"},
    {"type": "scrolling_text", "text": "{weather.text}", "x": 32, "y": 17, "w": 32, "h": 13, "font": "5x7"}
  ]
}
```

## Die drei Ebenen

| Ebene | Beispiele | Verhalten |
|---|---|---|
| **Primitives** | `text`, `pixel`, `line`, `rect`, `circle`, `polygon`, `gradient`, `icon`, `progress`, `image`, `gif`, `slideshow`, `video`, `sky`, `weather_icon` | zeichnen direkt auf die Fläche ihres Elternelements |
| **Widgets** | `label`, `scrolling_text`, `clock`, `date`, `data_list`, `notification_list`, `now_playing` | bestehen intern aus Primitives (`build()`), gespeichert werden nur ihre eigenen Felder |
| **Gruppen** | `group`, `scene` | halten beliebige Kinder (auch Gruppen) und haben eine eigene, zwischengespeicherte Ebene |

Die Reihenfolge der Kinder ist die Zeichenreihenfolge: spätere liegen oben (im Editor ▲/▼).

## Koordinaten und Größen

- `x`, `y` sind relativ zum Elternelement; (0, 0) ist oben links. Negative Werte und Überstand
  werden abgeschnitten.
- Gruppen und Widgets haben `w`/`h`; **0 bedeutet „so groß wie das Elternelement“**. Alles außerhalb
  ihrer Fläche wird abgeschnitten, ein Lauftext bleibt also in seinem Kasten.
- `circle` nutzt (x, y) als Mittelpunkt, wie `DrawCircle` der Bibliothek.
- Die Szene ist so groß wie die gesamte Matrix (Panelgröße × Kette × parallel bzw. nach Pixel-Mapper).

## Update- und Render-Frequenz

Jedes Element hat zwei Frequenzen:

| Feld | Bedeutung |
|---|---|
| `update_hz` | Wie oft `update()` läuft, also Daten lesen, Positionen bewegen, Uhrzeit holen. **0** = nur einmal beim Start der Szene. |
| `render_hz` | Höchstens so oft wird eine Änderung neu gezeichnet. **0** = jedes Mal, wenn sich etwas geändert hat. |

Gezeichnet wird nur, was sich geändert hat: Jede Gruppe speichert ihr fertiges Bild und zeichnet
nur neu, wenn ein Kind eine Änderung meldet. An die Matrix geht nur ein neues Bild, wenn sich etwas
geändert hat. Beispiele:

- Uhr mit `%H:%M`: `update_hz` 1, ändert sich aber nur einmal pro Minute → ein Neuzeichnen pro Minute.
- Lauftext: `update_hz` 30 für flüssige Bewegung.
- Ein Logo: `update_hz` 0 → wird genau einmal gezeichnet.
- Eine Gruppe mit vielen bewegten Teilen auf `render_hz` 10 begrenzen, um CPU zu sparen.

Die Gesamt-Bildrate der Engine ist `fps` in den Einstellungen (Standard 60).

## Platzhalter

Texte (und Farben) können Werte aus dem Datenspeicher enthalten:

| Schreibweise | Ergebnis |
|---|---|
| `{weather.temp}` | `21.36` |
| `{weather.temp:.0f}°C` | `21°C` (Python-Formatangabe nach dem Doppelpunkt) |
| `{system.load:.1f}` | `0.4` |
| `{unbekannt}` | `--` |

Die verfügbaren Werte zeigt die Seite **Services** (Klick auf einen Wert kopiert den Platzhalter).
Wichtig: Ein Text wertet Platzhalter nur bei `update()` neu aus. Damit sich der Text bei neuen Daten
ändert, muss `update_hz` größer als 0 sein (z. B. 1).

Farben mit Platzhaltern (`"outline": "{notify.last_color}"`) funktionieren genauso; ungültige
Farben werden magenta angezeigt.

## Fonts

| Name | Bedeutung |
|---|---|
| *(leer)* | Standard: `6x10` |
| `4x6`, `5x7`, `6x10`, `7x13`, `9x18` | mitgelieferte BDF-Bitmapfonts (gemeinfrei) |
| `name` | eigene BDF-Datei aus *Assets → Fonts* (auf dem Pi zusätzlich alle Fonts der Bibliothek) |
| `name:12` | TrueType/OpenType-Datei in 12 px |

BDF-Fonts sehen auf LEDs am besten aus. TrueType wird ohne Kantenglättung gezeichnet.
Bitmapfonts unterstützen Latin-1 (ä, ö, ü, ß, ° …).

## Gestaltung

| Mittel | So geht's |
|---|---|
| **Große Schrift** | `scale` 2–4 bei `text`, `label`, `clock`, `date`, `scrolling_text`. Vergrößert wird mit EPX/Scale2x, Diagonalen bleiben rund statt treppig. `5x7` × 2 ergibt eine kräftige Uhr für 64×32, `6x10` × 2 eine für 64×64. |
| **Farbverlauf im Text** | `color2`: Verlauf von `color` oben nach `color2` unten. |
| **Verlauf** | `gradient` mit 1–6 `colors`, `vertical`/`horizontal`/`diagonal`. Farben mit Alpha (`#000000b0` → `#00000000`) dunkeln Fotos hinter Text ab. |
| **Icons** | `icon`: kleine Pixel-Icons (`bell`, `music`, `calendar`, `clock`, `home`, `mail`, `heart`, `thermo`, `drop`, `wind`, `sun`, `moon`, `cloud`, `up`, `down`, `play`, `pause`, `dot`), einfarbig oder mit `color2`. |
| **Balken** | `progress`: `value` ist ein Platzhalter (`{system.load}`) oder ein Zeitformat (`%S` = Sekunden), dazu `min`/`max`. |
| **Uhr** | `blink` lässt den Doppelpunkt blinken (dann `update_hz` 2). `%a %A %b %B` sind mit `lang: "de"` deutsch, unabhängig von der Systemsprache. |
| **Lauftext** | bleibt zentriert stehen, wenn er in den Kasten passt (`always` erzwingt Laufen). |
| **Listen** | `data_list` und `notification_list` zeichnen eine farbige Markierung, den Vorspann (Zeit) in eigener Farbe und Schrift; `stacked` setzt ihn über den Text. |

## Bilder, GIFs, Diashow, Video

- Hochladen unter **Assets**. Im Editor wird das Asset per Dateiname ohne Endung gewählt.
- `fit`: `none` (Originalgröße), `stretch`, `cover` (füllt, schneidet ab), `contain` (passt ein, Ränder transparent).
  Verkleinerte Fotos werden geglättet, vergrößerte Pixel-Art bleibt scharf.
- `gif` spielt animierte GIF/WebP mit dem Timing aus der Datei.
- `slideshow` blendet Bilder über (`interval`, `fade`); leere Liste = alle Bilder.
- `video` braucht ffmpeg und dekodiert direkt in Matrixgröße. Auf dem Pi 3 kleine Videos (≤ 480p) nutzen.
  Ist die Szene nicht sichtbar, wird ffmpeg beendet.
- Text auf Bildern: `shadow` (z. B. `#000000`) setzt einen 1-px-Schatten.

## Playlist, Festhalten, Overlays

- **Playlist** (eigene Seite): Szenen der Reihe nach, jeweils mit eigener oder überschriebener Dauer.
  Leere Playlist = alle Szenen alphabetisch.
- **Festhalten:** In der Übersicht oder mit „Speichern & anzeigen“ läuft eine Szene dauerhaft, bis
  wieder „Playlist“ gewählt wird.
- **Overlays** haben Vorrang für eine bestimmte Zeit, z. B. Benachrichtigungen. Danach geht es mit
  der Playlist weiter. Das Aussehen der Benachrichtigung ist eine normale Szene mit der ID
  `notification` (siehe [Services](services.md#benachrichtigungen)).

## Vorlagen

„Neue Szene“ bietet Vorlagen an: eingebaute (`pyxel/…`) und welche aus Mods (`spotify/…`,
`google_calendar/…`). Eine Vorlage ist eine Kopie, die danach frei bearbeitet werden kann.
Die meisten Vorlagen gibt es für 64×32 und 64×64 (`name@64x64.json`); angeboten wird die Variante,
die zur Matrix passt. Bild-, GIF-, Video- und Spotify-Szenen passen sich selbst an.

![Vorlagen](img/pyxel_weather.png)
