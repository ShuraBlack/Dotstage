# Security

## Reporting a vulnerability

Please do **not** open a public issue. Use
[GitHub's private vulnerability reporting](https://github.com/ShuraBlack/Dotstage/security/advisories/new)
instead. You'll get an answer within a few days; fixes ship as a new release, which installed
Pis pick up through the updater.

Only the latest release gets security fixes.

## How Dotstage is meant to run

- The web interface is made for your **home network**. It speaks plain HTTP unless you turn on
  HTTPS (System → Display & server, see [Network, HTTPS and phone app](docs/using/network-and-access.md#https)),
  and it has a single admin password. Don't forward its port to the internet; use a VPN (e.g. WireGuard, Tailscale)
  for remote access.
- The webhook endpoints (`/api/notify`, `/api/vars`) accept the notify token instead of a login.
  Treat it like a password. If it leaks, clear it with
  `sudo /opt/dotstage/current/venv/bin/python -m dotstage --data /var/lib/dotstage config notify_token=`
  then `sudo chown -R dotstage: /var/lib/dotstage && sudo systemctl restart dotstage`; a new token is
  created on start.
- Mods are plain Python and run with Dotstage's rights. Only install mods you trust.
- OAuth tokens are stored in `/var/lib/dotstage/secrets.json`; API keys, passwords and client secrets of
  services in `/var/lib/dotstage/services.json`. Both files are readable only by the `dotstage` user, and
  these secrets are never sent back to the browser. iCal addresses are
  stored as normal settings, so treat a "secret iCal address" accordingly.
