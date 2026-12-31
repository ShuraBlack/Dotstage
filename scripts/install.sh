#!/usr/bin/env bash
# Dotstage installer for Raspberry Pi OS Lite 64-bit (Bookworm/Trixie), Pi 3 / Zero 2 W / 4 / 5.
#
#   curl -sSL https://raw.githubusercontent.com/ShuraBlack/Dotstage/main/scripts/install.sh | sudo bash
#   sudo ./scripts/install.sh --local        # from a git checkout on the Pi
#   sudo ./scripts/install.sh --uninstall
#
# Safe to run again: it updates Dotstage and re-applies OS settings without duplicating them.
set -euo pipefail

# PYXEL_*: the names from before the rename still work (see compat_vars)
DOTSTAGE_REPO="${DOTSTAGE_REPO:-${PYXEL_REPO:-ShuraBlack/Dotstage}}"
DOTSTAGE_PASSWORD="${DOTSTAGE_PASSWORD:-${PYXEL_PASSWORD:-}}"
RGBMATRIX_REPO="https://github.com/hzeller/rpi-rgb-led-matrix.git"
RGBMATRIX_COMMIT="a8dd6854580b7e2b18d0f697cec94415dd8824cd"  # pinned: upstream is barely maintained
PREFIX=/opt/dotstage
DATA=/var/lib/dotstage
SVC_USER=dotstage
STATE="$PREFIX/install.state"
TOKEN_FILE=/etc/dotstage/github-token
MARK_BEGIN="# >>> dotstage >>>"
MARK_END="# <<< dotstage <<<"
DISABLED="#dotstage-disabled# "
ISOL="isolcpus=domain,managed_irq,3 nohz_full=3 rcu_nocbs=3 irqaffinity=0,1,2"
OPTIONAL_SERVICES="bluetooth hciuart triggerhappy ModemManager cups cups-browsed"
POLKIT_RULE=/etc/polkit-1/rules.d/50-dotstage-network.rules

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
  --repo OWNER/NAME GitHub repository (default: $DOTSTAGE_REPO)
                    private fork: export GITHUB_TOKEN=... (or you will be asked)
  --yes             unattended, accept all defaults
  --skip-os         do not change OS settings
  --reconfigure     ask for matrix settings even if settings.json exists
  --uninstall       remove Dotstage and revert OS changes
  --migrate         only rename an install from before the rename (Pyxel), as the updater does
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --local) SOURCE=local ;;
    --branch) SOURCE=branch; BRANCH="$2"; shift ;;
    --repo) DOTSTAGE_REPO="$2"; shift ;;
    --yes|-y) UNATTENDED=1 ;;
    --skip-os) SKIP_OS=1 ;;
    --reconfigure) RECONFIGURE=1 ;;
    --uninstall) ACTION=uninstall ;;
    --migrate) ACTION=migrate; UNATTENDED=1 ;;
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

# ask_input "question" default -> stdout; Esc, Cancel or an empty field keep the default
# (whiptail exits non-zero on Esc, which under set -e ended the whole installer without a word)
ask_input() {
  if ! interactive; then echo "$2"; return; fi
  if has_whiptail; then
    local v
    v="$(whiptail --title Dotstage --inputbox "$1" 10 74 "$2" 3>&1 1>/dev/tty 2>&3 </dev/tty)" || v=""
    echo "${v:-$2}"
  else
    local a; read -r -p "$1 [$2] " a </dev/tty; echo "${a:-$2}"
  fi
}

