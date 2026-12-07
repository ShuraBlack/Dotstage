# Building a ready-made Pi image

`scripts/build-image.sh` turns the official **Raspberry Pi OS Lite (64-bit)** into an SD card
image on which Dotstage installs itself on first boot. The image contains the Dotstage source code
including the built web UI, an editable `dotstage.conf`, and a systemd unit for the first boot.

## Building

On a Linux PC or under WSL2 (needs `losetup`, `mount`, `xz`, `curl`, root):

```sh
cd web && npm ci && npm run build && cd ..      # the web UI must be built
sudo scripts/build-image.sh                     # downloads Raspberry Pi OS Lite
# or with your own base image and your own presets:
sudo scripts/build-image.sh --image 2026-xx-xx-raspios-trixie-arm64-lite.img.xz --conf my.conf --out dotstage.img
xz -T0 dotstage.img                                # optional compression
```

## Flashing and first boot

1. **Raspberry Pi Imager** → *Operating System* → *Use custom* → `dotstage.img(.xz)`.
2. In the **OS customisation**, set hostname, user, Wi-Fi and SSH
   (the first boot needs internet access).
3. After flashing, edit `dotstage.conf` on the boot partition (FAT, readable on any PC):

   ```sh
   DOTSTAGE_ROWS=32
   DOTSTAGE_COLS=64
   DOTSTAGE_CHAIN=2
   DOTSTAGE_MAPPING=adafruit-hat
   DOTSTAGE_PASSWORD=mypassword
   ```

   All values: [`packaging/dotstage.conf.example`](../packaging/dotstage.conf.example).
4. Insert the SD card and boot. On a Pi 3 the first boot takes about **10–20 minutes**
   (packages, compiling the matrix library). The Pi then reboots and Dotstage is running.

Follow the progress via SSH: `sudo tail -f /var/log/dotstage-firstboot.log`.
If the installation fails (e.g. no network), it retries on the next boot.
The password is removed from `dotstage.conf` after installation; without a password a random one
is generated and written to the log.

## Why not preinstall everything?

A fully preinstalled image would have to build the packages in an ARM environment (qemu/chroot).
Installing on first boot uses the same tested installer as every other installation, pulls
current OS packages automatically and keeps the script simple.
