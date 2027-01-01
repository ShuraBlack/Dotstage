<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/dotstage-wordmark.png">
    <img src="docs/brand/dotstage-wordmark-dark.png" alt="Dotstage" width="480">
  </picture>
</p>

<p align="center"><b>Dotstage turns a Raspberry Pi and a HUB75 RGB LED panel into a display you design in your browser.</b></p>

<p align="center">
  <a href="https://github.com/ShuraBlack/Dotstage/releases/latest"><img src="https://img.shields.io/github/v/release/ShuraBlack/Dotstage?style=for-the-badge" alt="Latest release"></a>
  <img src="https://img.shields.io/github/downloads/ShuraBlack/Dotstage/total?style=for-the-badge&color=blue" alt="Total Downloads">
  <a href="https://github.com/ShuraBlack/Dotstage/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ShuraBlack/Dotstage/ci.yml?style=for-the-badge" alt="Build status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/ShuraBlack/Dotstage?style=for-the-badge" alt="MIT license"></a>
</p>

<p align="center"><img src="docs/img/hero.gif" width="860" alt="Animation: in the browser's scene editor a weather icon is added from the element palette, set to 20 pixels and dragged below the clock; the rendered 64×64 panel next to it shows each step as it happens"></p>

<p align="center">
  <a href="docs/getting-started/flash-the-image.md"><b>Flash the SD card image</b></a> ·
  <a href="docs/getting-started/try-on-your-pc.md"><b>Try it on your PC</b></a> ·
  <a href="docs/extending/mods.md"><b>Write a mod</b></a>
</p>

## Scenes

Clocks, weather, calendars, departures, effects and more, ready to use and editable. These are 12 of
the 130 built-in templates, rendered from the software on a 64×64 and a 64×32 panel
([all templates](docs/reference/templates.md)):

| | | | |
|:---:|:---:|:---:|:---:|
| <img src="docs/img/scenes/dotstage_weather_64x64.png" width="190" alt="Weather: 21 degrees, sunny, with an animated sun and cloud, high, low, humidity, wind, sunrise and sunset"><br>Weather | <img src="docs/img/scenes/clocks_word-clock_64x64.png" width="190" alt="Word clock spelling out the time in lit words"><br>Word clock | <img src="docs/img/scenes/dotstage_forecast_64x64.png" width="190" alt="Forecast: temperature curve and the next three days with icons"><br>Forecast | <img src="docs/img/scenes/effects_plasma-clock_64x64.png" width="190" alt="Clock and date over a flowing green and purple plasma"><br>Plasma clock |
| <img src="docs/img/scenes/google_calendar_agenda_64x64.png" width="190" alt="Calendar agenda with the next three events and colored markers"><br>Calendar | <img src="docs/img/scenes/dotstage_system_64x64.png" width="190" alt="System monitor with CPU graph, temperature, RAM and SD card bars"><br>System monitor | <img src="docs/img/scenes/clocks_nixie_64x64.png" width="190" alt="Clock with glowing orange Nixie tube digits"><br>Nixie clock | <img src="docs/img/scenes/air_air_64x64.png" width="190" alt="Air quality index 34, fair, with pollen bars for birch, grass and alder"><br>Air quality |
| <img src="docs/img/scenes/dotstage_dashboard.png" width="190" alt="Dashboard: time, weather and the latest notifications"><br>Dashboard | <img src="docs/img/scenes/clocks_pong.png" width="190" alt="Two paddles playing Pong; the score is the time"><br>Pong clock | <img src="docs/img/scenes/markets_ticker.png" width="190" alt="Bitcoin and Ethereum prices with change and a price curve"><br>Stocks & crypto | <img src="docs/img/scenes/effects_fireplace.png" width="190" alt="Flickering fireplace with the time on top"><br>Fireplace |

## What you can do

