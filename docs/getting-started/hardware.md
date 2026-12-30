# Hardware

For anyone buying parts for a Dotstage display, or checking whether what they own will work. At the
end you'll know what to get and which settings your parts need.

Dotstage drives the panel through [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix),
so anything that library supports should work. **Only one setup has been tested so far**, listed
first below; everything else is marked *should work*. If you run Dotstage on other hardware, please
[open an issue](https://github.com/ShuraBlack/Dotstage/issues) so it can be added to the table.

<!-- PHOTO P2: the back of the tested display (see the photo shot list in the pull request / report) -->
<p align="center"><img src="../img/photos/placeholder-p2.svg" alt="Placeholder: photo of the tested setup from the back, coming soon" width="600"></p>

## Compatibility

| Part | Tested | Should work |
|---|---|---|
| Raspberry Pi | Raspberry Pi 3 (1 GB) | Pi 3 B+, Zero 2 W, Pi 4, Pi 5 (the Pi 5 uses the library's RP1 backend, which is still new) |
| Operating system | Raspberry Pi OS Lite 64-bit | Bookworm or Trixie, 64-bit only. 32-bit is not supported; the installer stops on it |
| Panel | [Seengreat RGB Matrix P3.0 64×64](https://seengreat.com/product/192/matrix-panel-3mm) (HUB75, 1/32 scan) | HUB75 panels the library supports: directly addressed, ABC shift register, FM6126A/FM6127 (`panel_type`). Chained and parallel setups |
| Adapter | [Seengreat RGB Matrix Adapter Board](https://seengreat.com/product/194/rgb-matrix-adapter-board) | Adafruit RGB Matrix HAT/Bonnet (`adafruit-hat`, or `adafruit-hat-pwm` with the PWM solder bridge), passive/active adapter boards, direct wiring (`regular`). Be careful with offers on Amazon. They most likely come with an older hardware revision that lacks the jumper for powering the Pi and one or two panels. |
| Power supply | 5 V 8 A (40 W) desktop supply with a 5.5 × 2.1/2.5 mm barrel plug, into the adapter's DC jack | Any 5 V supply with enough current for your panels (see below) |

Templates come in two sizes, **64×32** and **64×64**. On other matrices a new scene from a template
is fitted: whole multiples are scaled (128×64 gets the 64×32 layout twice as big, 128×128 the 64×64
one), otherwise the layout is centered; backgrounds and effects still fill the whole matrix. Smaller
matrices than 64×32 get it unchanged and cut off. Check such scenes once in the editor.

## Parts list for the tested setup

| Part | Notes |
|---|---|
| Raspberry Pi 3 | Any Pi from the table works the same way |
| microSD card | Any card Raspberry Pi OS Lite runs from. Uploaded images and videos live on it too |
| Seengreat RGB Matrix Adapter Board | Plugs onto the Pi's 40-pin header; one HUB75 output |
| Seengreat P3.0 64×64 panel | Comes with a ribbon cable and a power cable |
| 5 V 8 A power supply, 5.5 mm barrel plug | Feeds the panel through the adapter board |
| Micro-USB supply for the Pi | Only if the Pi isn't powered through the adapter |

## Power

Panels draw several amps when many LEDs are lit, far more than the Pi can supply. Use a separate
5 V supply for the panels. The Seengreat panel's product page specifies **5 V / 4 A per 64×64 panel**;
plan that per panel when you chain several. Brightness and the colors on screen change the real draw:
a mostly dark clock needs a fraction of that.

## Settings for your parts

The installer asks for these, and `dotstage.conf` (for the [SD card image](flash-the-image.md)) sets
them in advance:

| Setting | Tested setup | Meaning |
|---|---|---|
| Rows / columns | 64 / 64 | Size of **one** panel |
| Chain / parallel | 1 / 1 | Panels in a row on one cable / number of cables (1–3) |
| GPIO mapping | `regular` | `regular`, `adafruit-hat`, `adafruit-hat-pwm`, `compute-module`. The Seengreat board's pin table matches `regular` |
| GPIO slowdown | 2 (installer default for a Pi 3) | Higher values against flicker on faster Pis: Pi 4: 4, Pi 5: none |

Everything else (`panel_type`, `multiplexing`, `led_rgb_sequence` …) is listed in the
[settings reference](../reference/elements-and-services.md#matrix) and explained in the library's
[README](https://github.com/hzeller/rpi-rgb-led-matrix#changing-parameters-via-command-line-flags).

Next: [Wiring](wiring.md), then [flash the SD card image](flash-the-image.md) or
[install on Raspberry Pi OS](install-on-raspberry-pi-os.md).
