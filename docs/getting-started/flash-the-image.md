# Flash the SD card image

For anyone setting up a new Pi who'd rather flash a card than run commands on the Pi. At the end
the Pi boots, installs Dotstage by itself and shows the first scene on the panel.

**There is no ready-made image to download.** You build it once on a Linux PC (or under WSL2 on
Windows) with `scripts/build-image.sh`. It takes the official **Raspberry Pi OS Lite (64-bit)** and adds
the Dotstage source code including the built web UI, an editable `dotstage.conf`, and a systemd unit
for the first boot. The installation itself happens on the Pi. If you'd rather not build an image,
[install on Raspberry Pi OS](install-on-raspberry-pi-os.md) instead: it ends in the same place.

You need: the parts from [Hardware](hardware.md), wired up as in [Wiring](wiring.md); a Linux PC or
WSL2 with `git`, Node 20 or newer, `losetup`, `mount`, `xz`, `curl` and root rights; and internet
access for the Pi on its first boot.

## Building

```sh
git clone https://github.com/ShuraBlack/Dotstage.git && cd Dotstage
git checkout "$(git describe --tags --abbrev=0)"    # the latest release instead of the development state
cd web && npm ci && npm run build && cd ..      # the web UI must be built
sudo scripts/build-image.sh                     # downloads Raspberry Pi OS Lite
# or with your own base image and your own presets:
sudo scripts/build-image.sh --image 2026-xx-xx-raspios-trixie-arm64-lite.img.xz --conf my.conf --out dotstage.img
xz -T0 dotstage.img                                # optional compression
```

## Flashing and first boot

1. **Raspberry Pi Imager** → *Operating System* → *Use custom* → `dotstage.img(.xz)`.
2. In the **OS customisation**, set the hostname (the docs assume `dotstage`, which makes the web UI
   `http://dotstage.local`), a user, Wi-Fi and SSH. The first boot needs internet access.
3. After flashing, edit `dotstage.conf` on the boot partition (FAT, readable on any PC):

   ```sh
   DOTSTAGE_ROWS=64
   DOTSTAGE_COLS=64
   DOTSTAGE_CHAIN=1
   DOTSTAGE_MAPPING=regular
   DOTSTAGE_PASSWORD=mypassword
   ```

   All values: [`packaging/dotstage.conf.example`](../../packaging/dotstage.conf.example) and
   [Configuration](../reference/configuration.md#dotstageconf).
4. Insert the SD card and boot. On a Pi 3 the first boot takes about **10–20 minutes**
   (packages, compiling the matrix library). The Pi then reboots and Dotstage is running.

Follow the progress via SSH: `sudo tail -f /var/log/dotstage-firstboot.log`.
If the installation fails (e.g. no network), it retries on the next boot.
The password is removed from `dotstage.conf` after installation; without a password a random one
is generated and written to the log.

When the matrix shows the first scene, open `http://dotstage.local` (or `http://<hostname>.local`) and
continue with [First steps](first-steps.md).

## Why the image installs on first boot

A fully preinstalled image would have to build the packages in an ARM environment (qemu/chroot).
Installing on first boot uses the same tested installer as every other installation, pulls
current OS packages automatically and keeps the script simple.
