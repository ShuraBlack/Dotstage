#!/usr/bin/env bash
# Dotstage installer for Raspberry Pi OS Lite 64-bit (Bookworm/Trixie), Pi 3 / Zero 2 W / 4 / 5.
#
#   curl -sSL https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/scripts/install.sh | sudo bash
#   sudo ./scripts/install.sh --local        # from a git checkout on the Pi
#   sudo ./scripts/install.sh --uninstall
#
# Safe to run again: it updates Dotstage and re-applies OS settings without duplicating them.
set -euo pipefail

PYXEL_REPO="${PYXEL_REPO:-ShuraBlack/Dotstage}"
PYXEL_PASSWORD="${PYXEL_PASSWORD:-}"
RGBMATRIX_REPO="https://github.com/hzeller/rpi-rgb-led-matrix.git"
RGBMATRIX_COMMIT="a8dd6854580b7e2b18d0f697cec94415dd8824cd"  # pinned: upstream is barely maintained
PREFIX=/opt/pyxel
DATA=/var/lib/pyxel
SVC_USER=pyxel
STATE="$PREFIX/install.state"
TOKEN_FILE=/etc/pyxel/github-token
MARK_BEGIN="# >>> pyxel >>>"
MARK_END="# <<< pyxel <<<"
DISABLED="#pyxel-disabled# "
ISOL="isolcpus=domain,managed_irq,3 nohz_full=3 rcu_nocbs=3 irqaffinity=0,1,2"
OPTIONAL_SERVICES="bluetooth hciuart triggerhappy ModemManager cups cups-browsed"
POLKIT_RULE=/etc/polkit-1/rules.d/50-pyxel-network.rules

SOURCE=release
BRANCH=main
UNATTENDED=0
ACTION=install
SKIP_OS=0
RECONFIGURE=0
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo .)"

usage() {
  cat <<EOF
Usage: install.sh [options]
  --local           install from the checkout containing this script
  --branch NAME     install from a branch snapshot (no prebuilt web UI)
  --repo OWNER/NAME GitHub repository (default: $PYXEL_REPO)
                    private fork: export GITHUB_TOKEN=... (or you will be asked)
  --yes             unattended, accept all defaults
  --skip-os         do not change OS settings
  --reconfigure     ask for matrix settings even if settings.json exists
  --uninstall       remove Dotstage and revert OS changes
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --local) SOURCE=local ;;
    --branch) SOURCE=branch; BRANCH="$2"; shift ;;
    --repo) PYXEL_REPO="$2"; shift ;;
    --yes|-y) UNATTENDED=1 ;;
    --skip-os) SKIP_OS=1 ;;
    --reconfigure) RECONFIGURE=1 ;;
    --uninstall) ACTION=uninstall ;;
    -h|--help) usage; exit 0 ;;
    *) usage; exit 1 ;;
  esac
  shift
done

log() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }
# Raspberry Pi OS adds piwheels as an extra index in /etc/pip.conf and it sometimes drops connections:
# run a pip command again with PyPI only
pip_retry() {
  "$@" || { warn "pip failed, retrying with PyPI only (ignoring /etc/pip.conf)"; PIP_CONFIG_FILE=/dev/null "$@"; }
}

interactive() { [[ $UNATTENDED -eq 0 ]] && { true </dev/tty; } 2>/dev/null; }
has_whiptail() { command -v whiptail >/dev/null; }

# ask_yesno "question" yes|no
ask_yesno() {
  if ! interactive; then [[ $2 == yes ]]; return; fi
  if has_whiptail; then
    local def=(); [[ $2 == no ]] && def=(--defaultno)
    whiptail --title Dotstage "${def[@]}" --yesno "$1" 14 74 </dev/tty >/dev/tty
  else
    local a; read -r -p "$1 [$2] " a </dev/tty; a="${a:-$2}"; [[ $a =~ ^[YyJj] ]]
  fi
}

