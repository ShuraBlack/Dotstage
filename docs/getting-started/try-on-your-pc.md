# Try it on your PC

For anyone who wants to see Dotstage before buying hardware, or design scenes away from the Pi. At
the end the full web interface runs on your computer, with a preview that shows exactly what the
panel would show. Windows, macOS and Linux all work.

You need Python 3.11 or newer. No LED panel, no Raspberry Pi, no Node.js.

## Install and start

Install the release archive into its own virtual environment (replace `0.11.3` with the
[latest release](https://github.com/ShuraBlack/Dotstage/releases/latest) if there is a newer one):

```sh
python -m venv dotstage-preview
dotstage-preview\Scripts\activate          # macOS/Linux: source dotstage-preview/bin/activate
pip install https://github.com/ShuraBlack/Dotstage/releases/download/v0.11.3/dotstage-0.11.3.tar.gz
python -m dotstage --data data config web_port=8765 web_host=127.0.0.1
python -m dotstage --data data run --backend preview
```

Open <http://127.0.0.1:8765> and set a password on the first visit. Stop it with Ctrl+C; start it
again with the last line (after activating the environment in a new terminal).

- `--data data` keeps everything (scenes, settings, uploads) in the folder `data` next to where you
  run the command. It is the same layout as `/var/lib/dotstage` on a Pi.
- The settings line makes the web UI listen on port 8765 and only on your own computer (the default
  is port 80 on every network interface, which is what the Pi uses).
- The preview starts as a 64×32 matrix. For a 64×64 panel, stop it and run
  `python -m dotstage --data data config matrix.rows=64`, then start it again.

## What works without hardware

Everything in the web interface: the editor, templates, playlist, services, assets, mods and the apps.
The **Overview** page shows the live matrix, which is the emulator. Data sources fetch real data,
so weather, calendars and the rest show your own values. System functions that only exist on a Pi
(Wi-Fi, updates, the boot animation on the panel) are shown but have nothing to act on.

## Move your scenes to the Pi later

Scenes are JSON files in `data/scenes/`. Copy them to `/var/lib/dotstage/scenes/` on the Pi (then
`sudo chown -R dotstage: /var/lib/dotstage` and restart), or export a whole playlist with its scenes on
the **Playlist** page and import it on the Pi.

## From a Git checkout

If you want to change Dotstage itself or write a mod, run it from the source code instead; that needs
Node.js to build the web interface. See [Development](../extending/development.md).

Next: [First steps](first-steps.md) walks through the web interface.
