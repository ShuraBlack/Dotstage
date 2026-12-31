# Upgrading from Pyxel

For anyone who installed this project when it was called Pyxel. At the end you know what the rename
changed on your Pi and what stays the same. If you installed Dotstage 0.9 or newer, there is nothing
to do here.

The project was renamed because "Pyxel" is already a well-known Python game engine. Installed Pis
follow with the normal updater, in two steps:

- **0.8.0 renamed the software.** The Python package and command are `dotstage`
  (`python -m dotstage …`). Mods with `from pyxel…` imports and `min_pyxel` in `mod.json` still
  load; new mods use `dotstage` and `min_dotstage`.
- **0.9.0 renames what lives on the Pi.** Right after the update, the updater moves `/opt/pyxel`,
  `/var/lib/pyxel` and `/etc/pyxel` to `/opt/dotstage`, `/var/lib/dotstage` and `/etc/dotstage`,
  renames the `pyxel` user and the `pyxel*` systemd services to `dotstage`, and `pyxel.conf` on the
  boot partition to `dotstage.conf`. It takes a few seconds; the matrix restarts once. The old
  paths stay as links to the new ones, so scripts and paths you entered keep working, and so does
  a rollback to 0.8 from System → Updates (and back again). Your scenes,
  settings, saved Wi-Fi networks and (until 0.12.1) the Home Assistant devices of the MQTT mod stay as they are.
  The setup hotspot is now called `Dotstage-<hostname>` (cut to 16 characters). A Pi without the updater (installed
  with "no" to the systemd service) is renamed the next time you run `install.sh`.
- **0.12.1 renames the MQTT device too.** With Home Assistant discovery on, the
  display shows up as a new device (`dotstage_<hostname>`, topics `dotstage/<hostname>/…`); the old
  `pyxel_<hostname>` device is removed. Automations that use its entities or publish to
  `pyxel/<hostname>/…` must be pointed at the new ones. You stay logged in to the web UI, and
  choices saved in the browser (language, volume, high scores, …) are kept.

From 0.9 on, the commands in these docs use the new names (`systemctl status dotstage`, …).
Old links to `github.com/ShuraBlack/Pyxel` and the old install URL forward to this repository.

## Update fails with SSLError for piwheels

On versions before 0.8.1, an update can stop at `pip install` with an `SSLError` for
`www.piwheels.org`. piwheels (an extra package index Raspberry Pi OS sets in `/etc/pip.conf`) dropped
the connection. Since 0.8.1 the updater then retries with PyPI alone; on older versions run the update
that way yourself (these versions still use the old paths):

```sh
sudo env PIP_CONFIG_FILE=/dev/null /opt/pyxel/current/venv/bin/python -m pyxel --data /var/lib/pyxel update apply
```