# ask_input "question" default -> stdout
ask_input() {
  if ! interactive; then echo "$2"; return; fi
  if has_whiptail; then
    whiptail --title Dotstage --inputbox "$1" 10 74 "$2" 3>&1 1>/dev/tty 2>&3 </dev/tty
  else
    local a; read -r -p "$1 [$2] " a </dev/tty; echo "${a:-$2}"
  fi
}

ask_password() {
  if has_whiptail; then
    whiptail --title Dotstage --passwordbox "$1" 10 74 3>&1 1>/dev/tty 2>&3 </dev/tty
  else
    local a; read -r -s -p "$1 " a </dev/tty; echo >/dev/tty; echo "$a"
  fi
}

# ask_checklist "text" tag "label" on|off ... -> selected tags on stdout
ask_checklist() {
  local text="$1"; shift
  if ! interactive || ! has_whiptail; then
    local out=()
    while [[ $# -gt 0 ]]; do
      if interactive; then ask_yesno "$2?" "$([[ $3 == on ]] && echo yes || echo no)" && out+=("$1")
      elif [[ $3 == on ]]; then out+=("$1"); fi
      shift 3
    done
    echo "${out[*]}"; return
  fi
  whiptail --title Dotstage --separate-output --checklist "$text" 20 78 10 "$@" \
    3>&1 1>/dev/tty 2>&3 </dev/tty | tr '\n' ' '
}

state_set() { mkdir -p "$PREFIX"; touch "$STATE"; sed -i "/^$1=/d" "$STATE"; echo "$1=$2" >>"$STATE"; }
state_get() { [[ -f $STATE ]] && sed -n "s/^$1=//p" "$STATE" | tail -1 || true; }

detect_system() {
  [[ $EUID -eq 0 ]] || die "Please run with sudo."
  MODEL="$(tr -d '\0' </proc/device-tree/model 2>/dev/null || echo unknown)"
  [[ $MODEL == Raspberry\ Pi* ]] || warn "Not a Raspberry Pi ($MODEL). Matrix output will not work."
  [[ $(uname -m) == aarch64 ]] || die "64-bit Raspberry Pi OS (aarch64) is required."
  # shellcheck disable=SC1091
  . /etc/os-release
  case "${VERSION_CODENAME:-}" in
    bookworm|trixie) ;;
    *) warn "Untested OS release '${VERSION_CODENAME:-?}'. Bookworm or Trixie is recommended." ;;
  esac
  BOOT=/boot/firmware; [[ -f $BOOT/config.txt ]] || BOOT=/boot
  CONFIG_TXT="$BOOT/config.txt"; CMDLINE_TXT="$BOOT/cmdline.txt"
  # presets for unattended installs (ready-made images): PYXEL_ROWS=32 etc., see docs/image.md
  if [[ -f $BOOT/pyxel.conf ]]; then
    log "Reading presets from $BOOT/pyxel.conf"
    # shellcheck disable=SC1091
    . "$BOOT/pyxel.conf"
  fi
  case "$MODEL" in
    *"Pi 5"*) SLOWDOWN=null ;;
    *"Pi 4"*|*"Compute Module 4"*) SLOWDOWN=4 ;;
    *) SLOWDOWN=2 ;;
  esac
  log "Detected: $MODEL, $(nproc) cores, boot dir $BOOT"
}

install_packages() {
  log "Installing system packages"
  apt-get update -q
  # python3-pil: the matrix bindings compile against its Imaging.h, so Dotstage's venv must use this
  # exact Pillow at runtime too (venv with --system-site-packages, see install_release)
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    git curl ca-certificates openssl python3-venv python3-dev python3-pil build-essential cmake whiptail
  if ! command -v ffmpeg >/dev/null && ask_yesno "Install ffmpeg for video playback (~100 MB)?" yes; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends ffmpeg
  fi
}

create_user_and_dirs() {
  id "$SVC_USER" &>/dev/null || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$SVC_USER"
  mkdir -p "$PREFIX/releases" "$PREFIX/wheels" "$PREFIX/vendor" "$DATA/assets/fonts"
  # code stays root-owned (the service starts as root); only data is writable by the pyxel user
  chown -R "$SVC_USER:$SVC_USER" "$DATA"
}