<table>
<tr>
<td width="55%"><img src="docs/img/ui/editor.png" alt="The scene editor: layer list, live canvas of the weather scene, properties of the selected element"></td>
<td><h3>Design it in the browser</h3>Click an element, change its text, color, font or position, and the canvas shows the result at once. <b>Live edit</b> puts the scene on the panel while you work. Text can contain live values such as <code>{weather.temp:.0f}°</code>.</td>
</tr>
<tr>
<td><img src="docs/img/ui/services.png" alt="The Services page: weather, air quality, calendar, system and transit sources with their current values"></td>
<td><h3>Show your data</h3>60 kinds of data sources: weather, rain in the next two hours, departures, motorway traffic, calendars, Spotify and other players, Home Assistant, MQTT, FRITZ!Box calls, solar power, green electricity, prices, sports, server status and more. Most need no account or API key.</td>
</tr>
<tr>
<td><img src="docs/img/ui/playlist.png" alt="The Playlist page with scene thumbnails, durations, a weekday time window and condition buttons"></td>
<td><h3>The right scene at the right time</h3>Scenes rotate in a playlist. Entries can be limited to a time of day or to a condition (the music scene only while something plays, the doorbell camera the moment someone rings). A schedule dims the panel or turns it off at night.</td>
</tr>
<tr>
<td><img src="docs/img/ui/phone.png" width="260" alt="The Overview page on a phone: live matrix picture and the state of playlist and services"></td>
<td><h3>Control it from your phone</h3>The web interface works on a phone and installs to the home screen. Apps put games, a drawing board, a mirrored screen or camera and a Pomodoro timer on the panel.</td>
</tr>
</table>

## What you need

<!-- PHOTO P1: the finished display on a shelf (see the photo shot list) -->
<p align="center"><img src="docs/img/photos/placeholder-p1.svg" width="600" alt="Placeholder: photo of the finished display on a shelf, coming soon"></p>

| | Tested | Should work |
|---|---|---|
| Raspberry Pi | Pi 3 | Pi 3 B+, Zero 2 W, Pi 4, Pi 5 (new RP1 backend) |
| OS | Raspberry Pi OS Lite 64-bit | Bookworm or Trixie, 64-bit only |
| Panel | Seengreat P3.0 64×64 (HUB75, 1/32 scan) | HUB75 panels supported by [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix), chained or parallel |
| Adapter | Seengreat RGB Matrix Adapter Board | Adafruit RGB Matrix HAT/Bonnet, other adapter boards, direct wiring |
| Power | 5 V 8 A supply | 5 V with enough current for your panels (the tested panel is rated 5 V / 4 A) |

Parts list, power and settings: [Hardware](docs/getting-started/hardware.md).

## Quick start

