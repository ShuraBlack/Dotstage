# Installation

## Voraussetzungen

| | |
|---|---|
| Raspberry Pi | 3, 3+, Zero 2 W, 4, 5 (Pi 5 nutzt das RP1-Backend der Bibliothek, gilt dort noch als neu) |
| Betriebssystem | **Raspberry Pi OS Lite, 64-Bit** (Bookworm oder Trixie). 32-Bit wird nicht unterstützt. |
| Matrix | HUB75-Panels (direkt adressiert, ABC-Shift-Register, FM6126A/FM6127). Verkettet und parallel möglich. |
| Verbindung | Adafruit RGB Matrix HAT/Bonnet, ein passives/aktives Adapterboard oder direkte Verkabelung |
| Netzteil | Panels ziehen bei Weiß mehrere Ampere: eigenes 5-V-Netzteil für die Panels |

Verkabelung und Adapterboards beschreibt die Bibliothek ausführlich:
[wiring.md](https://github.com/hzeller/rpi-rgb-led-matrix/blob/master/wiring.md).

## Installer

```sh
curl -sSL https://raw.githubusercontent.com/ShuraBlack/Pyxel/main/scripts/install.sh | sudo bash
```

oder aus einem Git-Checkout auf dem Pi: `sudo ./scripts/install.sh --local`.

Der Installer kann beliebig oft laufen (Update, Neukonfiguration) und macht:

1. Prüfungen: root, Pi-Modell, 64-Bit, OS-Version, Boot-Pfad (`/boot/firmware` oder `/boot`).
2. Pakete: `git curl python3-venv python3-dev build-essential cmake whiptail`, optional `ffmpeg` (Video).
3. System-User `pyxel`, Verzeichnisse (siehe [Architektur](architecture.md#datenablage)).
4. Baut rpi-rgb-led-matrix an einem **festen Commit** einmalig als Python-Wheel
   (Pi 3: einige Minuten). Der Quellcode bleibt unter `/opt/pyxel/vendor/` (GPL).
5. Installiert Pyxel: neuestes GitHub-Release oder mit `--local` den aktuellen Checkout.
6. Fragt die Matrix-Grunddaten und das Admin-Passwort ab.
7. OS-Optimierungen (Auswahlliste, siehe unten).
8. Optional: systemd-Service, Updater-Units und Update-Modus.

### Optionen

| Option | Wirkung |
|---|---|
| `--local` | Aus dem Checkout installieren, in dem das Skript liegt |
| `--branch NAME` | Stand eines Branches installieren (ohne fertig gebaute Web-UI) |
| `--repo OWNER/NAME` | anderes GitHub-Repo (Standard: `ShuraBlack/Pyxel`) |
| `--yes` | ohne Rückfragen, Standardwerte bzw. Werte aus `pyxel.conf` |
| `--skip-os` | Betriebssystem nicht anfassen |
| `--reconfigure` | Matrix-Fragen erneut stellen |
| `--uninstall` | alles entfernen und OS-Änderungen rückgängig machen |

Für unbeaufsichtigte Installationen liest der Installer `PYXEL_*`-Variablen aus der Umgebung oder
aus `/boot/firmware/pyxel.conf` (Vorlage: [`packaging/pyxel.conf.example`](../packaging/pyxel.conf.example)).

**Privates Repo:** Solange das GitHub-Repo privat ist, braucht der Installer einen Token
(Fine-grained, Leserecht auf *Contents*): `export GITHUB_TOKEN=...` oder er fragt danach.
Er wird nur root-lesbar in `/etc/pyxel/github-token` gespeichert, der Updater nutzt ihn ebenfalls.

**Web-UI bei `--local`:** Die Oberfläche wird nicht im Repo gespeichert. Entweder ein Release
installieren oder vorher am PC `cd web && npm ci && npm run build` ausführen und
`src/pyxel/web/dist` mit auf den Pi kopieren.

## OS-Optimierungen

Vor Änderungen werden `config.txt` und `cmdline.txt` gesichert (`*.pyxel-orig`). Alle Änderungen
sind markiert und werden von `--uninstall` zurückgenommen.

| Option | Was | Warum |
|---|---|---|
| *(immer)* Sound aus | `dtparam=audio=off`, `blacklist snd_bcm2835` | Onboard-Sound nutzt dieselbe Hardware (PWM); die Bibliothek startet sonst nicht |
| `onewire` | `dtoverlay=w1-gpio` auskommentieren | 1-Wire belegt einen GPIO, den die Matrix braucht |
| `isolcpus` | `isolcpus=domain,managed_irq,3 nohz_full=3 rcu_nocbs=3 irqaffinity=0,1,2` | Kern 3 gehört allein dem Refresh-Thread → kein Flackern durch andere Prozesse |
| `governor` | CPU-Governor `performance` (systemd-Oneshot) | gleichmäßiger Takt, stabilere Bildwiederholrate |
| `bluetooth` | `dtoverlay=disable-bt`, Dienste aus | spart CPU und Interrupts |
| `services` | `triggerhappy ModemManager cups …` deaktivieren | weniger Hintergrundlast |
| `port80` | `net.ipv4.ip_unprivileged_port_start=80` | die UI läuft nach dem Rechte-Abgeben auf Port 80; sonst Port 8080 |
| `ntp` *(aus)* | Zeitsynchronisierung abschalten | weniger Flackern, aber Uhren laufen davon. Nur für reine Grafik-Anzeigen |

Nach Änderungen ist ein **Neustart nötig**; der Installer fragt danach.

## Betrieb

```sh
sudo systemctl status pyxel          # läuft es?
sudo journalctl -u pyxel -f          # Log live
sudo systemctl restart pyxel
/opt/pyxel/current/venv/bin/python -m pyxel --data /var/lib/pyxel config               # Einstellungen ansehen
sudo /opt/pyxel/current/venv/bin/python -m pyxel --data /var/lib/pyxel config matrix.rows=16
sudo /opt/pyxel/current/venv/bin/python -m pyxel --data /var/lib/pyxel set-password    # Passwort vergessen
```

Nach `config`/`set-password` als root: `sudo chown -R pyxel: /var/lib/pyxel`.

## Updates

- **Einstellungen → Updates** in der UI: suchen, installieren, auf die vorherige Version zurück.
- `auto_update` (Einstellungen): `off`, `check` (nur anzeigen, Standard), `install` (täglich automatisch).
- Ablauf: Release-Archiv laden → SHA-256 prüfen → neues venv → Symlink umschalten → Neustart.
  Die vorherige Version bleibt für den Rollback erhalten. Details: [Architektur](architecture.md#updater).
- Manuell: `sudo /opt/pyxel/current/venv/bin/python -m pyxel --data /var/lib/pyxel update check|apply|rollback`.

## Deinstallation

```sh
sudo ./scripts/install.sh --uninstall     # fragt, ob auch Szenen/Assets gelöscht werden sollen
```

## Fehlersuche

| Problem | Lösung |
|---|---|
| Flackern, Geisterpixel | `matrix.gpio_slowdown` erhöhen (Pi 3: 1–2, Pi 4: 2–4); `isolcpus` aktivieren |
| Farben vertauscht | `matrix.led_rgb_sequence` z. B. `RBG` oder `GBR` |
| Nur jede zweite Zeile / falsche Bereiche | `matrix.multiplexing`, `matrix.row_address_type`, `matrix.panel_type` (`FM6126A`) testen |
| Verkettete Panels falsch angeordnet | `matrix.pixel_mapper_config`, z. B. `U-mapper`, `Rotate:180` |
| `snd_bcm2835` geladen / Start bricht ab | Neustart nach der Installation fehlt |
| UI nicht erreichbar | `journalctl -u pyxel`; ohne `port80`-Option läuft sie auf Port 8080 |
| Updater meldet Fehler | Status in der UI, `journalctl -u pyxel-update`; privates Repo → Token prüfen |

Die Matrix-Optionen entsprechen den `--led-*`-Optionen der Bibliothek; deren
[README](https://github.com/hzeller/rpi-rgb-led-matrix#changing-parameters-via-command-line-flags)
erklärt sie im Detail. Hardware-Einstellungen gelten erst nach einem Neustart von Pyxel.