build_rgbmatrix() {
  local vendor="$PREFIX/vendor/rpi-rgb-led-matrix"
  if [[ $(cat "$PREFIX/wheels/.commit" 2>/dev/null) == "$RGBMATRIX_COMMIT" ]] && ls "$PREFIX"/wheels/rgbmatrix-*.whl &>/dev/null; then
    log "rgbmatrix wheel is up to date"
  else
    log "Building rpi-rgb-led-matrix ($RGBMATRIX_COMMIT), this takes a few minutes on a Pi 3"
    [[ -d $vendor/.git ]] || git clone -q "$RGBMATRIX_REPO" "$vendor"
    git -C "$vendor" fetch -q origin
    git -C "$vendor" checkout -q "$RGBMATRIX_COMMIT"
    local tmp; tmp="$(mktemp -d)"
    python3 -m venv "$tmp/venv"
    pip_retry "$tmp/venv/bin/pip" install -q --upgrade pip
    rm -f "$PREFIX"/wheels/rgbmatrix-*.whl
    pip_retry "$tmp/venv/bin/pip" wheel -q --no-deps -w "$PREFIX/wheels" "$vendor"
    rm -rf "$tmp"
    echo "$RGBMATRIX_COMMIT" >"$PREFIX/wheels/.commit"
  fi
  # the vendor checkout stays on disk: it is the GPL source for the compiled library
  cp -n "$vendor"/fonts/*.bdf "$DATA/assets/fonts/" 2>/dev/null || true
  chown -R "$SVC_USER:$SVC_USER" "$DATA/assets"
}

# GitHub API with optional token (needed while the repo is private)
gh_curl() {
  local auth=()
  [[ -n ${GITHUB_TOKEN:-} ]] && auth=(-H "Authorization: Bearer $GITHUB_TOKEN")
  curl -fsSL "${auth[@]}" -H "Accept: ${2:-application/vnd.github+json}" "$1"
}

# prints "<tag> <tarball api url> <sha256 api url>" of the latest release
latest_release() {
  gh_curl "https://api.github.com/repos/$PYXEL_REPO/releases/latest" 2>/dev/null | python3 -c '
import json, sys
d = json.load(sys.stdin)
v = d["tag_name"].removeprefix("v")
a = {x["name"]: x["url"] for x in d.get("assets", [])}
print(d["tag_name"], a[f"dotstage-{v}.tar.gz"], a[f"dotstage-{v}.tar.gz.sha256"])' 2>/dev/null
}

fetch_pyxel() {
  WORK="$(mktemp -d)"
  if [[ $SOURCE == local ]]; then
    SRC_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
    [[ -f $SRC_DIR/pyproject.toml ]] || die "--local: $SRC_DIR is not a Dotstage checkout"
    VERSION="local-$(git -C "$SRC_DIR" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M)"
    return
  fi
  GITHUB_TOKEN="${GITHUB_TOKEN:-$(cat "$TOKEN_FILE" 2>/dev/null || true)}"
  if ! gh_curl "https://api.github.com/repos/$PYXEL_REPO" >/dev/null 2>&1; then
    interactive || die "Cannot access $PYXEL_REPO. Private repo? Set GITHUB_TOKEN=..."
    GITHUB_TOKEN="$(ask_password "Cannot access $PYXEL_REPO. If it is private, enter a GitHub token with read access (contents):")"
    gh_curl "https://api.github.com/repos/$PYXEL_REPO" >/dev/null || die "Still no access to $PYXEL_REPO"
  fi
  if [[ -n ${GITHUB_TOKEN:-} ]]; then  # the root updater needs it later, too
    install -d -m 700 "$(dirname "$TOKEN_FILE")"
    (umask 077; printf '%s
' "$GITHUB_TOKEN" >"$TOKEN_FILE")
  fi
  if [[ $SOURCE == release ]]; then
    local tag tar_url sha_url
    if read -r tag tar_url sha_url < <(latest_release); then
      VERSION="${tag#v}"
      log "Downloading Dotstage $VERSION"
      gh_curl "$tar_url" application/octet-stream >"$WORK/pyxel.tar.gz"
      gh_curl "$sha_url" application/octet-stream >"$WORK/pyxel.tar.gz.sha256"
      (cd "$WORK" && echo "$(cut -d' ' -f1 pyxel.tar.gz.sha256)  pyxel.tar.gz" | sha256sum -c --quiet)         || die "Checksum mismatch for the release download"
      mkdir "$WORK/src" && tar -xzf "$WORK/pyxel.tar.gz" -C "$WORK/src" --strip-components=1
      SRC_DIR="$WORK/src"
      return
    fi
    warn "No release found for $PYXEL_REPO, installing branch '$BRANCH' instead (web UI not prebuilt)"
  fi
  VERSION="$BRANCH-$(date +%Y%m%d%H%M)"
  gh_curl "https://api.github.com/repos/$PYXEL_REPO/tarball/$BRANCH" >"$WORK/src.tar.gz"
  mkdir "$WORK/src" && tar -xzf "$WORK/src.tar.gz" -C "$WORK/src" --strip-components=1
  SRC_DIR="$WORK/src"
}

install_release() {
  local rel="$PREFIX/releases/$VERSION"
  log "Installing Dotstage $VERSION to $rel"
  rm -rf "$rel"; mkdir -p "$rel/src"
  tar -C "$SRC_DIR" --exclude=.git --exclude=.venv --exclude=node_modules --exclude=data -cf - . \
    | tar -C "$rel/src" -xf -
  python3 -m venv --system-site-packages "$rel/venv"  # system Pillow, matching the rgbmatrix build
  pip_retry "$rel/venv/bin/pip" install -q --upgrade pip
  pip_retry "$rel/venv/bin/pip" install -q "$PREFIX"/wheels/rgbmatrix-*.whl "$rel/src"
  if [[ ! -f $rel/src/src/dotstage/web/dist/index.html ]]; then
    warn "Web UI is not built in this source. Build it on your PC (cd web && npm ci && npm run build)"
    warn "and copy src/dotstage/web/dist to the Pi before running --local, or install a release."
  fi
  local prev; prev="$(readlink "$PREFIX/current" 2>/dev/null || true)"
  [[ -n $prev && $prev != "$rel" ]] && state_set previous "$prev"
  ln -sfn "$rel" "$PREFIX/current.new" && mv -T "$PREFIX/current.new" "$PREFIX/current"
  rm -rf "$WORK"
  # keep the current and the previous release (for rollback), drop older ones
  local keep_prev; keep_prev="$(state_get previous)"
  for d in "$PREFIX"/releases/*; do
    [[ $d == "$rel" || $d == "$keep_prev" ]] || rm -rf "$d"
  done
}

pyxel_cli() { "$PREFIX/current/venv/bin/python" -m dotstage --data "$DATA" "$@"; }

configure() {
  if [[ ! -f $DATA/settings.json || $RECONFIGURE -eq 1 ]]; then
    log "Matrix setup (can be changed later in the web UI)"
    local rows cols chain parallel mapping slowdown
    rows="$(ask_input "Rows per panel" "${PYXEL_ROWS:-32}")"
    cols="$(ask_input "Columns per panel" "${PYXEL_COLS:-64}")"
    chain="$(ask_input "Panels per chain (--led-chain)" "${PYXEL_CHAIN:-1}")"
    parallel="$(ask_input "Parallel chains 1-3 (--led-parallel)" "${PYXEL_PARALLEL:-1}")"
    mapping="$(ask_input "GPIO mapping: regular, adafruit-hat, adafruit-hat-pwm, compute-module" "${PYXEL_MAPPING:-regular}")"
    slowdown="$(ask_input "GPIO slowdown (Pi 3: 2, Pi 4: 4, Pi 5: null)" "${PYXEL_SLOWDOWN:-$SLOWDOWN}")"
    pyxel_cli config matrix.rows="$rows" matrix.cols="$cols" matrix.chain_length="$chain" \
      matrix.parallel="$parallel" matrix.hardware_mapping="$mapping" matrix.gpio_slowdown="$slowdown" \
      >/dev/null
  fi
  if ! grep -q '"password_hash": "scrypt' "$DATA/settings.json" 2>/dev/null; then
    local pw=""
    if [[ ${#PYXEL_PASSWORD} -ge 6 ]]; then
      pw="$PYXEL_PASSWORD"
    elif interactive; then
      while [[ ${#pw} -lt 6 ]]; do pw="$(ask_password "Web UI admin password (min. 6 characters)")"; done
    else
      pw="$(head -c 12 /dev/urandom | base64 | tr -d '/+=' | head -c 12)"
      log "Generated web UI password: $pw"
    fi
    printf '%s\n' "$pw" | pyxel_cli set-password
    # do not leave the password readable on the FAT boot partition
    if [[ -f $BOOT/pyxel.conf ]]; then sed -i "s/^PYXEL_PASSWORD=.*/PYXEL_PASSWORD=/" "$BOOT/pyxel.conf"; fi
  fi
  chown -R "$SVC_USER:$SVC_USER" "$DATA"
}

