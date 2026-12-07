# Updates and maintenance

For anyone running Dotstage on a Pi. At the end you know how updates arrive, how to go back to the
previous version, and the commands for everything the web interface doesn't cover. Coming from an
install named Pyxel? See [Upgrading from Pyxel](upgrading-from-pyxel.md).

## Updates

- **System → Updates** in the UI: check, install, go back to the previous version.
- `auto_update` (settings): `off`, `check` (only show, default), `install` (daily, automatic).
- Flow: download the release archive → verify SHA-256 → new venv → switch the symlink → restart.
  The previous version is kept for rollback. Details: [Architecture](../extending/architecture.md#updater).
- Manually: `sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage update check|apply|rollback`.

## Operation

```sh
sudo systemctl status dotstage          # is it running?
sudo journalctl -u dotstage -f          # live log
sudo systemctl restart dotstage
/opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage config               # show settings
sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage config matrix.rows=16
sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage set-password    # forgot the password
```

After `config`/`set-password` as root: `sudo chown -R dotstage: /var/lib/dotstage`.

Changing settings or the installer's OS options later: run the installer again, it can be run any
number of times. The installed copy is `/opt/dotstage/current/src/scripts/install.sh`
(`--reconfigure` asks the matrix questions again); see [Install on Raspberry Pi OS](../getting-started/install-on-raspberry-pi-os.md#options).

## Backing up

Everything you made lives in `/var/lib/dotstage`: scenes, playlists, services, settings, uploaded
assets, installed mods and their data (layout in [Architecture](../extending/architecture.md#data-layout)).
Copy that folder to keep a backup, for example `sudo tar czf dotstage-backup.tar.gz -C /var/lib dotstage`.
It includes `secrets.json` with your service sign-ins, so keep the copy private. To move single scenes
or a playlist, use **Export** on the Playlist page instead.

## Uninstalling

```sh
sudo /opt/dotstage/current/src/scripts/install.sh --uninstall     # asks whether scenes/assets should be deleted too
```
