#!/usr/bin/env bash
# Build a ready-to-flash Dotstage SD card image from Raspberry Pi OS Lite (64-bit).
# Runs on a Linux PC (or WSL2) as root. Dotstage installs itself on the Pi's first boot
# (needs internet there: set Wi-Fi/SSH/user with Raspberry Pi Imager's OS customisation).
#
#   cd web && npm ci && npm run build && cd ..
#   sudo scripts/build-image.sh [--image raspios-lite-arm64.img.xz] [--conf my.conf] [--out pyxel.img]
set -euo pipefail

URL="https://downloads.raspberrypi.com/raspios_lite_arm64_latest"
IMAGE=""
CONF=""
OUT="pyxel.img"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --image) IMAGE="$2"; shift ;;
    --conf) CONF="$2"; shift ;;
    --out) OUT="$2"; shift ;;
    *) echo "usage: build-image.sh [--image FILE] [--conf FILE] [--out FILE]"; exit 1 ;;
  esac
  shift
done

die() { echo "error: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || die "run as root (needs losetup/mount)"
[[ -f $REPO_DIR/src/dotstage/web/dist/index.html ]] || die "build the web UI first: cd web && npm ci && npm run build"
for tool in losetup xz curl; do command -v "$tool" >/dev/null || die "$tool is missing"; done

WORK="$(mktemp -d)"
LOOP=""
cleanup() {
  umount "$WORK/boot" "$WORK/root" 2>/dev/null || true
  [[ -n $LOOP ]] && losetup -d "$LOOP" 2>/dev/null || true
  rm -rf "$WORK"
}
trap cleanup EXIT

if [[ -z $IMAGE ]]; then
  echo "Downloading Raspberry Pi OS Lite (64-bit)..."
  curl -fL -o "$WORK/os.img.xz" "$URL"
  IMAGE="$WORK/os.img.xz"
fi
echo "Writing $OUT..."
case "$IMAGE" in
  *.xz) xz -dc "$IMAGE" >"$OUT" ;;
  *) cp "$IMAGE" "$OUT" ;;
esac

LOOP="$(losetup -Pf --show "$OUT")"
mkdir -p "$WORK/boot" "$WORK/root"
mount "${LOOP}p1" "$WORK/boot"
mount "${LOOP}p2" "$WORK/root"

echo "Adding Dotstage..."
mkdir -p "$WORK/root/opt/pyxel-installer"
tar -C "$REPO_DIR" --exclude=.git --exclude=.venv --exclude=node_modules --exclude=data \
  --exclude='*.img' --exclude='*.img.xz' -cf - . | tar -C "$WORK/root/opt/pyxel-installer" -xf -
cp "${CONF:-$REPO_DIR/packaging/pyxel.conf.example}" "$WORK/boot/pyxel.conf"

cat >"$WORK/root/etc/systemd/system/pyxel-firstboot.service" <<'UNIT'
[Unit]
Description=Dotstage installation on first boot
After=network-online.target time-sync.target
Wants=network-online.target
ConditionPathExists=/opt/pyxel-installer

[Service]
Type=oneshot
# on failure the unit stays enabled and simply tries again on the next boot
ExecStart=/bin/bash -c '/opt/pyxel-installer/scripts/install.sh --local --yes >>/var/log/pyxel-firstboot.log 2>&1 && rm -rf /opt/pyxel-installer && systemctl disable pyxel-firstboot.service && systemctl reboot'
TimeoutStartSec=2h

[Install]
WantedBy=multi-user.target
UNIT
ln -sf /etc/systemd/system/pyxel-firstboot.service \
  "$WORK/root/etc/systemd/system/multi-user.target.wants/pyxel-firstboot.service"

sync
echo "Done: $OUT"
echo "Flash it with Raspberry Pi Imager (\"Use custom\"), set Wi-Fi/SSH in the OS customisation,"
echo "edit pyxel.conf on the boot partition, then boot. The first start takes 10-20 minutes on a Pi 3."