# --- OS tuning ----------------------------------------------------------------------
comment_out() { sed -i -E "s|^([[:space:]]*$1)|$DISABLED\1|" "$2"; }

tune_os() {
  local opts=""
  local isol_default=off; [[ $(nproc) -ge 4 ]] && isol_default=on
  opts="$(ask_checklist "OS optimizations (on-board sound is always disabled, the matrix library requires it):" \
    onewire "Disable 1-Wire (uses a matrix GPIO pin)" on \
    isolcpus "Reserve CPU core 3 for the matrix refresh (4-core Pis)" "$isol_default" \
    governor "CPU governor 'performance' (steadier refresh)" on \
    bluetooth "Disable Bluetooth" on \
    services "Disable unneeded services ($OPTIONAL_SERVICES)" on \
    port80 "Allow the web UI on port 80 without root" on \
    wifi "Wi-Fi from the web UI + setup hotspot when no known network" on \
    firewall "Firewall (ufw): only SSH, the web UI and mDNS reachable" off \
    ntp "Disable NTP time sync (less flicker, but clocks drift!)" off)"
  if ! interactive && [[ -n ${PYXEL_OS_OPTIONS+x} ]]; then opts="$PYXEL_OS_OPTIONS"; fi
  log "Applying OS settings: sound ${opts}"
  [[ -f $CONFIG_TXT.pyxel-orig ]] || cp "$CONFIG_TXT" "$CONFIG_TXT.pyxel-orig"
  [[ -f $CMDLINE_TXT.pyxel-orig ]] || cp "$CMDLINE_TXT" "$CMDLINE_TXT.pyxel-orig"
  local before; before="$(cat "$CONFIG_TXT" "$CMDLINE_TXT")"

  sed -i "/^$MARK_BEGIN\$/,/^$MARK_END\$/d" "$CONFIG_TXT"
  comment_out "dtparam=audio=on" "$CONFIG_TXT"
  local block="[all]"$'\n'"dtparam=audio=off"
  if [[ " $opts " == *" onewire "* ]]; then comment_out "dtoverlay=w1-gpio" "$CONFIG_TXT"; fi
  if [[ " $opts " == *" bluetooth "* ]]; then block+=$'\n'"dtoverlay=disable-bt"; fi
  printf '%s\n%s\n%s\n' "$MARK_BEGIN" "$block" "$MARK_END" >>"$CONFIG_TXT"
  echo "blacklist snd_bcm2835" >/etc/modprobe.d/pyxel-blacklist.conf

  sed -i "s| $ISOL||" "$CMDLINE_TXT"
  if [[ " $opts " == *" isolcpus "* ]]; then sed -i "1 s|\$| $ISOL|" "$CMDLINE_TXT"; fi

  if [[ " $opts " == *" governor "* ]]; then
    cat >/etc/systemd/system/pyxel-cpu-performance.service <<'EOF'
[Unit]
Description=Dotstage: CPU governor performance
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done'
[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload; systemctl enable --now pyxel-cpu-performance.service
  fi

  if [[ " $opts " == *" services "* || " $opts " == *" bluetooth "* ]]; then
    local disabled=""
    for s in $OPTIONAL_SERVICES; do
      [[ " $opts " == *" services "* ]] || [[ $s == bluetooth || $s == hciuart ]] || continue
      if systemctl is-enabled "$s" &>/dev/null; then systemctl disable --now "$s" &>/dev/null || true; disabled+="$s "; fi
    done
    state_set disabled_services "$(state_get disabled_services) $disabled"
  fi

  if [[ " $opts " == *" port80 "* ]]; then
    echo "net.ipv4.ip_unprivileged_port_start=80" >/etc/sysctl.d/99-pyxel.conf
    sysctl -q -p /etc/sysctl.d/99-pyxel.conf
    pyxel_cli config web_port=80 https_port=443 >/dev/null
  else
    rm -f /etc/sysctl.d/99-pyxel.conf
    pyxel_cli config web_port=8080 https_port=8443 >/dev/null
  fi

  if [[ " $opts " == *" wifi "* ]]; then setup_wifi_access; else remove_wifi_access; fi

  if [[ " $opts " == *" firewall "* ]]; then setup_firewall; fi

  if [[ " $opts " == *" ntp "* ]]; then timedatectl set-ntp false; state_set ntp_disabled 1; fi

  [[ "$(cat "$CONFIG_TXT" "$CMDLINE_TXT")" == "$before" ]] || REBOOT=1
  if lsmod | grep -q '^snd_bcm2835'; then REBOOT=1; fi
}

# Lets the pyxel user manage networks via NetworkManager (polkit): saved Wi-Fi networks in the web
# UI and the setup hotspot (see pyxel/wifi.py). Reading the network state needs no rights.
setup_wifi_access() {
  if ! command -v nmcli >/dev/null; then
    warn "NetworkManager (nmcli) not found: Wi-Fi management and the setup hotspot stay off."
    pyxel_cli config wifi_hotspot=false >/dev/null
    return
  fi
  # polkitd: evaluates the rule below (Lite images may lack it; without it NetworkManager refuses every
  # change by non-root users); dnsmasq-base: DHCP/DNS for the hotspot; iw: counts the devices on it
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends polkitd dnsmasq-base iw
  mkdir -p "$(dirname "$POLKIT_RULE")"
  cat >"$POLKIT_RULE" <<'EOF'
// Dotstage: its service user may manage networks (saved Wi-Fi, setup hotspot) via NetworkManager
polkit.addRule(function (action, subject) {
  if (subject.user == "pyxel" && action.id.indexOf("org.freedesktop.NetworkManager.") == 0) {
    return polkit.Result.YES;
  }
});
EOF
  systemctl restart polkit 2>/dev/null || true  # picks the rule up right away
}

remove_wifi_access() {
  rm -f "$POLKIT_RULE"
  pyxel_cli config wifi_hotspot=false >/dev/null
}

# ufw: deny incoming except SSH (rate-limited), the web UI ports and mDNS (name.local); other
# services on this Pi (e.g. Pi-hole) need their own "ufw allow". Run after the port choice.
setup_firewall() {
  log "Setting up the firewall (ufw)"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q ufw
  local ssh_port web https
  ssh_port="$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}')"
  read -r web https < <(pyxel_cli config | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["web_port"], d["https_port"])')
  ufw default deny incoming >/dev/null
  ufw default allow outgoing >/dev/null
  ufw limit "${ssh_port:-22}/tcp" comment 'SSH' >/dev/null  # first, so an SSH session survives "enable"
  ufw allow "$web/tcp" comment 'Dotstage web UI' >/dev/null
  ufw allow "$https/tcp" comment 'Dotstage HTTPS' >/dev/null
  ufw allow 5353/udp comment 'mDNS (name.local)' >/dev/null
  # the setup hotspot hands out addresses and names to the phone that joins it
  ufw allow in on wlan0 to any port 67 proto udp comment 'Dotstage setup hotspot (DHCP)' >/dev/null
  ufw allow in on wlan0 to any port 53 comment 'Dotstage setup hotspot (DNS)' >/dev/null
  ufw --force enable >/dev/null
  state_set firewall "$web $https"
}

install_service() {
  state_set repo "$PYXEL_REPO"  # read by the root updater; deliberately not in settings.json
  if ask_yesno "Start Dotstage automatically at boot (systemd service)?" yes; then
    install -m 644 "$PREFIX/current/src/packaging/pyxel.service" /etc/systemd/system/pyxel.service
    for u in pyxel-update.service pyxel-update.path pyxel-update.timer; do
      install -m 644 "$PREFIX/current/src/packaging/$u" "/etc/systemd/system/$u"
    done
    local mode
    mode="$(ask_input "Automatic updates from GitHub releases: off, check (notify in UI), install" "${PYXEL_AUTO_UPDATE:-check}")"
    case "$mode" in off|check|install) ;; *) mode=check ;; esac
    pyxel_cli config auto_update="$mode" >/dev/null
    chown "$SVC_USER:$SVC_USER" "$DATA/settings.json"
    systemctl daemon-reload
    systemctl enable pyxel.service pyxel-update.path pyxel-update.timer
    systemctl start pyxel-update.path pyxel-update.timer
    if [[ ${REBOOT:-0} -eq 0 ]]; then systemctl restart pyxel.service; fi
  fi
}

