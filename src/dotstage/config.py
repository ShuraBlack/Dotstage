"""Settings stored as <data>/settings.json."""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

from .sun import sun_times

log = logging.getLogger(__name__)

VAR_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")  # names of variables and global values


def service_user() -> str:
    """"dotstage", or "pyxel" on installs the updater hasn't renamed yet (from before 0.9)."""
    try:
        import pwd

        pwd.getpwnam("dotstage")
    except ImportError:  # Windows: development only
        return "dotstage"
    except KeyError:
        try:
            pwd.getpwnam("pyxel")
            return "pyxel"
        except KeyError:
            pass
    return "dotstage"


class MatrixConfig(BaseModel):
    """Field names match rgbmatrix.RGBMatrixOptions attributes; None = library default.

    Hardware options can only be applied at process start (the library drops root after init).
    """

    model_config = ConfigDict(extra="ignore")  # old settings files with removed keys still load

    rows: int = Field(32, ge=1, description="rows of one panel")
    cols: int = Field(64, ge=1, description="columns of one panel")
    chain_length: int = Field(1, ge=1, description="panels daisy-chained per output")
    parallel: int = Field(1, ge=1, le=6, description="parallel chains (1-3, compute module up to 6)")
    hardware_mapping: str = Field(
        "regular", description="regular, adafruit-hat, adafruit-hat-pwm, compute-module, regular-pi1"
    )
    gpio_slowdown: int | None = Field(None, ge=0, description="Pi 3: 1-2, Pi 4: 2-4")
    brightness: int = Field(80, ge=0, le=100)
    pwm_bits: int | None = None
    pwm_lsb_nanoseconds: int | None = None
    pwm_dither_bits: int | None = None
    scan_mode: int | None = None
    multiplexing: int | None = None
    row_address_type: int | None = None
    panel_type: str | None = None
    led_rgb_sequence: str | None = None
    pixel_mapper_config: str | None = None
    limit_refresh_rate_hz: int | None = None
    disable_hardware_pulsing: bool | None = None
    show_refresh_rate: bool | None = None
    inverse_colors: bool | None = None
    # no drop_priv_user/group: settings.json belongs to the service user, who could name root there


# "HH:MM", or "sunrise" / "sunset" with optional minutes before or after, e.g. "sunset-30"
TIME_POINT = r"^(([01]\d|2[0-3]):[0-5]\d|(sunrise|sunset)([+-]\d{1,3})?)$"
# Whether a window runs over midnight must not depend on the season: "06:00" to "sunrise" is empty in
# summer (sunrise at 4:43), not 23 hours long. So that is decided with these times instead.
FROM_SUN, TO_SUN = {"sunrise": "03:00", "sunset": "12:00"}, {"sunrise": "12:00", "sunset": "24:00"}


def home_sun(t: time.struct_time) -> dict[str, int]:
    """Today's sunrise and sunset at the place from the settings, in minutes after midnight."""
    from .services.base import home_location  # imported here: that module imports this one

    offset = t.tm_gmtoff
    if offset is None:
        offset = datetime.datetime(*t[:6]).astimezone().utcoffset().total_seconds()
    return sun_times(t.tm_yday, *home_location(), int(offset))


def clock_time(point: str, t: time.struct_time) -> str:
    """A TIME_POINT as "HH:MM" on the day of t."""
    if not point.startswith("sun"):
        return point
    name = "sunrise" if point.startswith("sunrise") else "sunset"
    minutes = max(0, min(1439, home_sun(t)[name] + int(point[len(name):] or 0)))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


STRICT = {"strict": True}  # validation context of new input (web API); stored files load as they are


class TimeWindow(BaseModel):
    """Daily time window in local time; end before start = over midnight. Both ends may follow the sun."""

    start: str = Field("23:00", pattern=TIME_POINT)
    end: str = Field("08:00", pattern=TIME_POINT)
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field([], description="0 = Monday; empty = every day")

    @model_validator(mode="after")
    def _not_empty(self, info: ValidationInfo) -> TimeWindow:
        if self.start == self.end and (info.context or {}).get("strict"):
            raise ValueError("start and end are the same time: the window would never be active")
        return self

    def active(self, t: time.struct_time) -> bool:
        hhmm = f"{t.tm_hour:02d}:{t.tm_min:02d}"
        start, end = clock_time(self.start, t), clock_time(self.end, t)
        over_midnight = FROM_SUN.get(re.split("[+-]", self.start)[0], start) >= TO_SUN.get(
            re.split("[+-]", self.end)[0], end)
        if start <= end or not over_midnight:
            return start <= hhmm < end and self._day(t.tm_wday)
        if hhmm >= start:
            return self._day(t.tm_wday)
        return hhmm < end and self._day((t.tm_wday - 1) % 7)  # after midnight: day of the evening before

    def _day(self, weekday: int) -> bool:
        return not self.days or weekday in self.days