ask_password() {
  if has_whiptail; then
    whiptail --title Dotstage --passwordbox "$1" 10 74 3>&1 1>/dev/tty 2>&3 </dev/tty || true  # Esc: empty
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
  local sel
  if sel="$(whiptail --title Dotstage --separate-output --checklist "$text" 20 78 10 "$@" \
      3>&1 1>/dev/tty 2>&3 </dev/tty)"; then
    echo "$sel" | tr '\n' ' '
    return
  fi
  local out=()  # Esc or Cancel: the preselected entries
  while [[ $# -gt 0 ]]; do [[ $3 == on ]] && out+=("$1"); shift 3; done
  echo "${out[*]}"
}

# presets and environment from before the rename: PYXEL_ROWS works like DOTSTAGE_ROWS
compat_vars() {
  local v new old
  for v in REPO PASSWORD ROWS COLS CHAIN PARALLEL MAPPING SLOWDOWN AUTO_UPDATE OS_OPTIONS; do
    new="DOTSTAGE_$v"; old="PYXEL_$v"
    if [[ -z ${!new:-} && -n ${!old:-} ]]; then printf -v "$new" '%s' "${!old}"; fi
  done
}

# Presets as plain KEY=VALUE lines. Not sourced: a password may contain spaces, $ or quotes. Around the whole
# value quotes are optional; without them " #" starts a comment
read_conf() {
  local line key value
  while IFS= read -r line || [[ -n $line ]]; do
    line="${line%$'\r'}"  # saved on Windows
    [[ $line =~ ^[[:space:]]*(export[[:space:]]+)?((DOTSTAGE|PYXEL)_[A-Z_]+|GITHUB_TOKEN)=(.*)$ ]] || continue
    key="${BASH_REMATCH[2]}"; value="${BASH_REMATCH[4]}"
    if [[ $value =~ ^\"(.*)\"[[:space:]]*([[:space:]]#.*)?$ || $value =~ ^\'(.*)\'[[:space:]]*([[:space:]]#.*)?$ ]]; then
      value="${BASH_REMATCH[1]}"
    else
      value="${value%%[[:space:]]#*}"
      value="${value%"${value##*[![:space:]]}"}"  # trailing spaces
    fi
    printf -v "$key" '%s' "$value"
  done <"$1"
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
  # presets for unattended installs (ready-made images): DOTSTAGE_ROWS=32 etc., see docs/reference/configuration.md
  CONF_FILE="$BOOT/dotstage.conf"
  [[ -f $CONF_FILE ]] || CONF_FILE="$BOOT/pyxel.conf"  # its name before the rename
  if [[ -f $CONF_FILE ]]; then
    log "Reading presets from $CONF_FILE"
    read_conf "$CONF_FILE"
  fi
  compat_vars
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
  # code stays root-owned (the service starts as root); only data is writable by the service user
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
  gh_curl "https://api.github.com/repos/$DOTSTAGE_REPO/releases/latest" 2>/dev/null | python3 -c '
import json, sys
d = json.load(sys.stdin)
v = d["tag_name"].removeprefix("v")
a = {x["name"]: x["url"] for x in d.get("assets", [])}
print(d["tag_name"], a[f"dotstage-{v}.tar.gz"], a[f"dotstage-{v}.tar.gz.sha256"])' 2>/dev/null
}

fetch_release() {
  WORK="$(mktemp -d)"
  if [[ $SOURCE == local ]]; then
    SRC_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
    [[ -f $SRC_DIR/pyproject.toml ]] || die "--local: $SRC_DIR is not a Dotstage checkout"
    if [[ -e $SRC_DIR/.git ]]; then
      VERSION="local-$(git -C "$SRC_DIR" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M)"
    else  # the SD card image: a release, so the updater can compare it with newer ones
      VERSION="$(sed -n 's/^__version__ = "\([^"]*\)".*/\1/p' "$SRC_DIR/src/dotstage/__init__.py")"
      [[ -n $VERSION ]] || die "--local: no version in $SRC_DIR/src/dotstage/__init__.py"
    fi
    return
  fi
  GITHUB_TOKEN="${GITHUB_TOKEN:-$(cat "$TOKEN_FILE" 2>/dev/null || true)}"
  if ! gh_curl "https://api.github.com/repos/$DOTSTAGE_REPO" >/dev/null 2>&1; then
    interactive || die "Cannot access $DOTSTAGE_REPO. Private repo? Set GITHUB_TOKEN=..."
    GITHUB_TOKEN="$(ask_password "Cannot access $DOTSTAGE_REPO. If it is private, enter a GitHub token with read access (contents):")"
    gh_curl "https://api.github.com/repos/$DOTSTAGE_REPO" >/dev/null || die "Still no access to $DOTSTAGE_REPO"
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
      gh_curl "$tar_url" application/octet-stream >"$WORK/dotstage.tar.gz"
      gh_curl "$sha_url" application/octet-stream >"$WORK/dotstage.tar.gz.sha256"
      (cd "$WORK" && echo "$(cut -d' ' -f1 dotstage.tar.gz.sha256)  dotstage.tar.gz" | sha256sum -c --quiet)         || die "Checksum mismatch for the release download"
      mkdir "$WORK/src" && tar -xzf "$WORK/dotstage.tar.gz" -C "$WORK/src" --strip-components=1
      SRC_DIR="$WORK/src"
      return
    fi
    warn "No release found for $DOTSTAGE_REPO, installing branch '$BRANCH' instead (web UI not prebuilt)"
  fi
  VERSION="$BRANCH-$(date +%Y%m%d%H%M)"
  gh_curl "https://api.github.com/repos/$DOTSTAGE_REPO/tarball/$BRANCH" >"$WORK/src.tar.gz"
  mkdir "$WORK/src" && tar -xzf "$WORK/src.tar.gz" -C "$WORK/src" --strip-components=1
  SRC_DIR="$WORK/src"
}

install_release() {
  local rel="$PREFIX/releases/$VERSION"
  log "Installing Dotstage $VERSION to $rel"
  # installed already (re-run): kept as .old until the new one is complete, and put back if that fails.
  # An .old found here is left from a run that was cut off: it is the good one
  if [[ -d $rel && ! -d $rel.old ]]; then mv "$rel" "$rel.old"; fi
  # shellcheck disable=SC2064  # expanded now: $rel is local
  if [[ -d $rel.old ]]; then trap "rm -rf '$rel'; mv '$rel.old' '$rel'" EXIT; fi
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
  trap - EXIT
  rm -rf "$WORK"
  # keep the current and the previous release (for rollback), drop older ones
  local keep_prev; keep_prev="$(state_get previous)"
  for d in "$PREFIX"/releases/*; do
    [[ $d == "$rel" || $d == "$keep_prev" ]] || rm -rf "$d"
  done
}

dotstage_cli() { "$PREFIX/current/venv/bin/python" -m dotstage --data "$DATA" "$@"; }

configure() {
  if [[ ! -f $DATA/settings.json || $RECONFIGURE -eq 1 ]]; then
    log "Matrix setup (can be changed later in the web UI)"
    local rows cols chain parallel mapping slowdown
    rows="$(ask_input "Rows per panel" "${DOTSTAGE_ROWS:-32}")"
    cols="$(ask_input "Columns per panel" "${DOTSTAGE_COLS:-64}")"
    chain="$(ask_input "Panels per chain (--led-chain)" "${DOTSTAGE_CHAIN:-1}")"
    parallel="$(ask_input "Parallel chains 1-3 (--led-parallel)" "${DOTSTAGE_PARALLEL:-1}")"
    mapping="$(ask_input "GPIO mapping: regular, adafruit-hat, adafruit-hat-pwm, compute-module" "${DOTSTAGE_MAPPING:-regular}")"
    slowdown="$(ask_input "GPIO slowdown (Pi 3: 2, Pi 4: 4, Pi 5: null)" "${DOTSTAGE_SLOWDOWN:-$SLOWDOWN}")"
    dotstage_cli config matrix.rows="$rows" matrix.cols="$cols" matrix.chain_length="$chain" \
      matrix.parallel="$parallel" matrix.hardware_mapping="$mapping" matrix.gpio_slowdown="$slowdown" \
      >/dev/null
  fi
  if ! grep -q '"password_hash": "scrypt' "$DATA/settings.json" 2>/dev/null; then
    local pw=""
    if [[ ${#DOTSTAGE_PASSWORD} -ge 6 ]]; then
      pw="$DOTSTAGE_PASSWORD"
    elif interactive; then
      while [[ ${#pw} -lt 6 ]]; do pw="$(ask_password "Web UI admin password (min. 6 characters)")"; done
    fi
    # unattended without a preset (ready-made image): the web UI's initial setup asks for it
    if [[ -n $pw ]]; then printf '%s\n' "$pw" | dotstage_cli set-password >/dev/null  # restarted below anyway
    else log "No web UI password yet: the first visit of the web UI sets it"; fi
    # do not leave the password readable on the FAT boot partition
    if [[ -f $CONF_FILE ]]; then sed -i -E "s/^([[:space:]]*(export[[:space:]]+)?(DOTSTAGE|PYXEL)_PASSWORD=).*/\1/" "$CONF_FILE"; fi
  fi
  chown -R "$SVC_USER:$SVC_USER" "$DATA"
}

# --- OS tuning ----------------------------------------------------------------------
comment_out() { sed -i -E "s|^([[:space:]]*$1)|$DISABLED\1|" "$2"; }

# preselection of an OS option: as chosen the last time, else the default given here
preset() {
  local last; last="$(state_get os_options)"
  if ! grep -q '^os_options=' "$STATE" 2>/dev/null; then echo "$2"
  elif [[ " $last " == *" $1 "* ]]; then echo on; else echo off; fi
}

enable_services() {  # the ones an earlier run disabled
  local s
  for s in $(state_get disabled_services); do systemctl enable "$s" &>/dev/null || true; done
}

web_ports() { dotstage_cli config | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["web_port"], d["https_port"])'; }

tune_os() {
  local opts="" had_firewall=off had_ntp=off
  if [[ -n $(state_get firewall) ]]; then had_firewall=on; fi
  if [[ $(state_get ntp_disabled) == 1 ]]; then had_ntp=on; fi
  local isol_default=off; [[ $(nproc) -ge 4 ]] && isol_default=on
  opts="$(ask_checklist "OS optimizations (on-board sound is always disabled, the matrix library requires it):" \
    onewire "Disable 1-Wire (uses a matrix GPIO pin)" "$(preset onewire on)" \
    isolcpus "Reserve CPU core 3 for the matrix refresh (4-core Pis)" "$(preset isolcpus "$isol_default")" \
    governor "CPU governor 'performance' (steadier refresh)" "$(preset governor on)" \
    bluetooth "Disable Bluetooth" "$(preset bluetooth on)" \
    services "Disable unneeded services ($OPTIONAL_SERVICES)" "$(preset services on)" \
    port80 "Allow the web UI on port 80 without root" "$(preset port80 on)" \
    wifi "Wi-Fi from the web UI + setup hotspot when no known network" "$(preset wifi on)" \
    firewall "Firewall (ufw): only SSH, the web UI and mDNS reachable" "$(preset firewall $had_firewall)" \
    ntp "Disable NTP time sync (less flicker, but clocks drift!)" "$(preset ntp $had_ntp)")"
  if ! interactive && [[ -n ${DOTSTAGE_OS_OPTIONS+x} ]]; then opts="$DOTSTAGE_OS_OPTIONS"; fi
  state_set os_options "$opts"
  log "Applying OS settings: sound ${opts}"
  [[ -f $CONFIG_TXT.dotstage-orig ]] || cp "$CONFIG_TXT" "$CONFIG_TXT.dotstage-orig"
  [[ -f $CMDLINE_TXT.dotstage-orig ]] || cp "$CMDLINE_TXT" "$CMDLINE_TXT.dotstage-orig"
  local before; before="$(cat "$CONFIG_TXT" "$CMDLINE_TXT")"

  sed -i "/^$MARK_BEGIN\$/,/^$MARK_END\$/d" "$CONFIG_TXT"
  sed -i "s|^$DISABLED||" "$CONFIG_TXT"  # from an earlier run: only what is chosen now stays off
  comment_out "dtparam=audio=on" "$CONFIG_TXT"
  local block="[all]"$'\n'"dtparam=audio=off"
  if [[ " $opts " == *" onewire "* ]]; then comment_out "dtoverlay=w1-gpio" "$CONFIG_TXT"; fi
  if [[ " $opts " == *" bluetooth "* ]]; then block+=$'\n'"dtoverlay=disable-bt"; fi
  printf '%s\n%s\n%s\n' "$MARK_BEGIN" "$block" "$MARK_END" >>"$CONFIG_TXT"
  echo "blacklist snd_bcm2835" >/etc/modprobe.d/dotstage-blacklist.conf

  sed -i "s| $ISOL||" "$CMDLINE_TXT"
  if [[ " $opts " == *" isolcpus "* ]]; then sed -i "1 s|\$| $ISOL|" "$CMDLINE_TXT"; fi

  if [[ " $opts " == *" governor "* ]]; then
    cat >/etc/systemd/system/dotstage-cpu-performance.service <<'EOF'
[Unit]
Description=Dotstage: CPU governor performance
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done'
[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload; systemctl enable --now dotstage-cpu-performance.service
  elif [[ -f /etc/systemd/system/dotstage-cpu-performance.service ]]; then
    systemctl disable dotstage-cpu-performance.service &>/dev/null || true
    rm -f /etc/systemd/system/dotstage-cpu-performance.service
    REBOOT=1
  fi

  enable_services
  state_set disabled_services ""
  if [[ " $opts " == *" services "* || " $opts " == *" bluetooth "* ]]; then
    local disabled=""
    for s in $OPTIONAL_SERVICES; do
      [[ " $opts " == *" services "* ]] || [[ $s == bluetooth || $s == hciuart ]] || continue
      if systemctl is-enabled "$s" &>/dev/null; then systemctl disable --now "$s" &>/dev/null || true; disabled+="$s "; fi
    done
    state_set disabled_services "$disabled"
  fi

  # ports set by hand stay, unless they need the right to use ports below 1024 that was just taken away
  local web https; read -r web https < <(web_ports)
  if [[ " $opts " == *" port80 "* ]]; then
    if [[ ! -f /etc/sysctl.d/99-dotstage.conf ]]; then  # just switched on
      if [[ $web == 8080 ]]; then dotstage_cli config web_port=80 >/dev/null; fi
      if [[ $https == 8443 ]]; then dotstage_cli config https_port=443 >/dev/null; fi
    fi
    echo "net.ipv4.ip_unprivileged_port_start=80" >/etc/sysctl.d/99-dotstage.conf
    sysctl -q -p /etc/sysctl.d/99-dotstage.conf
  else
    rm -f /etc/sysctl.d/99-dotstage.conf
    if [[ $web -lt 1024 ]]; then dotstage_cli config web_port=8080 >/dev/null; fi
    if [[ $https -lt 1024 ]]; then dotstage_cli config https_port=8443 >/dev/null; fi
  fi

  if [[ " $opts " == *" wifi "* ]]; then setup_wifi_access; else remove_wifi_access; fi

  if [[ " $opts " == *" firewall "* ]]; then setup_firewall
  elif [[ $had_firewall == on ]]; then warn "The firewall stays on. To turn it off: sudo ufw disable"; fi

  if [[ " $opts " == *" ntp "* ]]; then timedatectl set-ntp false; state_set ntp_disabled 1
  elif [[ $had_ntp == on ]]; then timedatectl set-ntp true; state_set ntp_disabled 0; fi

  [[ "$(cat "$CONFIG_TXT" "$CMDLINE_TXT")" == "$before" ]] || REBOOT=1
  if lsmod | grep -q '^snd_bcm2835'; then REBOOT=1; fi
}

# Lets the service user manage networks via NetworkManager (polkit): saved Wi-Fi networks in the web
# UI and the setup hotspot (see dotstage/wifi.py). Reading the network state needs no rights.
setup_wifi_access() {
  if ! command -v nmcli >/dev/null; then
    warn "NetworkManager (nmcli) not found: Wi-Fi management and the setup hotspot stay off."
    dotstage_cli config wifi_hotspot=false >/dev/null
    return
  fi
  # polkitd: evaluates the rule below (Lite images may lack it; without it NetworkManager refuses every
  # change by non-root users); dnsmasq-base: DHCP/DNS for the hotspot; iw: counts the devices on it
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends polkitd dnsmasq-base iw
  # just switched on (again): remove_wifi_access turned it off. Otherwise your choice in the web UI stays
  if [[ ! -f $POLKIT_RULE ]]; then dotstage_cli config wifi_hotspot=true >/dev/null; fi
  mkdir -p "$(dirname "$POLKIT_RULE")"
  cat >"$POLKIT_RULE" <<'EOF'
// Dotstage: its service user may manage networks (saved Wi-Fi, setup hotspot) via NetworkManager
polkit.addRule(function (action, subject) {
  if (subject.user == "dotstage" && action.id.indexOf("org.freedesktop.NetworkManager.") == 0) {
    return polkit.Result.YES;
  }
});
EOF
  systemctl restart polkit 2>/dev/null || true  # picks the rule up right away
}

remove_wifi_access() {
  rm -f "$POLKIT_RULE"
  dotstage_cli config wifi_hotspot=false >/dev/null
}

# ufw: deny incoming except SSH (rate-limited), the web UI ports and mDNS (name.local); other
# services on this Pi (e.g. Pi-hole) need their own "ufw allow". Run after the port choice.
setup_firewall() {
  log "Setting up the firewall (ufw)"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q ufw
  local ssh_port web https
  ssh_port="$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}')" || true  # fails while SSH is off
  read -r web https < <(web_ports)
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

install_units() {
  local u
  for u in dotstage.service dotstage-update.service dotstage-update.path dotstage-update.timer; do
    install -m 644 "$PREFIX/current/src/packaging/$u" "/etc/systemd/system/$u"
  done
  systemctl daemon-reload
  systemctl enable dotstage.service dotstage-update.path dotstage-update.timer
  systemctl start dotstage-update.path dotstage-update.timer
}

install_service() {
  state_set repo "$DOTSTAGE_REPO"  # read by the root updater; deliberately not in settings.json
  if ask_yesno "Start Dotstage automatically at boot (systemd service)?" yes; then
    install_units
    local mode saved  # running the installer again keeps the saved mode
    saved="$(sed -nE 's/.*"auto_update": "([a-z]+)".*/\1/p' "$DATA/settings.json" 2>/dev/null || true)"
    mode="$(ask_input "Automatic updates from GitHub releases: off, check (notify in UI), install" "${DOTSTAGE_AUTO_UPDATE:-${saved:-check}}")"
    case "$mode" in off|check|install) ;; *) mode=check ;; esac
    dotstage_cli config auto_update="$mode" >/dev/null
    chown "$SVC_USER:$SVC_USER" "$DATA/settings.json"
    if [[ ${REBOOT:-0} -eq 0 ]]; then systemctl restart dotstage.service; fi
  fi
}

# --- installs from before the rename (Pyxel, up to 0.8) ---------------------------------
# Moves /opt/pyxel, /var/lib/pyxel and /etc/pyxel to the new names and leaves a link at each old path
# (the venvs, the previous release for rollback and paths you entered keep working), renames the user
# "pyxel" (same UID, so file owners stay), the units and the OS files. Every step can run again, so
# the next run finishes a migration that stopped half-way. The /opt move and the old units go last:
# the updater (needs_migration in updater.py) and this script treat either as "not migrated yet".
needs_migration() {  # a link pyxel.service is the alias the migration leaves, not the old unit
  [[ -d /opt/pyxel && ! -L /opt/pyxel ]] || [[ -f /etc/systemd/system/pyxel.service && ! -L /etc/systemd/system/pyxel.service ]]
}

# move_with_link OLD NEW
move_with_link() {
  if [[ -d $1 && ! -L $1 && ! -e $2 ]]; then mv "$1" "$2" && ln -s "$2" "$1"; fi
}

migrate_from_pyxel() {
  needs_migration || return 0
  log "Renaming the Pyxel installation to Dotstage"
  local units=/etc/systemd/system enabled=0 cur f u
  if systemctl is-enabled pyxel.service &>/dev/null; then enabled=1; fi
  # not pyxel-update.service: the updater may be running this script from it
  systemctl stop pyxel.service pyxel-update.path pyxel-update.timer &>/dev/null || true

  if id pyxel &>/dev/null && ! id "$SVC_USER" &>/dev/null; then
    usermod -l "$SVC_USER" -d "$DATA" pyxel
    if getent group pyxel >/dev/null; then groupmod -n "$SVC_USER" pyxel; fi
  fi
  move_with_link /var/lib/pyxel "$DATA"
  move_with_link /etc/pyxel "$(dirname "$TOKEN_FILE")"

  if [[ -f /etc/modprobe.d/pyxel-blacklist.conf ]]; then
    mv /etc/modprobe.d/pyxel-blacklist.conf /etc/modprobe.d/dotstage-blacklist.conf
  fi
  if [[ -f /etc/sysctl.d/99-pyxel.conf ]]; then mv /etc/sysctl.d/99-pyxel.conf /etc/sysctl.d/99-dotstage.conf; fi
  if [[ -f $units/pyxel-cpu-performance.service ]]; then
    systemctl disable pyxel-cpu-performance.service &>/dev/null || true
    mv "$units/pyxel-cpu-performance.service" "$units/dotstage-cpu-performance.service"
    systemctl daemon-reload
    systemctl enable dotstage-cpu-performance.service &>/dev/null
  fi
  if [[ -f /etc/polkit-1/rules.d/50-pyxel-network.rules ]]; then
    sed 's/subject.user == "pyxel"/subject.user == "dotstage"/' /etc/polkit-1/rules.d/50-pyxel-network.rules >"$POLKIT_RULE"
    rm /etc/polkit-1/rules.d/50-pyxel-network.rules
    systemctl restart polkit 2>/dev/null || true
  fi
  sed -i -e 's/^# >>> pyxel >>>$/# >>> dotstage >>>/' -e 's/^# <<< pyxel <<<$/# <<< dotstage <<</' \
    -e 's/^#pyxel-disabled# /#dotstage-disabled# /' "$CONFIG_TXT"
  for f in "$CONFIG_TXT" "$CMDLINE_TXT"; do
    if [[ -f $f.pyxel-orig ]]; then mv "$f.pyxel-orig" "$f.dotstage-orig"; fi
  done
  if [[ -f $BOOT/pyxel.conf && ! -f $BOOT/dotstage.conf ]]; then
    sed -E 's/^(#?)PYXEL_/\1DOTSTAGE_/' "$BOOT/pyxel.conf" >"$BOOT/dotstage.conf"
    rm "$BOOT/pyxel.conf"
    CONF_FILE="$BOOT/dotstage.conf"
  fi
  # the app creates the new one when it needs it; saved Wi-Fi networks stay
  if command -v nmcli >/dev/null; then nmcli connection delete pyxel-hotspot &>/dev/null || true; fi

  move_with_link /opt/pyxel "$PREFIX"
  cur="$(readlink "$PREFIX/current" 2>/dev/null || true)"
  if [[ $cur == /opt/pyxel/* ]]; then
    ln -sfn "$PREFIX/${cur#/opt/pyxel/}" "$PREFIX/current.new" && mv -T "$PREFIX/current.new" "$PREFIX/current"
  fi
  if [[ -f $STATE ]]; then
    sed -i -e "s|=/opt/pyxel/|=$PREFIX/|" -e 's|^repo=ShuraBlack/Pyxel$|repo=ShuraBlack/Dotstage|' "$STATE"
  fi
  # your own additions, e.g. "systemctl edit pyxel" for the sensor groups (docs/integrations/data-sources.md)
  if [[ -d $units/pyxel.service.d && ! -e $units/dotstage.service.d ]]; then
    mv "$units/pyxel.service.d" "$units/dotstage.service.d"
  fi
  # new units only from a release that ships them; an older one gets them from install_service
  if [[ -f $units/pyxel.service && -f $PREFIX/current/src/packaging/dotstage.service ]]; then install_units; fi
  for u in pyxel.service pyxel-update.path pyxel-update.timer pyxel-update.service; do
    systemctl disable "$u" &>/dev/null || true
    rm -f "$units/$u"
  done
  # the old names as aliases of the new units: after a rollback to 0.8.x its updater restarts
  # "pyxel.service" and its web UI looks for pyxel-update.path. needs_migration ignores these links.
  for u in pyxel.service:dotstage.service pyxel-update.path:dotstage-update.path; do
    if [[ -f $units/${u#*:} ]]; then ln -sfn "$units/${u#*:}" "$units/${u%%:*}"; fi
  done
  systemctl daemon-reload
  if [[ $ACTION == migrate && $enabled -eq 1 ]]; then systemctl start dotstage.service; fi
  log "Renamed to Dotstage. The old paths stay as links to the new ones."
}

uninstall() {
  [[ $EUID -eq 0 ]] || die "Please run with sudo."
  detect_system
  ask_yesno "Remove Dotstage and revert its OS changes?" yes || exit 0
  migrate_from_pyxel  # an install from before the rename: from here on it has the names below
  for u in dotstage.service dotstage-cpu-performance.service dotstage-update.path dotstage-update.timer dotstage-update.service; do
    systemctl disable --now "$u" &>/dev/null || true
    rm -f "/etc/systemd/system/$u"
  done
  for u in pyxel.service pyxel-update.path; do  # aliases left by the migration
    if [[ -L /etc/systemd/system/$u ]]; then rm "/etc/systemd/system/$u"; fi
  done
  rm -rf "$(dirname "$TOKEN_FILE")"
  systemctl daemon-reload
  sed -i "/^$MARK_BEGIN\$/,/^$MARK_END\$/d" "$CONFIG_TXT"
  sed -i "s|^$DISABLED||" "$CONFIG_TXT"
  sed -i "s| $ISOL||" "$CMDLINE_TXT"
  rm -f /etc/modprobe.d/dotstage-blacklist.conf /etc/sysctl.d/99-dotstage.conf
  enable_services
  if [[ -n $(state_get firewall) ]] && command -v ufw >/dev/null; then  # Dotstage's rules; ufw and SSH stay
    local web https; read -r web https <<<"$(state_get firewall)"
    for r in "$web/tcp" "$https/tcp" 5353/udp; do ufw delete allow "$r" >/dev/null || true; done
    ufw delete allow in on wlan0 to any port 67 proto udp >/dev/null || true
    ufw delete allow in on wlan0 to any port 53 >/dev/null || true
  fi
  [[ $(state_get ntp_disabled) == 1 ]] && timedatectl set-ntp true
  rm -f "$POLKIT_RULE"
  if command -v nmcli >/dev/null; then nmcli connection delete dotstage-hotspot &>/dev/null || true; fi
  rm -rf "$PREFIX"
  if [[ -L /opt/pyxel ]]; then rm /opt/pyxel; fi  # links left by the migration
  if [[ -L /etc/pyxel ]]; then rm /etc/pyxel; fi
  if ask_yesno "Also delete scenes, assets and settings in $DATA?" no; then
    rm -rf "$DATA"; userdel "$SVC_USER" &>/dev/null || true
    if [[ -L /var/lib/pyxel ]]; then rm /var/lib/pyxel; fi
  fi
  log "Dotstage removed. Reboot to apply the boot config changes."
}

main() {
  if [[ $ACTION == uninstall ]]; then uninstall; exit 0; fi
  detect_system
  if [[ $ACTION == migrate ]]; then migrate_from_pyxel; exit 0; fi
  REBOOT=0
  migrate_from_pyxel  # an install from before the rename gets the new names first
  install_packages
  create_user_and_dirs
  build_rgbmatrix
  fetch_release
  install_release
  configure
  if [[ $SKIP_OS -eq 0 ]]; then tune_os; fi
  chown -R "$SVC_USER:$SVC_USER" "$DATA"  # the CLI above ran as root
  install_service
  local port; port="$(dotstage_cli config | python3 -c 'import json,sys; print(json.load(sys.stdin)["web_port"])')"
  log "Done. Web UI: http://$(hostname).local:$port"
  if [[ $REBOOT -eq 1 ]]; then
    warn "A reboot is required for the OS changes."
    if ask_yesno "Reboot now?" no; then reboot; fi
  fi
}

main
