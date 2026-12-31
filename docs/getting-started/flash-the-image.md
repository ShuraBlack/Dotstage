# Flash the SD card image

For anyone setting up a new Pi who'd rather flash a card than run commands on the Pi. At the end
the Pi boots, installs Dotstage by itself and shows the first scene on the panel.

The three newest [releases](https://github.com/ShuraBlack/Dotstage/releases/latest) come with a ready-made image,
`dotstage-<version>.img.xz` (about 500 MB). It is the official **Raspberry Pi OS Lite (64-bit)** plus
the Dotstage release, an optional `dotstage.conf` and a systemd unit for the first boot: the
installation itself happens on the Pi. If you'd rather not flash an image,
[install on Raspberry Pi OS](install-on-raspberry-pi-os.md) instead: it ends in the same place.

You need: the parts from [Hardware](hardware.md), wired up as in [Wiring](wiring.md); a microSD card
(8 GB or more); [Raspberry Pi Imager](https://www.raspberrypi.com/software/); and internet access for
the Pi on its first boot.

## Open Dotstage in Raspberry Pi Imager

Raspberry Pi Imager 2 only offers its settings (user, Wi-Fi, SSH) for images it knows. So instead of
the image itself, give Imager the small Dotstage list file and let it download the image:

1. Download [`dotstage.rpi-imager-manifest`](https://github.com/ShuraBlack/Dotstage/releases/latest/download/dotstage.rpi-imager-manifest)
   from the latest release.
2. Double-click it, or in Imager: **App Options** → **Content Repository** → **Edit** → **Use custom
   file** → pick it → **Apply & restart**. Imager forgets this when closed; open the file again next time.

The image only matters for the first installation: updates afterwards come through the web UI
(**System → Updates**) and only download the small release archive.

## Flashing and first boot

1. In Imager pick your **Raspberry Pi** model, then **Dotstage &lt;version&gt;** as the operating system,
   then the SD card. Imager downloads the image from the release and checks it.
2. In the **customisation**, set the hostname (the docs assume `dotstage`, which makes the web UI
   `http://dotstage.local`), a user, Wi-Fi and SSH. The first boot needs internet access.
3. Insert the SD card and boot. On a Pi 3 the first boot takes about **10–20 minutes**
   (packages, compiling the matrix library). The Pi then reboots and Dotstage is running.

Follow the progress via SSH: `sudo tail -f /var/log/dotstage-firstboot.log`.
If the installation fails (e.g. no network), it retries on the next boot.

Then open `http://dotstage.local` (or `http://<hostname>.local`). The **initial setup** asks for the
web UI password, offers to add Wi-Fi networks and ends on **System → Matrix hardware**, where you set
the size of your panels. Continue with [First steps](first-steps.md).

### Optional: presets in dotstage.conf

To skip those questions, edit `dotstage.conf` on the boot partition (FAT, readable on any PC) after
flashing, before the first boot:

```sh
DOTSTAGE_ROWS=64
DOTSTAGE_COLS=64
DOTSTAGE_CHAIN=1
DOTSTAGE_MAPPING=regular
DOTSTAGE_PASSWORD=mypassword
```

The password is removed from the file after the installation. All values:
[`packaging/dotstage.conf.example`](../../packaging/dotstage.conf.example) and
[Configuration](../reference/configuration.md#dotstageconf).

## The image file directly

`dotstage-<version>.img.xz` (+ `.sha256`) is attached to the release as well, e.g. for other flashing
tools. Imager 2 flashes it via *Use custom*, but then without its settings: no user, Wi-Fi or SSH, and
a headless Pi can't be reached. Use the list file above instead.

## Building your own image

Only needed for your own presets baked in, your own base image or the development state. On a Linux
PC (or WSL2 on Windows) with `git`, Node 20.19+ or 22.12+, `losetup`, `mount`, `xz`, `curl` and root rights:

```sh
git clone https://github.com/ShuraBlack/Dotstage.git && cd Dotstage
git checkout "$(git describe --tags --abbrev=0)"    # the latest release instead of the development state
cd web && npm ci && npm run build && cd ..      # the web UI must be built
sudo scripts/build-image.sh                     # downloads Raspberry Pi OS Lite
# or with your own base image and your own presets:
sudo scripts/build-image.sh --image 2026-xx-xx-raspios-trixie-arm64-lite.img.xz --conf my.conf --out dotstage.img
xz -T0 dotstage.img                                # optional compression
```

For Imager's settings, write a list file for it as well (`os_list.json` from
`https://downloads.raspberrypi.com/os_list_imagingutility_v4.json`, built on the same Lite image as
`--image`; on Windows the URL looks like `file:///C:/images/dotstage.img.xz`):

```sh
python3 scripts/imager_manifest.py manifest os_list.json 0.0.0 dotstage.img dotstage.img.xz   file:///path/to/dotstage.img.xz > dotstage.rpi-imager-manifest
```

The release images are built the same way by GitHub Actions (`.github/workflows/release.yml`), from
the release archive and the Raspberry Pi OS Lite that is current on release day.

## Why the image installs on first boot

A fully preinstalled image would have to build the packages in an ARM environment (qemu/chroot).
Installing on first boot uses the same tested installer as every other installation, pulls
current OS packages automatically and keeps the script simple.
