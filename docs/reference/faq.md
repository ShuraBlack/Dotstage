# FAQ

For anyone deciding whether Dotstage fits, or wondering about something the other pages don't
answer directly.

**Do I need to know how to program?**
No. Scenes are made from templates and changed in the browser editor; data sources are set up with
forms. Python only comes in if you want to [write a mod](../extending/mods.md).

**Which Raspberry Pi and which panel do I need?**
A Raspberry Pi 3, Zero 2 W, 4 or 5 with a 64-bit Raspberry Pi OS Lite, a HUB75 panel and an adapter
board or HAT. Only one combination has been tested so far; see [Hardware](../getting-started/hardware.md).

**Does it work on a Pi Zero W, a Pi 2 or with 32-bit Raspberry Pi OS?**
No. Dotstage needs a 64-bit OS, which rules out the original Zero/Zero W, the Pi 1 and most Pi 2 boards.

**Does it run on an ESP32 or another microcontroller?**
No, it is Linux software for the Raspberry Pi. It runs on any PC as a [preview](../getting-started/try-on-your-pc.md),
but driving a panel needs a Pi. For how it compares with ESP32 builds, see
[Home Assistant](../integrations/home-assistant.md#dotstage-or-an-esp32-build).

**Is there an SD card image to download?**
Yes: each of the three newest [releases](https://github.com/ShuraBlack/Dotstage/releases/latest) has a
`dotstage-<version>.img.xz`, see [Flash the SD card image](../getting-started/flash-the-image.md). Or run
the [installer](../getting-started/install-on-raspberry-pi-os.md) on Raspberry Pi OS. Either way the Pi
installs Dotstage itself on its first boot.

**Can I try it before buying hardware?**
Yes: [Try it on your PC](../getting-started/try-on-your-pc.md). The preview shows exactly what the panel would show.

**Does it need the internet?**
For installing and updating, yes. After that, scenes keep running without it. Data sources that fetch
from the internet (weather, calendars, transit …) keep their last values until the connection is back.
Clocks take their time from the network, so after a power cut without network most Pis (which have no
clock battery) show the wrong time until they can sync.

**Which data does Dotstage send where?**
Each data source contacts its own provider (listed in [Data sources](../integrations/data-sources.md)
and the [credits](../../README.md#credits-and-data-sources)), and the updater asks GitHub for new releases.
The address search in the location settings runs in your browser and asks OpenStreetMap. Dotstage has no
analytics or telemetry.

**Can I control it from outside my home?**
The web interface is meant for your home network. Use a VPN such as WireGuard or Tailscale rather than
forwarding a port; see [Security](../../SECURITY.md).

**Can several people use the web interface?**
Yes, from any number of devices, but there is one admin password and no separate accounts.

**Which languages are supported?**
English and German, both for the web interface and for text on the matrix (day names, weather
conditions, template texts). See [Languages](../using/scenes.md#languages).

**How do I make the display turn off at night?**
**System → Schedule** with a window at 0 % brightness. See [Brightness schedule](../using/playlist.md#brightness-schedule).

**Will an update break my scenes?**
Updates keep everything in `/var/lib/dotstage`, and the previous version stays installed for a rollback
under **System → Updates**. From 1.0 on, updates within 1.x keep your
scenes, settings and mods working. See [What stays compatible](../using/updates-and-maintenance.md#what-stays-compatible-in-1x).

**Can I use my own fonts, images and videos?**
Yes: upload them under **Assets**. BDF bitmap fonts look best on LEDs; TrueType works too. Video needs
`ffmpeg`, which the installer offers. See [Fonts](../using/scenes.md#fonts) and
[Images, GIFs, slideshow, video](../using/scenes.md#images-gifs-slideshow-video).
