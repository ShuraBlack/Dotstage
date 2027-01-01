# Updates and maintenance

For anyone running Dotstage on a Pi. At the end you know how updates arrive, how to go back to the
previous version, and the commands for everything the web interface doesn't cover. Coming from an
install named Pyxel? See [Upgrading from Pyxel](upgrading-from-pyxel.md).

## Updates

- **System → Updates** in the UI: check, install, go back to the previous version.
- `auto_update` (settings): `off`, `check` (only show, default), `install` (daily, automatic). A version
  you rolled back is not installed automatically again, only by hand.
- `update_prereleases` (**Include pre-releases**, off by default): also offers test versions such as
  `1.0.0-rc.1` before a release. They can have bugs. Turning it off does not go back by itself: roll
  back, or the next regular release replaces the test version.
- Flow: download the release archive → verify SHA-256 → new venv → switch the symlink → restart.
  The previous version is kept for rollback. Details: [Architecture](../extending/architecture.md#updater).
- Manually: `sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage update check|apply|rollback`.

## What stays compatible in 1.x

From 1.0 on, an update within 1.x doesn't break what you made:

- **Your setup:** scenes, playlists, services, settings and exported ZIP files keep loading. Where a
  format has to change, the update converts it.
- **Your mods:** everything described in [Writing mods](../extending/mods.md) keeps working. Other
  internals of the Python package can change at any time.
- **Your automations:** `/api/notify`, `/api/vars` and the MQTT topics stay. The rest of the web API
  belongs to the web interface and can change.

Not covered: the look of built-in templates and the web interface, and services whose provider changes
or shuts down its API. Anything that has to be removed is announced in the release notes of a 1.x version
and goes in 2.0 at the earliest.

Version numbers: 1.0.**1** only fixes bugs, 1.**1** adds features, **2**.0 may break something.

## Operation

```sh
sudo systemctl status dotstage          # is it running?
sudo journalctl -u dotstage -f          # live log
sudo systemctl restart dotstage
sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage config          # show settings
sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage config matrix.rows=16   # applies after a restart
sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage set-password    # forgot the password
sudo systemctl restart dotstage         # after config or set-password: only now it applies (a new password logs all browsers out)
```

After `config`/`set-password` as root: `sudo chown -R dotstage: /var/lib/dotstage`.

Changing settings or the installer's OS options later: run the installer again, it can be run any
number of times. The installed copy is `/opt/dotstage/current/src/scripts/install.sh`
(`--reconfigure` asks the matrix questions again); see [Install on Raspberry Pi OS](../getting-started/install-on-raspberry-pi-os.md#options).

## Backing up

Everything you made lives in `/var/lib/dotstage`: scenes, playlists, services, settings, uploaded
assets, installed mods and their data (layout in [Architecture](../extending/architecture.md#data-layout)).
Copy that folder to keep a backup, for example `sudo tar czf dotstage-backup.tar.gz -C /var/lib dotstage`.
It includes your sign-ins and API keys (`secrets.json`, `services.json`), so keep the copy private. To move single scenes
or a playlist, use **Export** on the Playlist page instead.

## Sharing your setup

System → **Data & backup → Export** puts your whole setup into one ZIP file to give to someone else (or
to move to a second panel): scenes (also your own system screens), playlists and the active one,
services, global values, uploaded images/videos/fonts, and the display settings (transitions,
brightness and its schedule, frames per second, update mode, IP display).

Never in it: the admin password, the webhook token and Wi-Fi networks. API keys of services only if
you switch on **Include the API keys of the services**; then share the file only with people you trust.
Without it, the header values of **JSON API** services are left empty too. Addresses (URLs) are always
exported as they are: check them for keys or private calendar links before you share the file.

**Include extra data** is for your own backups and for moving to a new Pi. It adds your location
(also the coordinates of services), account logins (Spotify, Google …), hardware & server settings
(panel, port, HTTPS, setup hotspot) and the installed mods with their data (e.g. save games). Keep
such a file private: it holds your logins.

**Import** on the other Dotstage replaces scenes, services and playlists with the same id and keeps
everything else. An empty API key in the file keeps the key set up there. What can't work there is
skipped and listed, with the reason: scenes and services of mods that aren't installed (with the
mod's name, so you can install it and import again) and files the scenes use that are missing.
Panels of another size show the scenes as they are; check them in the editor.

Extra data is only restored for the parts you switch on under **Also restore**, after choosing the file.
The report lists what else was in the file. Restored mods and hardware settings need a restart. Then
import the file once more: scenes and services of the restored mods can only load after the restart.
Mods are Python code, so only restore them from your own backups or sources you trust.

## Automatic backups

Under System → **Data & backup → Automatic backups**, Dotstage writes the same file as **Export**
daily or weekly to `backups/` in its data folder and keeps the newest ones (7 by default). **Include
the API keys of the services** and **Include extra data** work here too. The list below it has the backups for download and
**Back up now** makes one right away. To restore one, download it and **Import** it. If the SD card is
too full, no backup is written: the reason is shown under the list, and Dotstage tries again after 6 hours.

A backup on the Pi's SD card is gone if the card fails. To keep a copy somewhere else, fill in a
**backup server**: a WebDAV folder, e.g. on Nextcloud
(`https://cloud.example.com/remote.php/dav/files/<user>/dotstage`), a Synology/QNAP NAS or a Hetzner
Storage Box, plus user and password (for Nextcloud use an app password). Every backup is uploaded
there too, and the ones deleted on the Pi are deleted there as well. If an upload fails, the backup on
the Pi is still written and the error is shown under the list. Use `https://`: with `http://` the
password goes over the network unencrypted.

## Uninstalling

```sh
sudo /opt/dotstage/current/src/scripts/install.sh --uninstall     # asks whether scenes/assets should be deleted too
```
