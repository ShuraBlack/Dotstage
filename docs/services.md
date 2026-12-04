# Services & Daten

Services holen Daten im Hintergrund und legen sie im **Datenspeicher** ab, als flache Schlüssel
`<service-id>.<feld>`, z. B. `weather.temp`. Szenen lesen sie über [Platzhalter](scenes.md#platzhalter).

- Anlegen unter **Services**: Typ wählen, ID vergeben (wird zum Präfix), Felder ausfüllen.
- `interval`: Sekunden zwischen zwei Abrufen. „Jetzt abrufen“ holt sofort.
- Fehler stehen am Service (`<id>._error`). Die Anzeige läuft weiter, mit den letzten Werten.
- Konfiguration: `<data>/services.json`. Geheime Felder (Passwörter, Client-Secrets) zeigt die UI
  nur maskiert an.

## Eingebaute Services

### `system`
`hostname`, `ip`, `cpu_temp` (°C), `load`, `uptime_h`, `time`.

### `weather`
Aktuelles Wetter von [open-meteo.com](https://open-meteo.com) (kostenlos, kein API-Key).
Felder: `latitude`, `longitude`. Werte: `temp`, `feels_like`, `humidity`, `wind`, `code`
(WMO-Code), `text`, `is_day`, `today_min`, `today_max`, `sunrise`, `sunset` (HH:MM),
`sunrise_h`, `sunset_h`. Die Elemente `sky` und `weather_icon` lesen diese Werte (Feld `service`).

### `http_json`
Beliebige JSON-API. `url`, optionale `headers` und `fields`: Name → Pfad im JSON.

```json
{"type": "http_json", "id": "btc", "url": "https://api.coinbase.com/v2/prices/BTC-EUR/spot",
 "fields": {"price": "data.amount"}, "interval": 120}
```

ergibt `{btc.price}`. Listen-Indizes sind möglich: `items.0.name`.

## Benachrichtigungen

Benachrichtigungen erscheinen als Overlay (Standard 10 s) und in der Liste
(`notification_list`, Dashboard-Vorlage). Senden lässt sich so:

- **Übersicht** in der UI (Formular)
- **Webhook** mit dem `notify_token` aus den Einstellungen:

```sh
curl -X POST http://pyxel.local/api/notify \
  -H "Authorization: Bearer <notify_token>" -H "Content-Type: application/json" \
  -d '{"title": "Haustür", "text": "Es hat geklingelt", "color": "#ff4444", "duration": 10}'
```

`duration` 0 = nur in die Liste, kein Overlay. Der Token geht auch als `?token=…`.

**Home Assistant** (`configuration.yaml`):

```yaml
rest_command:
  pyxel_notify:
    url: "http://pyxel.local/api/notify"
    method: POST
    headers:
      Authorization: "Bearer <notify_token>"
    content_type: "application/json"
    payload: '{"title": "{{ title }}", "text": "{{ text }}", "color": "#ffaa00"}'
```

- Aus einem **Mod**: `api.notify("Titel", "Text")`.

Daten: `notify.count`, `notify.last_title`, `notify.last_text`, `notify.last_color`,
`notify.last_time`, `notify._list`. **Eigenes Overlay:** eine Szene mit der ID `notification`
anlegen; sie wird dann statt des eingebauten Overlays gezeigt.

## Dienste mit Anmeldung (OAuth)

Spotify und Google erlauben als Weiterleitungsadresse nur HTTPS oder `http://127.0.0.1`, die der
Pi nicht empfangen kann. Pyxel nutzt deshalb den Weg **„Adresse einfügen“**:

1. Service anlegen, Client-ID (und ggf. Secret) eintragen, speichern.
2. **Verbinden** öffnet die Anmeldeseite des Anbieters in einem neuen Tab.
3. Nach dem Anmelden landet der Browser auf `http://127.0.0.1:8888/callback?code=…`.
   Die Seite lädt nicht, **das ist so gewollt**.
4. Die komplette Adresse aus der Adresszeile in Pyxel einfügen → **Abschließen**.

Tokens liegen in `<data>/secrets.json` (nur für den User `pyxel` lesbar) und werden automatisch
erneuert.

### Spotify

1. [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → *Create app*,
   API: *Web API*, Redirect URI exakt `http://127.0.0.1:8888/callback`.
2. Service `spotify` mit ID `spotify` anlegen, Client-ID eintragen, verbinden.
3. Szene aus Vorlage `spotify/now-playing`.

Werte: `title`, `artist`, `album`, `is_playing`, `progress_ms`, `duration_ms`, `track_id`.
Das Cover steht als Bild `spotify_cover` bereit; es liegt nur im RAM, damit die SD-Karte nicht
ständig beschrieben wird.

### Google Kalender

1. [console.cloud.google.com](https://console.cloud.google.com): Projekt anlegen,
   *Google Calendar API* aktivieren.
2. *OAuth-Zustimmungsbildschirm*: Typ „Extern“, sich selbst als Testnutzer eintragen.
   Im Status „Testing“ läuft die Anmeldung nach 7 Tagen ab. Wer das nicht will, veröffentlicht
   die App (für den Eigengebrauch ohne Prüfung möglich).
3. *Anmeldedaten → OAuth-Client-ID → Desktop-App*. Client-ID und Client-Secret notieren.
4. Service `google_calendar` mit ID `calendar` anlegen, beide Werte eintragen, verbinden.
5. Szene aus Vorlage `google_calendar/agenda`.

Werte: `next_title`, `next_when` („Heute 14:30“, „Morgen“, „Fr 11.12.“), `count`,
`_events` (Liste für `data_list`). Andere Kalender: Feld `calendar_id`.
