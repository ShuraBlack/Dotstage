# Fertiges Pi-Image erstellen

`scripts/build-image.sh` erzeugt aus dem offiziellen **Raspberry Pi OS Lite (64-Bit)** ein
SD-Karten-Image, auf dem sich Pyxel beim ersten Start selbst installiert. Das Image enthält
den Pyxel-Quellcode samt gebauter Web-UI, eine editierbare `pyxel.conf` und eine
systemd-Unit für den ersten Start.

## Bauen

Auf einem Linux-PC oder unter WSL2 (braucht `losetup`, `mount`, `xz`, `curl`, root):

```sh
cd web && npm ci && npm run build && cd ..      # Web-UI muss gebaut sein
sudo scripts/build-image.sh                     # lädt Raspberry Pi OS Lite herunter
# oder mit eigenem Basis-Image und eigenen Voreinstellungen:
sudo scripts/build-image.sh --image 2026-xx-xx-raspios-trixie-arm64-lite.img.xz --conf meine.conf --out pyxel.img
xz -T0 pyxel.img                                # optional komprimieren
```

## Flashen und erster Start

1. **Raspberry Pi Imager** → *Betriebssystem* → *Eigenes Image* → `pyxel.img(.xz)`.
2. In den **OS-Anpassungen** Hostname, Benutzer, WLAN und SSH einstellen
   (der erste Start braucht Internet).
3. Nach dem Flashen auf der Boot-Partition (FAT, an jedem PC lesbar) `pyxel.conf` anpassen:

   ```sh
   PYXEL_ROWS=32
   PYXEL_COLS=64
   PYXEL_CHAIN=2
   PYXEL_MAPPING=adafruit-hat
   PYXEL_PASSWORD=meinpasswort
   ```

   Alle Werte: [`packaging/pyxel.conf.example`](../packaging/pyxel.conf.example).
4. SD-Karte einlegen, booten. Der erste Start dauert auf einem Pi 3 etwa **10–20 Minuten**
   (Pakete, Matrix-Bibliothek kompilieren). Danach startet der Pi neu und Pyxel läuft.

Fortschritt per SSH: `sudo tail -f /var/log/pyxel-firstboot.log`.
Schlägt die Installation fehl (z. B. kein Netz), versucht sie es beim nächsten Start erneut.
Das Passwort wird nach der Installation aus `pyxel.conf` entfernt; ohne Passwort wird ein
zufälliges erzeugt und ins Log geschrieben.

## Warum nicht alles vorinstalliert?

Ein vollständig vorinstalliertes Image müsste die Pakete in einer ARM-Umgebung (qemu/chroot)
bauen. Der Weg über den ersten Start nutzt denselben, getesteten Installer wie jede andere
Installation, holt automatisch aktuelle OS-Pakete und hält das Skript einfach.
