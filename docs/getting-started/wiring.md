# Wiring

For anyone putting the parts from [Hardware](hardware.md) together. At the end the panel, the adapter
board, the Pi and the power supply are connected and ready for the first boot.

> **TODO(maintainer):** this page needs the steps for the tested setup, ideally with photos P2 and P3
> from the shot list. The notes below are what can be said without seeing the hardware.

<!-- PHOTO P3: close-up of the adapter board on the Pi with both cables attached -->
<p align="center"><img src="../img/photos/placeholder-p3.svg" alt="Placeholder: close-up photo of the adapter board on the Pi with the ribbon and power cables, coming soon" width="600"></p>

## Before you start

- Unplug everything. Don't connect or disconnect the ribbon cable while anything is powered.
- HUB75 panels have an **input** and an **output** connector. The ribbon cable from the Pi goes into the
  input; the output is for chaining a second panel. The arrows printed on the panel's back show the
  direction the data flows.

## Steps for the tested setup

1. Plug the Seengreat adapter board onto the Pi's 40-pin header.
2. Connect the ribbon cable from the adapter's HUB75 connector to the panel's input.
3. Connect the panel's power cable to one of the adapter's VH-4P power outputs (mind the polarity).
4. Plug the 5 V supply into the adapter's DC jack. Whether the Pi is powered from the adapter as well.

## Other adapters and direct wiring

The matrix library documents every supported adapter and the pin assignment for wiring a panel
directly: [wiring.md](https://github.com/hzeller/rpi-rgb-led-matrix/blob/master/wiring.md). Pick the
matching **GPIO mapping** in the installer (`regular` for direct wiring and most passive boards,
`adafruit-hat` for the Adafruit HAT and Bonnet).

## Check it

After the installation the matrix plays the Dotstage boot animation and then shows the first scene.
If the picture is shifted, doubled, has wrong colors or flickers, see
[Troubleshooting](../reference/troubleshooting.md).