1. Wire the panel and adapter to the Pi ([Wiring](docs/getting-started/wiring.md)).
2. Either [flash the SD card image](docs/getting-started/flash-the-image.md) from the [latest release](https://github.com/ShuraBlack/Dotstage/releases/latest), or on Raspberry Pi OS Lite (64-bit) run:
   ```sh
   curl -sSL https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/scripts/install.sh | sudo bash
   ```
3. Open `http://dotstage.local` (or the address the installer prints) and set a password.
4. **Scenes → New scene**, pick a template, and add it to the playlist ([First steps](docs/getting-started/first-steps.md)).

No hardware yet? [Run it on your PC](docs/getting-started/try-on-your-pc.md) with Python 3.11+; the preview shows exactly what the panel would.

## Home Assistant

Dotstage shows entity states (polled over the REST API, so they can drive playlist conditions), appears
in Home Assistant as a light, a scene select and a sensor through MQTT discovery, takes notifications
and values from automations, and shows camera snapshots.

**It is a better fit than an ESP32 build** when you want to design screens in a browser instead of in
configuration files, show data from outside Home Assistant too, use images, video and effects, or drive
larger chained panels. **An ESP32 build is the better choice** when price and power draw matter most,
when you want the display defined in your Home Assistant or ESPHome configuration, or when it should
start in seconds without an SD card. Details: [Home Assistant](docs/integrations/home-assistant.md).

## Extend it with a mod

When the built-ins aren't enough, a mod adds elements, data sources, templates or whole pages. A data
source is a few lines of Python in a folder with a `mod.json`:

```python
# my_mod/__init__.py
import random

from pydantic import Field


def setup(api):
    @api.register_service("dice")
    class Dice(api.Service):
        """Rolls a die."""

        sides: int = Field(6, ge=2)
        interval: float = 5

        async def fetch(self):
            return {"value": random.randint(1, self.sides)}  # shown in scenes as {dice.value}
```

```json
{"name": "my_mod", "version": "1.0.0", "description": "Rolls a die", "min_dotstage": "0.11.0"}
```

Try it with `python -m dotstage --data data run --backend preview --mods my_mod`, then install it on
the Pi as a ZIP from the **Mods** page. The 52 built-in mods use the same API. Guide:
[Writing mods](docs/extending/mods.md).

## Status

From 1.0 on, updates within 1.x keep your scenes, settings and mods working
([what stays compatible](docs/using/updates-and-maintenance.md#what-stays-compatible-in-1x)).

Dotstage has been developed and tested on one setup: a Raspberry Pi 3 with the
Seengreat adapter board and a 64×64 panel. Other Pis and panels should work through the matrix library
but are untested; reports are welcome. The project was called Pyxel until 0.8; see [Upgrading from Pyxel](docs/using/upgrading-from-pyxel.md).

## Documentation

The [documentation index](docs/README.md) is organised by task. The most used pages:
[Hardware](docs/getting-started/hardware.md) ·
[First steps](docs/getting-started/first-steps.md) ·
[Scenes and the editor](docs/using/scenes.md) ·
[Data sources](docs/integrations/data-sources.md) ·
[Troubleshooting](docs/reference/troubleshooting.md) ·
[FAQ](docs/reference/faq.md)

## Contributing

Bug reports, ideas, mods and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).
Please report security issues privately, see [SECURITY.md](SECURITY.md).

## Credits and data sources

- [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix) drives the panel (GPL-2.0).
- Weather, air quality and rain: [Open-Meteo](https://open-meteo.com) (data under CC BY 4.0, free for
  non-commercial use).
- Public transport: [Transitous](https://transitous.org) and [its data sources](https://transitous.org/sources/)
  (non-commercial use; please keep the fetch interval at 2 minutes or more).
- Water levels: [PEGELONLINE](https://www.pegelonline.wsv.de) (WSV); holidays: [Nager.Date](https://date.nager.at);
  ISS: [wheretheiss.at](https://wheretheiss.at); Formula 1: [Jolpica](https://github.com/jolpica/jolpica-f1);
  aircraft: [adsb.lol](https://adsb.lol) (ODbL); fuel prices: [Tankerkönig](https://creativecommons.tankerkoenig.de)
  (MTS-K, CC BY 4.0); "On this day": Wikipedia (CC BY-SA); scores: ESPN's public, unofficial scoreboard.
  Every source is listed with its provider in [Data sources](docs/integrations/data-sources.md).
- World map: [Natural Earth](https://www.naturalearthdata.com) (public domain).
- Icons: [Lucide](https://lucide.dev) (ISC). Retro game emulators: [jsnes](https://github.com/bfirsh/jsnes)
  (Apache-2.0), [binjgb](https://github.com/binji/binjgb) (MIT) and [mGBA](https://mgba.io) (MPL-2.0).
- Doom: [jacobenget/doom.wasm](https://github.com/jacobenget/doom.wasm) (GPL-2.0, with id Software's
  shareware WAD) is not bundled; the Doom app downloads it from GitHub on its first start.
- Spotify and Google Calendar need your own developer app; see [Spotify and Google Calendar](docs/integrations/accounts.md).
  Dotstage is not affiliated with Spotify, Google or any data provider.

## License

MIT (see [LICENSE](LICENSE)). The matrix library is GPL-2.0 and is not bundled: the installer
downloads it and keeps its source code in `/opt/dotstage/vendor/`.
The bundled BDF fonts (`src/dotstage/assets_builtin/fonts`) are public domain.
