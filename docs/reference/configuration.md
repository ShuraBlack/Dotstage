# Configuration

For anyone who wants to set Dotstage up without clicking, script an installation, or look up a
setting. Everything here can also be done in the web interface; this page lists where each setting
lives and how to change it from the command line.

## Where settings live

| What | File | Changed with |
|---|---|---|
| Settings (matrix, port, schedule, place …) | `<data>/settings.json` | **System** page, or `dotstage config key=value` |
| Scenes, playlists | `<data>/scenes/`, `<data>/playlists/` | Scenes and Playlist pages |
| Data sources with their API keys and passwords | `<data>/services.json` (readable only by the `dotstage` user) | Services page |
| Global values | `<data>/globals.json` | Services page |
| Sign-ins (OAuth tokens), password of the setup hotspot | `<data>/secrets.json` (readable only by the `dotstage` user) | **Connect** on the Services page; the hotspot password is made by Dotstage |
| Presets for the installer | `dotstage.conf` on the boot partition, or `DOTSTAGE_*` variables | A text editor |

`<data>` is `/var/lib/dotstage` on a Pi, or the folder you pass with `--data`. The full folder layout
is in [Architecture](../extending/architecture.md#data-layout).

Every key of `settings.json` with its type, default and meaning is listed in the generated
[settings reference](elements-and-services.md#settings), including all
[matrix options](elements-and-services.md#matrix).

## Command line

| Command | Purpose |
|---|---|
| `dotstage run [--backend auto\|rgbmatrix\|preview] [--mods DIR]` | start (default); `--mods` can be given several times |
| `dotstage config [key=value …]` | show/change settings, e.g. `matrix.rows=16` |
| `dotstage set-password` | set the admin password (reads stdin when piped) |
| `dotstage update [run\|check\|apply\|rollback]` | updater (root, normally via systemd) |
| `dotstage --version` | show the version |

Always run as `python -m dotstage --data <folder> …`; without `--data`, `/var/lib/dotstage` is used if it
exists, otherwise `./data`. On a Pi the Python is `/opt/dotstage/current/venv/bin/python`:

```sh
sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage config matrix.brightness=60
sudo chown -R dotstage: /var/lib/dotstage && sudo systemctl restart dotstage
```

Values are validated: a wrong key or value is rejected. Everything changed this way applies after a
restart of Dotstage. Restart right away: saving in the web UI before that overwrites the change.

## dotstage.conf

Presets for the installer: on the [SD card image](../getting-started/flash-the-image.md) it answers the
installer's questions on the first boot, and for a scripted installation the same names work as
environment variables. The matrix values only count on the first installation or with `--reconfigure`. Template: [`packaging/dotstage.conf.example`](../../packaging/dotstage.conf.example).

| Variable | Default | Meaning |
|---|---|---|
| `DOTSTAGE_ROWS` | `32` | Rows of one panel |
| `DOTSTAGE_COLS` | `64` | Columns of one panel |
| `DOTSTAGE_CHAIN` | `1` | Panels daisy-chained |
| `DOTSTAGE_PARALLEL` | `1` | Parallel chains (1–3) |
| `DOTSTAGE_MAPPING` | `regular` | GPIO mapping: `regular`, `adafruit-hat`, `adafruit-hat-pwm`, `compute-module` |
| `DOTSTAGE_SLOWDOWN` | by Pi model | GPIO slowdown (Pi 3: 2, Pi 4: 4, Pi 5: none) |
| `DOTSTAGE_PASSWORD` | empty | Web interface password, at least 6 characters. Removed from the file after the installation; empty = the first visit of the web UI sets it |
| `DOTSTAGE_AUTO_UPDATE` | `check` | `off`, `check` or `install` |
| `DOTSTAGE_OS_OPTIONS` | the installer's defaults | OS tuning options, e.g. `"onewire isolcpus governor bluetooth services port80 wifi"`; see [OS tuning](../getting-started/install-on-raspberry-pi-os.md#os-tuning) |
| `DOTSTAGE_REPO` | `ShuraBlack/Dotstage` | GitHub repository to install and update from |
| `GITHUB_TOKEN` | | Only for installing from a private fork |

Values are read as they are, also with spaces, `$` or quotes in them (e.g. in the password). Only a
value that contains ` #` needs quotes around it, because that starts a comment.

Variables from before the rename (`PYXEL_ROWS` …) and a `pyxel.conf` are still read.

## Installer options

`install.sh --yes` installs without questions, using the values above. All options:
[Install on Raspberry Pi OS](../getting-started/install-on-raspberry-pi-os.md#options).
