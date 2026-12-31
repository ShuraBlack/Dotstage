# Network, HTTPS and phone app

For anyone taking the display to another place, wanting an encrypted connection, or using the web
interface on a phone. At the end the Pi finds its networks by itself, can be set up through its own
hotspot, serves the web interface over HTTPS if you want, and sits on your phone's home screen.

The web interface is made for your home network; don't forward its port to the internet (see
[Security](../../SECURITY.md)). For remote access use a VPN such as WireGuard or Tailscale.

## Wi-Fi away from home

**System → Wi-Fi** shows the connection and the saved networks; add one (search or by name) or
switch to it there. Saved networks are joined automatically wherever they are in reach, so add
your phone's hotspot or a friend's Wi-Fi before you leave.

- **IP address on the matrix:** after a reboot and whenever the network changes, the matrix shows
  the network name and address for a few seconds. Turn off **Show the IP address** under
  System → Wi-Fi.
- **Setup hotspot:** if no known network is in reach for a minute, Dotstage opens its own Wi-Fi
  `Dotstage-<hostname>` (cut to 16 characters, e.g. `Dotstage-dotstag`) and shows a QR code on the matrix (name, password and `http://10.42.0.1` scroll
  next to it). Scan it with the phone, open `http://10.42.0.1`, log in and pick the network under
  System → Wi-Fi; the matrix then shows the new address. The password is made once per device and
  is also shown under System → Wi-Fi. With nobody on the hotspot, Dotstage closes it every 5 minutes
  and tries the known networks again (e.g. after a power cut at home, when the router boots slower
  than the Pi). Even with a phone on it, it closes after 15 minutes for a minute, so a phone that
remembers the hotspot can't keep the Pi off your network; a cable that gets plugged in closes it at
once. Without `dnsmasq-base` Dotstage doesn't open it (phones would get no address). Turn it off with
**Setup hotspot**.

Scenes can show the connection with `{wifi.ssid}`, `{wifi.ip}`, `{wifi.network}` (the network name, `LAN`
on a cable) and `{wifi.mode}` (`wifi`, `ethernet`, `hotspot` or `offline`). The setup and IP screens
can be redesigned under System → **Screens** (see [Screens](playlist.md#screens-boot-notification-update-wi-fi-idle)).

This needs NetworkManager (Raspberry Pi OS Bookworm or newer) and the installer option `wifi`.
Phones may warn that the hotspot has no internet: stay connected anyway. While the brightness
schedule has the display off, the QR code can't be seen either.

## HTTPS

**System → Display & server → Server → HTTPS** (then restart) serves the web UI encrypted on port 443 (8443 without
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
certificate and key instead; the files must be readable by the `dotstage` user and not lie under `/home` or `/root`, which the service can't see. If HTTPS cannot start
(port taken, missing files), Dotstage stays on HTTP and System shows why.

## On the phone as an app

The web UI is a PWA. **iPhone (Safari):** Share → *Add to Home Screen*; it opens fullscreen
like an app (log in once, it keeps its own cookies). **Android (Chrome):** menu → *Add to Home
screen*. Chrome only installs a real app (own window, no address bar) over HTTPS; over plain
`http://` in the home network it adds a shortcut that opens in a browser tab. A workaround for
your own phone: `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, enter
the Pi's address exactly as you open it (e.g. `http://dotstage.local`), restart Chrome, then add it.