uninstall() {
  [[ $EUID -eq 0 ]] || die "Please run with sudo."
  detect_system
  ask_yesno "Remove Dotstage and revert its OS changes?" yes || exit 0
  for u in pyxel.service pyxel-cpu-performance.service pyxel-update.path pyxel-update.timer pyxel-update.service; do
    systemctl disable --now "$u" &>/dev/null || true
    rm -f "/etc/systemd/system/$u"
  done
  rm -rf "$(dirname "$TOKEN_FILE")"
  systemctl daemon-reload
  sed -i "/^$MARK_BEGIN\$/,/^$MARK_END\$/d" "$CONFIG_TXT"
  sed -i "s|^$DISABLED||" "$CONFIG_TXT"
  sed -i "s| $ISOL||" "$CMDLINE_TXT"
  rm -f /etc/modprobe.d/pyxel-blacklist.conf /etc/sysctl.d/99-pyxel.conf
  for s in $(state_get disabled_services); do systemctl enable "$s" &>/dev/null || true; done
  if [[ -n $(state_get firewall) ]] && command -v ufw >/dev/null; then  # Dotstage's rules; ufw and SSH stay
    local web https; read -r web https <<<"$(state_get firewall)"
    for r in "$web/tcp" "$https/tcp" 5353/udp; do ufw delete allow "$r" >/dev/null || true; done
    ufw delete allow in on wlan0 to any port 67 proto udp >/dev/null || true
    ufw delete allow in on wlan0 to any port 53 >/dev/null || true
  fi
  [[ $(state_get ntp_disabled) == 1 ]] && timedatectl set-ntp true
  rm -f "$POLKIT_RULE"
  if command -v nmcli >/dev/null; then nmcli connection delete pyxel-hotspot &>/dev/null || true; fi
  rm -rf "$PREFIX"
  if ask_yesno "Also delete scenes, assets and settings in $DATA?" no; then
    rm -rf "$DATA"; userdel "$SVC_USER" &>/dev/null || true
  fi
  log "Dotstage removed. Reboot to apply the boot config changes."
}

main() {
  if [[ $ACTION == uninstall ]]; then uninstall; exit 0; fi
  detect_system
  REBOOT=0
  install_packages
  create_user_and_dirs
  build_rgbmatrix
  fetch_pyxel
  install_release
  configure
  if [[ $SKIP_OS -eq 0 ]]; then tune_os; fi
  chown -R "$SVC_USER:$SVC_USER" "$DATA"  # the CLI above ran as root
  install_service
  local port; port="$(pyxel_cli config | python3 -c 'import json,sys; print(json.load(sys.stdin)["web_port"])')"
  log "Done. Web UI: http://$(hostname).local:$port"
  if [[ $REBOOT -eq 1 ]]; then
    warn "A reboot is required for the OS changes."
    if ask_yesno "Reboot now?" no; then reboot; fi
  fi
}

main
