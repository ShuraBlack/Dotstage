# Troubleshooting

For anyone whose display or web interface doesn't do what it should. Find the symptom, apply the
fix. If nothing here helps, [open an issue](https://github.com/ShuraBlack/Dotstage/issues) with the
details listed in [CONTRIBUTING.md](../../CONTRIBUTING.md#reporting-bugs). The recent log is under
**System → Log** in the web interface; everything since boot, including crashes and the updater, is in
`sudo journalctl -u dotstage -f`.

## Display

| Problem | Fix |
|---|---|
| Flicker | See [Flicker](#flicker) below |
| Ghost pixels | Increase `matrix.gpio_slowdown` (Pi 3: 1–2, Pi 4: 2–4) |
| Colors swapped | `matrix.led_rgb_sequence`, e.g. `RBG` or `GBR` |
| Only every other row / wrong areas | Try `matrix.multiplexing`, `matrix.row_address_type`, `matrix.panel_type` (`FM6126A`) |
| Chained panels in the wrong order | `matrix.pixel_mapper_config`, e.g. `U-mapper`, `Rotate:180` |
| `snd_bcm2835` loaded / start aborts | The reboot after installing is missing |
| The matrix stays dark, the web interface works | Check the brightness in the top bar and **System → Schedule**: at 0 % Dotstage stops drawing. Hardware settings (size, mapping) only apply after **Restart** |
| The picture froze, then Dotstage restarted by itself | The watchdog restarts it about 2 minutes after the picture or the web server hangs. `journalctl -u dotstage` shows what every thread was doing (`Fatal Python error: Aborted`); often a mod. Please report it with these lines |
| Picture is shifted or doubled on a 64×64 panel | Check rows/columns (64/64) and the GPIO mapping, then try `matrix.row_address_type` and `matrix.multiplexing` |

## Flicker

Work through these in order and change one thing at a time. The settings are under
**System → Display → Matrix hardware** and need a restart of Dotstage.

1. **Power.** **System → Maintenance → RAM and CPU** says whether the Pi's supply dropped too low since
   Dotstage started. If it did, use a stronger supply or a shorter, thicker cable. The Pi can't see the
   panel's supply: if bright scenes flicker more than dark ones, check that one and its cables
   ([Power](../getting-started/hardware.md#power)).
2. **OS tuning.** One core should be marked *Matrix* in the same place. If none is, run the installer again
   and tick `isolcpus` and `governor`
   ([OS tuning](../getting-started/install-on-raspberry-pi-os.md#os-tuning)).
3. **GPIO slowdown.** Raise it by one (Pi 3: 1–2, Pi 4: 2–4).
4. **Refresh limit.** If it flickers more while the Pi is busy, the refresh rate is varying. A limit it can
   always reach keeps it even: start with 100 Hz, and go higher if the whole picture shimmers. Fewer **PWM bits**
   (e.g. 9 instead of 11) make each refresh faster but show fewer color shades.
5. **Optimized kernel, for experts.** The matrix library has a
   [guide](https://github.com/hzeller/rpi-rgb-led-matrix/tree/master/optimized-kernel) for a kernel that
   disturbs the refresh less. Dotstage neither installs nor tests it: it comes from a third party, a system
   update can replace it, and Wi-Fi may stop working. Back up the SD card first.

## Web interface and network

| Problem | Fix |
|---|---|
| UI not reachable | `journalctl -u dotstage`; without the `port80` option it runs on port 8080 |
| `dotstage.local` doesn't open | Use the IP address instead: the matrix shows it for a few seconds after every boot and network change (**System → Wi-Fi → Show the IP address**). The name only works if you set the hostname to `dotstage` |
| Forgot the password | `sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage set-password`, then `sudo chown -R dotstage: /var/lib/dotstage && sudo systemctl restart dotstage`. Until the restart the old password still works |
| The page says "Web UI not built" | You installed from a Git checkout (`--local`, `--branch`); the built interface isn't in the repository. Build it first (`cd web && npm ci && npm run build`) or install a release, see [Install on Raspberry Pi OS](../getting-started/install-on-raspberry-pi-os.md#options) |
| System → Wi-Fi says *Not authorized* / *Insufficient privileges* | The installer option `wifi` is missing, or polkit is not installed: run `sudo /opt/dotstage/current/src/scripts/install.sh` and tick `wifi`. Check with `sudo -u dotstage nmcli general permissions` (the `settings.modify` lines must say `yes`) |
| Phone joins the setup hotspot but gets no IP address | The firewall was set up before the hotspot existed: `sudo ufw allow in on wlan0 to any port 67 proto udp` and `sudo ufw allow in on wlan0 to any port 53` (or run the installer again with `firewall` ticked) |
| Setup hotspot does not appear | `journalctl -u dotstage \| grep wifi`; `nmcli connection show dotstage-hotspot` |

## Updates

| Problem | Fix |
|---|---|
| Updater reports errors | Status in the UI, `journalctl -u dotstage-update`; private repo → check the token |
| An update from a version before 0.8.1 fails at `pip install` with `SSLError` for piwheels | See [Upgrading from Pyxel](../using/upgrading-from-pyxel.md#update-fails-with-sslerror-for-piwheels) |

## Data sources

| Problem | Fix |
|---|---|
| A service shows an error | The Services page shows the message on the service; the display keeps the last values and the next attempts follow after 30 seconds, then at growing gaps up to the `interval`. **Fetch now** retries at once |
| A service can't reach `something.local` that works on your PC | See [Local names and certificates](#local-names-and-certificates) below |
| A service reports `CERTIFICATE_VERIFY_FAILED` | See [Local names and certificates](#local-names-and-certificates) below |

The matrix options correspond to the library's `--led-*` options; its
[README](https://github.com/hzeller/rpi-rgb-led-matrix#changing-parameters-via-command-line-flags)
explains them in detail. Hardware settings only take effect after restarting Dotstage.

## Local names and certificates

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