class ScheduleRule(TimeWindow):
    brightness: int = Field(0, ge=0, le=100, description="0 = off")


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore")  # old settings files with removed keys still load

    backend: Literal["auto", "rgbmatrix", "preview"] = "auto"
    fps: int = Field(60, ge=1, le=240)
    matrix: MatrixConfig = MatrixConfig()
    web_host: str = "0.0.0.0"
    web_port: int = 80
    https: bool = Field(False, description="also serve the web UI over HTTPS; browsers are sent there")
    https_port: int = Field(443, ge=1, le=65535)
    https_cert: str = Field("", description="own certificate file (PEM); empty = Dotstage's own certificate")
    https_key: str = Field("", description="private key file of your own certificate (PEM)")
    password_hash: str = ""
    notify_token: str = Field("", description="token for POST /api/notify (webhooks), set on first start")
    transition: str = Field("fade", description="default transition between scenes ('none' = hard cut)")
    transition_time: float = Field(0.6, ge=0, le=5, description="seconds")
    auto_update: Literal["off", "check", "install"] = Field(
        "check", description="daily: off, only check, or check and install new releases")
    update_prereleases: bool = Field(False, description="also offer pre-releases (test versions before a release)")
    backup: Literal["off", "daily", "weekly"] = Field(
        "off", description="automatic backup of the setup (like Export) into <data>/backups")
    backup_keep: int = Field(7, ge=1, le=100, description="newest backups kept, older ones are deleted")
    backup_keys: bool = Field(False, description="backups include the API keys of the services")
    backup_extras: bool = Field(False, description="backups also include location, account logins, "
                                "hardware & server settings and installed mods")
    backup_url: str = Field("", pattern=r"^(https?://\S+)?$",
                            description="optional WebDAV folder the backups are also uploaded to")
    backup_user: str = ""
    backup_password: str = Field("", description="never sent to the web UI")
    schedule_on: bool = Field(True, description="follow the schedule: brightness by time of day and playlists "
                              "with time windows")
    schedule: list[ScheduleRule] = Field([], description="brightness by time of day; first match wins")
    web_brightness: int = Field(0, ge=0, le=100, description="brightness while the web UI is open; 0 = unchanged")
    latitude: float = Field(52.52, ge=-90, le=90, description="your place: services without own coordinates use it")
    longitude: float = Field(13.41, ge=-180, le=180)
    show_ip: bool = Field(True, description="show the IP address on the matrix after a reboot or a network change")
    wifi_hotspot: bool = Field(True, description="open a setup Wi-Fi when no known network is in reach")

    def brightness_at(self, t: time.struct_time, web_open: bool = False) -> int:
        """Brightness the schedule asks for at local time t, else the matrix setting; web_brightness
        instead while the web UI is open."""
        if web_open and self.web_brightness:
            return self.web_brightness
        rules = self.schedule if self.schedule_on else []
        return next((r.brightness for r in rules if r.active(t)), self.matrix.brightness)


def default_data_dir() -> Path:
    # /var/lib/pyxel: installs from before 0.9 until the updater renames them
    return next((p for p in (Path("/var/lib/dotstage"), Path("/var/lib/pyxel")) if p.is_dir()), Path("data"))


def load(data_dir: Path) -> Settings:
    path = data_dir / "settings.json"
    if not path.exists():
        return Settings()
    return Settings.model_validate_json(path.read_text(encoding="utf-8"))


def save(data_dir: Path, settings: Settings) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    # 0600: password hash, notify token and backup password
    write_atomic(data_dir / "settings.json", settings.model_dump_json(indent=2).encode(), 0o600)


def write_atomic(path: Path, data: bytes, mode: int = 0o644) -> None:
    """Write via a temp file and rename: a crash (or power cut) never leaves a half-written file.
    Also safe as root in the service user's folder (CLI, updater): a planted symlink is never
    followed, and the file gets the folder's owner, so the app can still read it."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)  # removes a planted link itself; O_EXCL then refuses any new one
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(tmp, flags, mode), "wb") as fh:
        if hasattr(os, "fchown") and os.geteuid() == 0:
            st = os.stat(path.parent)
            os.fchown(fh.fileno(), st.st_uid, st.st_gid)
        if hasattr(os, "fchmod"):
            os.fchmod(fh.fileno(), mode)  # the mode given to open() is reduced by the umask
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def load_json(path: Path, default: Any) -> Any:
    """Content of a state file, `default` if there is none. A damaged file (e.g. emptied by a power cut)
    is kept as <name>.broken instead of stopping the start."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, type(default)):
            raise ValueError(f"expected {type(default).__name__}, not {type(data).__name__}")  # noqa: TRY004
    except FileNotFoundError:
        return default
    except ValueError:
        log.exception("%s is damaged: starting without it, kept as %s.broken", path, path.name)
        os.replace(path, path.with_name(path.name + ".broken"))
        return default
    return data


def set_value(settings: Settings, dotted: str, raw: str) -> Settings:
    """Set e.g. 'matrix.rows' from a CLI string; validated by pydantic."""
    data = settings.model_dump()
    *parents, key = dotted.split(".")
    target = data
    for p in parents:
        target = target[p]
    if key not in target:
        raise KeyError(dotted)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = raw  # plain strings like "adafruit-hat" don't need JSON quotes
    target[key] = value
    return Settings.model_validate(data)
