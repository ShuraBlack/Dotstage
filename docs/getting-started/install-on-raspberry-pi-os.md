# Install on Raspberry Pi OS

For anyone with a Pi that already runs Raspberry Pi OS Lite (64-bit), or who prefers this to
[flashing the SD card image](flash-the-image.md). At the end Dotstage runs as a system service, starts
on boot and updates itself.

You need: the parts from [Hardware](hardware.md), wired up as in [Wiring](wiring.md); Raspberry Pi OS
Lite 64-bit (Bookworm or Trixie) with network access and SSH. Setting the hostname to `dotstage` in
Raspberry Pi Imager makes the web UI `http://dotstage.local`, which is what these docs use.

## Installer

On the Pi:

```sh
curl -sSL https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/scripts/install.sh | sudo bash
```

or from a Git checkout on the Pi: `sudo ./scripts/install.sh --local`.

The installer can be run any number of times (update, reconfiguration). It:

1. Checks: root, Pi model, 64-bit, OS version, boot path (`/boot/firmware` or `/boot`).
2. Installs packages: `git curl ca-certificates openssl python3-venv python3-dev python3-pil build-essential cmake whiptail`, optionally `ffmpeg` (video).
   The matrix bindings are compiled against the `Imaging.h` of `python3-pil`, so Dotstage's venv uses
   that system Pillow (`--system-site-packages`) instead of installing its own.
3. Creates the system user `dotstage` and the directories (see [Architecture](../extending/architecture.md#data-layout)).
4. Builds rpi-rgb-led-matrix at a **pinned commit** once as a Python wheel
   (Pi 3: a few minutes). The source code stays in `/opt/dotstage/vendor/` (GPL).
5. Installs Dotstage: the latest GitHub release, or the current checkout with `--local`.
6. Asks for the basic matrix settings and the admin password.
7. Applies OS tuning (checklist, see below).
8. Optionally installs the systemd service, the updater units and the update mode.

At the end it prints the address of the web UI and asks for a reboot if it changed the OS. Open
the address and continue with [First steps](first-steps.md).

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
| `--migrate` | Only rename an install from before the rename (Pyxel), as the updater does |

For unattended installs the installer reads `DOTSTAGE_*` variables from the environment (`sudo` drops exported
ones, so pass them along: `sudo DOTSTAGE_ROWS=64 bash …`) or from
`/boot/firmware/dotstage.conf` (template: [`packaging/dotstage.conf.example`](../../packaging/dotstage.conf.example), see [Configuration](../reference/configuration.md#dotstageconf)).

**Private fork:** to install from a private repo (`--repo`), the installer needs a token
(fine-grained, read access to *Contents*): `sudo GITHUB_TOKEN=... bash …`, or it asks for one.
It is stored readable by root only in `/etc/dotstage/github-token`; the updater uses it too.

**Web UI with `--local`:** the built interface is not stored in the repo. Either install a
release, or run `cd web && npm ci && npm run build` on your PC first and copy
`src/dotstage/web/dist` to the Pi as well.

## OS tuning

`config.txt` and `cmdline.txt` are backed up before any change (`*.dotstage-orig`). All changes
are marked and reverted by `--uninstall`. Running the installer again preselects your last choice and
takes back what you untick (only the firewall stays on: `sudo ufw disable`); ports you set yourself stay.

| Option | What | Why |
|---|---|---|
| *(always)* sound off | `dtparam=audio=off`, `blacklist snd_bcm2835` | Onboard sound uses the same hardware (PWM); otherwise the library refuses to start |
| `onewire` | comment out `dtoverlay=w1-gpio` | 1-Wire occupies a GPIO the matrix needs |
| `isolcpus` | `isolcpus=domain,managed_irq,3 nohz_full=3 rcu_nocbs=3 irqaffinity=0,1,2` | Core 3 belongs to the refresh thread alone → no flicker caused by other processes |
| `governor` | CPU governor `performance` (systemd oneshot) | Steady clock, more stable refresh rate |
| `bluetooth` | `dtoverlay=disable-bt`, services off | Saves CPU and interrupts |
| `services` | disable `triggerhappy ModemManager cups …` | Less background load |
| `port80` | `net.ipv4.ip_unprivileged_port_start=80` | The UI runs on port 80 after dropping privileges; otherwise on port 8080 |
| `wifi` | polkit rule `/etc/polkit-1/rules.d/50-dotstage-network.rules`, packages `polkitd dnsmasq-base iw` | Dotstage may manage Wi-Fi through NetworkManager: networks in the web UI, the setup hotspot. See [Wi-Fi away from home](../using/network-and-access.md#wi-fi-away-from-home) |
| `firewall` *(off)* | `ufw`: deny incoming, allow SSH (rate-limited), web port, HTTPS port, mDNS `5353/udp`, DHCP/DNS on `wlan0` for the setup hotspot | Only Dotstage and SSH reachable. Other services on the Pi (Pi-hole …) need their own `ufw allow`; after changing the web port under System: `sudo ufw allow <port>/tcp` |
| `ntp` *(off)* | Disable time synchronization | Less flicker, but clocks drift. Only for pure graphics displays |

A **reboot is required** after changes; the installer asks for it.
