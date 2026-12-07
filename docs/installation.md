# Installation

## Requirements

| | |
|---|---|
| Raspberry Pi | 3, 3+, Zero 2 W, 4, 5 (the Pi 5 uses the library's RP1 backend, which is still new) |
| Operating system | **Raspberry Pi OS Lite, 64-bit** (Bookworm or Trixie). 32-bit is not supported. |
| Matrix | HUB75 panels (directly addressed, ABC shift register, FM6126A/FM6127). Chained and parallel setups work. |
| Connection | Adafruit RGB Matrix HAT/Bonnet, a passive/active adapter board, or direct wiring |
| Power supply | Panels draw several amps on white: use a separate 5 V supply for the panels |

The library documents wiring and adapter boards in detail:
[wiring.md](https://github.com/hzeller/rpi-rgb-led-matrix/blob/master/wiring.md).

## Installer

```sh
curl -sSL https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/scripts/install.sh | sudo bash
```

or from a Git checkout on the Pi: `sudo ./scripts/install.sh --local`.

The installer can be run any number of times (update, reconfiguration). It:

1. Checks: root, Pi model, 64-bit, OS version, boot path (`/boot/firmware` or `/boot`).
2. Installs packages: `git curl python3-venv python3-dev python3-pil build-essential cmake whiptail`, optionally `ffmpeg` (video).
   The matrix bindings are compiled against the `Imaging.h` of `python3-pil`, so Dotstage's venv uses
   that system Pillow (`--system-site-packages`) instead of installing its own.
3. Creates the system user `dotstage` and the directories (see [Architecture](architecture.md#data-layout)).
4. Builds rpi-rgb-led-matrix at a **pinned commit** once as a Python wheel
   (Pi 3: a few minutes). The source code stays in `/opt/dotstage/vendor/` (GPL).
5. Installs Dotstage: the latest GitHub release, or the current checkout with `--local`.
6. Asks for the basic matrix settings and the admin password.
7. Applies OS tuning (checklist, see below).
8. Optionally installs the systemd service, the updater units and the update mode.

### Options

| Option | Effect |
|---|---|
| `--local` | Install from the checkout the script lives in |
| `--branch NAME` | Install the state of a branch (without a prebuilt web UI) |
| `--repo OWNER/NAME` | Use a different GitHub repo (default: `ShuraBlack/Dotstage`) |
| `--yes` | No questions; use defaults or values from `dotstage.conf` |
| `--skip-os` | Leave the operating system alone |
| `--reconfigure` | Ask the matrix questions again |
| `--uninstall` | Remove everything and revert the OS changes |

For unattended installs the installer reads `DOTSTAGE_*` variables from the environment or from
`/boot/firmware/dotstage.conf` (template: [`packaging/dotstage.conf.example`](../packaging/dotstage.conf.example)).

**Private fork:** to install from a private repo (`--repo`), the installer needs a token
(fine-grained, read access to *Contents*): `export GITHUB_TOKEN=...`, or it asks for one.
It is stored readable by root only in `/etc/dotstage/github-token`; the updater uses it too.

**Web UI with `--local`:** the built interface is not stored in the repo. Either install a
release, or run `cd web && npm ci && npm run build` on your PC first and copy
`src/dotstage/web/dist` to the Pi as well.

## OS tuning

`config.txt` and `cmdline.txt` are backed up before any change (`*.dotstage-orig`). All changes
are marked and reverted by `--uninstall`.

| Option | What | Why |
|---|---|---|
| *(always)* sound off | `dtparam=audio=off`, `blacklist snd_bcm2835` | Onboard sound uses the same hardware (PWM); otherwise the library refuses to start |
| `onewire` | comment out `dtoverlay=w1-gpio` | 1-Wire occupies a GPIO the matrix needs |
| `isolcpus` | `isolcpus=domain,managed_irq,3 nohz_full=3 rcu_nocbs=3 irqaffinity=0,1,2` | Core 3 belongs to the refresh thread alone → no flicker caused by other processes |
| `governor` | CPU governor `performance` (systemd oneshot) | Steady clock, more stable refresh rate |
| `bluetooth` | `dtoverlay=disable-bt`, services off | Saves CPU and interrupts |
| `services` | disable `triggerhappy ModemManager cups …` | Less background load |
| `port80` | `net.ipv4.ip_unprivileged_port_start=80` | The UI runs on port 80 after dropping privileges; otherwise on port 8080 |
| `wifi` | polkit rule `/etc/polkit-1/rules.d/50-dotstage-network.rules`, packages `dnsmasq-base iw` | Dotstage may manage Wi-Fi through NetworkManager: networks in the web UI, the setup hotspot. See [Wi-Fi away from home](#wi-fi-away-from-home) |
| `firewall` *(off)* | `ufw`: deny incoming, allow SSH (rate-limited), web port, HTTPS port, mDNS `5353/udp`, DHCP/DNS on `wlan0` for the setup hotspot | Only Dotstage and SSH reachable. Other services on the Pi (Pi-hole …) need their own `ufw allow`; after changing the web port under System: `sudo ufw allow <port>/tcp` |
| `ntp` *(off)* | Disable time synchronization | Less flicker, but clocks drift. Only for pure graphics displays |

A **reboot is required** after changes; the installer asks for it.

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

## HTTPS

System → Server → **HTTPS** (then restart) serves the web UI encrypted on port 443 (8443 without
the port-80 option) and sends browsers there; `/api/` stays reachable over plain HTTP, so webhooks and
scripts keep working. Dotstage makes its own small certificate authority with `openssl` and a certificate
for the Pi's name, `name.local` and IP address (renewed automatically when the address changes).
Browsers warn until you install the CA once per device: **Download certificate** under System, then

- **iPhone:** open the file, Settings → *Profile downloaded* → Install, then Settings → General →
  About → *Certificate Trust Settings* → turn it on.
- **Android:** Settings → Security → *Encryption & credentials* → Install a certificate → *CA certificate*.
- **Windows:** open the file → Install certificate → Local machine → *Trusted Root Certification
  Authorities*. **macOS:** open it in Keychain Access, set it to *Always trust*.

With your own certificate (Tailscale `tailscale cert`, Let's Encrypt, …) enter the paths of the PEM
certificate and key instead; the files must be readable by the `dotstage` user. If HTTPS cannot start
(port taken, missing files), Dotstage stays on HTTP and System shows why.

## Wi-Fi away from home

**System → Wi-Fi** shows the connection and the saved networks; add one (search or by name) or
switch to it there. Saved networks are joined automatically wherever they are in reach, so add
your phone's hotspot or a friend's Wi-Fi before you leave.

- **IP address on the matrix:** after a reboot and whenever the network changes, the matrix shows
  the network name and address for a few seconds. Turn off **Show the IP address** under
  System → Wi-Fi.
- **Setup hotspot:** if no known network is in reach for a minute, Dotstage opens its own Wi-Fi
  `Dotstage-<hostname>` and shows a QR code on the matrix (name, password and `http://10.42.0.1` scroll
  next to it). Scan it with the phone, open `http://10.42.0.1`, log in and pick the network under
  System → Wi-Fi; the matrix then shows the new address. The password is made once per device and
  is also shown under System → Wi-Fi. With nobody on the hotspot, Dotstage closes it every 5 minutes
  and tries the known networks again (e.g. after a power cut at home, when the router boots slower
  than the Pi). Even with a phone on it, it closes after 15 minutes for a minute, so a phone that
remembers the hotspot can't keep the Pi off your network; a cable that gets plugged in closes it at
once. Without `dnsmasq-base` Dotstage doesn't open it (phones would get no address). Turn it off with
**Setup hotspot**.

Scenes can show the connection with `{wifi.ssid}`, `{wifi.ip}` and `{wifi.mode}` (`wifi`, `ethernet`,
`hotspot` or `offline`).

This needs NetworkManager (Raspberry Pi OS Bookworm or newer) and the installer option `wifi`.
Phones may warn that the hotspot has no internet: stay connected anyway. While the brightness
schedule has the display off, the QR code can't be seen either.

## On the phone as an app

The web UI is a PWA. **iPhone (Safari):** Share → *Add to Home Screen*; it opens fullscreen
like an app (log in once, it keeps its own cookies). **Android (Chrome):** menu → *Add to Home
screen*. Chrome only installs a real app (own window, no address bar) over HTTPS; over plain
`http://` in the home network it adds a shortcut that opens in a browser tab. A workaround for
your own phone: `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, enter
the Pi's address exactly as you open it (e.g. `http://dotstage.local`), restart Chrome, then add it.

## Updates

- **System → Updates** in the UI: check, install, go back to the previous version.
- `auto_update` (settings): `off`, `check` (only show, default), `install` (daily, automatic).
- Flow: download the release archive → verify SHA-256 → new venv → switch the symlink → restart.
  The previous version is kept for rollback. Details: [Architecture](architecture.md#updater).
- Manually: `sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage update check|apply|rollback`.

## Uninstalling

```sh
sudo ./scripts/install.sh --uninstall     # asks whether scenes/assets should be deleted too
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Flicker, ghost pixels | Increase `matrix.gpio_slowdown` (Pi 3: 1–2, Pi 4: 2–4); enable `isolcpus` |
| Colors swapped | `matrix.led_rgb_sequence`, e.g. `RBG` or `GBR` |
| Only every other row / wrong areas | Try `matrix.multiplexing`, `matrix.row_address_type`, `matrix.panel_type` (`FM6126A`) |
| Chained panels in the wrong order | `matrix.pixel_mapper_config`, e.g. `U-mapper`, `Rotate:180` |
| `snd_bcm2835` loaded / start aborts | The reboot after installing is missing |
| UI not reachable | `journalctl -u dotstage`; without the `port80` option it runs on port 8080 |
| Updater reports errors | Status in the UI, `journalctl -u dotstage-update`; private repo → check the token |
| Update fails at `pip install` with `SSLError` for `www.piwheels.org` | piwheels (an extra package index Raspberry Pi OS sets in `/etc/pip.conf`) dropped the connection. Since 0.8.1 the updater then retries with PyPI alone; on older versions run the update that way yourself: `sudo env PIP_CONFIG_FILE=/dev/null /opt/pyxel/current/venv/bin/python -m pyxel --data /var/lib/pyxel update apply` |
| A service can't reach `something.local` that works on your PC | See [Local names and certificates](#local-names-and-certificates) below |
| A service reports `CERTIFICATE_VERIFY_FAILED` | See [Local names and certificates](#local-names-and-certificates) below |
| System → Wi-Fi says *Not authorized* / *Insufficient privileges* | The installer option `wifi` is missing, or polkit is not installed: run `sudo /opt/dotstage/current/src/scripts/install.sh` and tick `wifi`. Check with `sudo -u dotstage nmcli general permissions` (the `settings.modify` lines must say `yes`) |
| Phone joins the setup hotspot but gets no IP address | The firewall was set up before the hotspot existed: `sudo ufw allow in on wlan0 to any port 67 proto udp` and `sudo ufw allow in on wlan0 to any port 53` (or run the installer again with `firewall` ticked) |
| Setup hotspot does not appear | `journalctl -u dotstage \| grep wifi`; `nmcli connection show dotstage-hotspot` |

The matrix options correspond to the library's `--led-*` options; its
[README](https://github.com/hzeller/rpi-rgb-led-matrix#changing-parameters-via-command-line-flags)
explains them in detail. Hardware settings only take effect after restarting Dotstage.

### Local names and certificates

Services on your network (Pi-hole/AdGuard, Home Assistant, OctoPrint …) are reached by the address
you enter; the Pi resolves the name like any other program on it.

**Names ending in `.local`.** Raspberry Pi OS resolves `.local` via mDNS (Avahi, which also makes
`dotstage.local` work). `/etc/nsswitch.conf` has `hosts: files mdns4_minimal [NOTFOUND=return] dns`, so
a `.local` name that only your router's or home server's DNS knows is never asked there. Check on
the Pi with `getent hosts adguard.local`: no output means this is the cause. Fixes, best first:

- Use a name meant for home networks in your DNS, e.g. `adguard.home.arpa` or `adguard.lan`.
- Remove `[NOTFOUND=return]` from the `hosts:` line in `/etc/nsswitch.conf`: `.local` names that
  mDNS doesn't know then go on to your DNS (mDNS keeps working).
- Enter the IP address instead, or add the name to `/etc/hosts` (update it when the IP changes).

**HTTPS certificates.** A certificate from a public CA (e.g. Let's Encrypt) just works. If your home
server uses its own CA (e.g. Caddy `tls internal`, step-ca), make the Pi trust it once; Dotstage uses
the system's certificate store:

    sudo cp my-ca.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates

For a device with a self-signed certificate and no CA, turn off **Verify TLS** in its service. The
connection is then encrypted but not protected against impostors on your network.
