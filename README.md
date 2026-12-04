# Pyxel

Modular scene framework for HUB75 RGB LED matrices on the Raspberry Pi (3, Zero 2 W, 4, 5),
built on [hzeller/rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix).

## Install on the Pi

Raspberry Pi OS Lite **64-bit** (Bookworm or Trixie):

```sh
git clone https://github.com/OWNER/pyxel.git && cd pyxel
sudo ./scripts/install.sh --local      # or, once releases exist: curl ... | sudo bash
```

The installer builds the matrix library (pinned commit), installs Pyxel to `/opt/pyxel`,
keeps data in `/var/lib/pyxel`, tunes the OS (sound off, isolcpus, ...) and optionally sets up
the `pyxel` systemd service. `sudo ./scripts/install.sh --uninstall` reverts everything.

## Develop (Windows/macOS/Linux, no matrix needed)

```sh
python -m venv .venv && .venv/Scripts/pip install -e .[dev]   # bin/ instead of Scripts/ on Linux
python -m pyxel --data data run --backend preview
pytest
```

## Concepts

- **Primitives** (`pixel`, `line`, `rect`, `circle`, `polygon`, `text`, `image`) draw onto their parent.
- **Widgets** (`label`, `scrolling_text`, `clock`, `date`) are built from primitives.
- **Groups / scenes** hold nodes and cache their rendered layer.
- Every node has `update_hz` (how often `update()` runs) and `render_hz` (max. redraw rate).
- Scenes are JSON files in `<data>/scenes/`; text supports placeholders like `{weather.temp:.0f}`.

## License

MIT. The matrix library is GPL-2.0; the installer keeps its source in `/opt/pyxel/vendor/`.
