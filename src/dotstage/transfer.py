"""Whole-setup export/import (System -> Export & import): a ZIP with scenes, playlists, services,
globals, the look-and-behaviour settings and the uploaded assets, to hand to someone else.

Not in it: hardware, network, location (also not the coordinates of services), OAuth logins and other
entries of secrets.json, and mod code (all of them only as extras, see below); never the password,
webhook token or Wi-Fi networks. API keys of services only on request. Importing overwrites scenes,
services and playlists with the same id and keeps everything else; whatever needs a mod that is
missing here is skipped and reported, as are assets the imported scenes use but nobody has.

extras=True (backups, moving to a new Pi) adds extra/: the location, the account logins
(secrets.json), hardware & server settings and the installed mods with their data. Each of these is
only imported when asked for (EXTRAS); the others in the file are reported as "extras_not_chosen".
"""

from __future__ import annotations

import io
import json
import logging
import re
import shutil
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO

from pydantic import SecretStr, ValidationError

from . import __version__, config
from .assets import KINDS
from .nodes import REGISTRY
from .scenes import Playlist, check_id
from .services import SERVICE_TYPES, service_from_dict
from .services.base import Service, dump_with_secrets

if TYPE_CHECKING:
    from .app import App

log = logging.getLogger(__name__)
FORMAT = 1
SETTINGS = ("transition", "transition_time", "fps", "auto_update", "update_prereleases", "show_ip", "schedule",
            "schedule_on", "web_brightness")
MAX_JSON = 5 * 1024 * 1024
MAX_FILE = {"images": 10 * 1024 * 1024, "fonts": 10 * 1024 * 1024, "videos": 300 * 1024 * 1024}  # as uploads
MAX_FILES = 5000
MIN_FREE = 200 * 1024 * 1024  # left on the SD card after each file: settings, logs and updates still fit
MAX_MOD_ZIP = 25 * 1024 * 1024  # packed; install_zip checks the unpacked size itself
ID = r"[A-Za-z0-9_-]{1,64}"
SCENE_FILE = re.compile(rf"^scenes/({ID})\.json$")
PLAYLIST_FILE = re.compile(rf"^playlists/({ID})\.json$")
ASSET_FILE = re.compile(r"^assets/(images|videos|fonts)/([^/\\]+)$")
EXTRAS = ("location", "logins", "hardware", "mods")
HARDWARE = ("backend", "matrix", "web_host", "web_port", "https", "https_port", "https_cert", "https_key",
            "wifi_hotspot")
MOD_ZIP = re.compile(rf"^extra/mods/({ID})\.zip$")
MOD_DATA = "extra/mod-data/"


def _mod_of(cls: type) -> str:
    """"weather" for classes from the mod dotstage_mods.weather, "" for the core."""
    module = cls.__module__
    return module.split(".")[1] if module.startswith("dotstage_mods.") else ""


def _zip_dir(folder: Path) -> bytes:
    """A mod folder as a mod ZIP (mod.json at the top), what ModManager.install_zip takes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                zf.write(p, p.relative_to(folder).as_posix())
    return buf.getvalue()


def export_zip(app: App, path: Path, keys: bool = False, extras: bool = False) -> None:
    """Write the export to path; keys=True also writes the API keys of the services, extras=True
    the parts in EXTRAS."""
    s = app.settings
    manifest = {
        "dotstage_export": FORMAT, "version": __version__, "keys": keys, "extras": list(EXTRAS) if extras else [],
        "display": [app.display.width, app.display.height], "active_playlist": app.scenes.normal,
        # what to tell the receiver when a scene or service of a mod can't load there
        "node_mods": {t: m for t, c in REGISTRY.items() if (m := _mod_of(c))},
        "service_mods": {t: m for t, c in SERVICE_TYPES.items() if (m := _mod_of(c))},
    }
    settings = s.model_dump(mode="json", include=set(SETTINGS)) | {"brightness": s.matrix.brightness}
    services, coords = [], {}
    for svc in app.services.services.values():
        data = dump_with_secrets(svc) if keys else svc.model_dump(mode="json")
        if not keys:
            for name in type(svc).model_fields:
                if isinstance(getattr(svc, name), SecretStr):
                    data[name] = ""
            if isinstance(data.get("headers"), dict):  # http_json: API keys usually go in there
                data["headers"] = dict.fromkeys(data["headers"], "")
        if "latitude" in data:
            coords[svc.id] = [data["latitude"], data.get("longitude")]
        for name in ("latitude", "longitude"):  # no location: empty = the receiver's own place
            if name in data:
                data[name] = None
        services.append(data)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        zf.writestr("settings.json", json.dumps(settings, indent=2))
        zf.writestr("services.json", json.dumps(services, indent=2))
        zf.writestr("globals.json", json.dumps(app.globals, indent=2))
        for sid, scene in app.scenes.scenes.items():
            zf.writestr(f"scenes/{sid}.json", json.dumps(scene.model_dump(mode="json"), indent=2))
        for pid, playlist in app.scenes.playlists.items():
            zf.writestr(f"playlists/{pid}.json", json.dumps(playlist.model_dump(mode="json"), indent=2))
        for kind in KINDS:
            for name in app.assets.files(kind):  # only uploaded ones: built-in ones exist everywhere
                zf.write(app.assets.root / kind / name, f"assets/{kind}/{name}", zipfile.ZIP_STORED
                         if kind != "fonts" else zipfile.ZIP_DEFLATED)  # images/videos are compressed already
        if not extras:
            return
        zf.writestr("extra/location.json", json.dumps(
            {"latitude": s.latitude, "longitude": s.longitude, "services": coords}, indent=2))
        zf.writestr("extra/hardware.json", s.model_dump_json(include=set(HARDWARE), indent=2))
        zf.writestr("extra/logins.json", json.dumps(app.secrets.all(), indent=2))
        zf.writestr("extra/mods.json", json.dumps({"disabled": sorted(app.mods.disabled)}))
        for name, mod in app.mods.mods.items():
            if mod.removable:  # not the built-in ones and not --mods dev folders
                zf.writestr(f"extra/mods/{name}.zip", _zip_dir(mod.path))
        mod_data = app.data_dir / "mod-data"
        for p in sorted(mod_data.rglob("*")) if mod_data.is_dir() else []:
            if p.is_file():
                zf.write(p, MOD_DATA + p.relative_to(mod_data).as_posix())


def _read(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """The member's bytes, at most limit (the size in the ZIP header may lie)."""
    with zf.open(info) as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{info.filename} is larger than {limit // (1024 * 1024)} MB")
    return data


def _room(app: App, info: zipfile.ZipInfo) -> None:
    """Refuses a file that would leave less than MIN_FREE (its header size is an upper bound: zipfile
    never returns more). Without this, many tiny, highly compressed entries could fill the SD card."""
    if shutil.disk_usage(app.data_dir).free - info.file_size < MIN_FREE:
        raise ValueError("not enough free space")


def _json(zf: zipfile.ZipFile, name: str, default: Any) -> Any:
    try:
        info = zf.getinfo(name)
    except KeyError:
        return default
    return json.loads(_read(zf, info, MAX_JSON))


def _missing_type(node: Any, known: dict) -> str | None:
    """The first element type in a scene dict that is not registered here. Only elements and their
    children: filters and motions carry a "type" too, but of their own kind."""
    if not isinstance(node, dict):
        return None
    if isinstance(node.get("type"), str) and node["type"] not in known:
        return node["type"]
    children = node.get("children")
    return next((t for c in children if (t := _missing_type(c, known))), None) if isinstance(children, list) else None


def _asset_refs(data: Any, out: dict[str, set[str]]) -> None:
    """Names of images/videos ("asset", "assets") and fonts (fields ending in "font") a scene uses."""
    if isinstance(data, dict):
        for key, value in data.items():
            if key == "asset" and isinstance(value, str) and value and "{" not in value:
                out["media"].add(value)
            elif key == "assets" and isinstance(value, list):
                out["media"].update(v for v in value if isinstance(v, str) and v)
            elif key.endswith("font") and isinstance(value, str) and value:
                out["fonts"].add(value)
            else:
                _asset_refs(value, out)
    elif isinstance(data, list):
        for v in data:
            _asset_refs(v, out)


def check_entries(fp, max_files: int) -> None:
    """Before zipfile reads the whole directory into RAM (~600 bytes per entry): its end record gives
    the entry count and the directory's size; the size can't be faked lower, at least 46 bytes an entry."""
    end = zipfile._EndRecData(fp)  # no public way to read it without loading every entry
    if end and (end[zipfile._ECD_ENTRIES_TOTAL] > max_files or end[zipfile._ECD_SIZE] > max_files * 512):
        raise ValueError("too many files")


def _copy(zf: zipfile.ZipFile, info: zipfile.ZipInfo, dest: Path, limit: int) -> None:
    """Stream a member to dest, at most limit bytes."""
    size = 0
    with zf.open(info) as src, dest.open("wb") as out:
        while chunk := src.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise ValueError(f"{info.filename} is larger than {limit // (1024 * 1024)} MB")
            out.write(chunk)


class _Import:
    """One import: each step takes its part of the file, and one bad part must not stop the rest."""

    def __init__(self, app: App, zf: zipfile.ZipFile, extras: frozenset[str] | set[str]):
        self.app, self.zf = app, zf
        self.manifest = _json(zf, "manifest.json", {})
        if not isinstance(self.manifest, dict) or self.manifest.get("dotstage_export") != FORMAT:
            raise ValueError("not a Dotstage export")
        if len(zf.infolist()) > MAX_FILES:
            raise ValueError("too many files")
        in_file = [e for e in self.manifest.get("extras") or [] if e in EXTRAS]
        self.extras = {e for e in in_file if e in extras}
        self.report: dict[str, Any] = {
            "scenes": [], "playlists": [], "services": [], "assets": [], "skipped": {}, "missing_assets": [],
            "needed_mods": set(), "restart_required": False, "_services": [], "extras": sorted(self.extras),
            "extras_not_chosen": [e for e in in_file if e not in self.extras]}
        location = _json(zf, "extra/location.json", {}) if "location" in self.extras else {}
        self.location = location if isinstance(location, dict) else {}
        coords = self.location.get("services")
        self.coords = coords if isinstance(coords, dict) else {}

    def run(self) -> dict[str, Any]:
        self.assets()  # first, so scenes that use them show them right away
        self.scenes()
        self.services()
        self.playlists()
        self.globals()
        if "logins" in self.extras:
            self.logins()
        if "mods" in self.extras:
            self.mods()
            self.mod_data()
        self.settings()
        self.report["missing_assets"] = self.missing_assets()
        self.report["needed_mods"] = sorted(self.report["needed_mods"])
        return self.report

    def skip(self, what: str, reason: str, mod: str = "") -> None:
        self.report["skipped"][what] = f"needs the mod {mod!r}" if mod else reason
        if mod:
            self.report["needed_mods"].add(mod)

    def failed(self, what: str, exc: Exception) -> None:
        """Reported for this part while the rest goes on; unexpected errors in full in the log."""
        if not isinstance(exc, ValueError | ValidationError):
            log.exception("import: %s failed", what)
        self.skip(what, str(exc).splitlines()[0] if str(exc) else type(exc).__name__)

    def assets(self) -> None:
        """Uploaded images, videos and fonts."""
        for info in self.zf.infolist():
            m = ASSET_FILE.match(info.filename)
            if not m:
                continue
            kind, name = m.groups()
            try:
                _room(self.app, info)
                if kind == "videos":
                    with self.zf.open(info) as fh:
                        self.app.assets.save_stream(kind, name, iter(lambda: fh.read(1024 * 1024), b""),
                                                    MAX_FILE[kind])
                else:
                    self.app.assets.save(kind, name, _read(self.zf, info, MAX_FILE[kind]))
                self.report["assets"].append(f"{kind}/{name}")
            except Exception as exc:  # noqa: BLE001 - one bad file must not stop the rest
                self.failed(f"assets/{kind}/{name}", exc)

    def scenes(self) -> None:
        """Scenes; the ones with elements of a missing mod are skipped."""
        node_mods = self.manifest.get("node_mods") or {}
        for info in self.zf.infolist():
            m = SCENE_FILE.match(info.filename)
            if not m:
                continue
            sid = m.group(1)
            try:
                data = json.loads(_read(self.zf, info, MAX_JSON))
                if missing := _missing_type(data, REGISTRY):
                    self.skip(f"scene {sid}", f"unknown element {missing!r}", node_mods.get(missing, ""))
                    continue
                self.app.scenes.save(sid, self.app.scenes.parse_dict(data))
                self.report["scenes"].append(sid)
            except Exception as exc:  # noqa: BLE001 - one bad scene must not stop the rest
                self.failed(f"scene {sid}", exc)

    def services(self) -> None:
        """Checked services for the caller to start; see keep_own."""
        service_mods = self.manifest.get("service_mods") or {}
        for data in _json(self.zf, "services.json", []):
            sid = data.get("id", "?") if isinstance(data, dict) else "?"
            if not isinstance(data, dict) or data.get("type") not in SERVICE_TYPES:
                typ = data.get("type") if isinstance(data, dict) else None
                self.skip(f"service {sid}", f"unknown service type {typ!r}", service_mods.get(typ, ""))
                continue
            try:
                c = self.coords.get(sid)
                if "latitude" in data and isinstance(c, list) and len(c) == 2:
                    data["latitude"], data["longitude"] = c
                if old := self.app.services.services.get(sid):
                    self.keep_own(data, old)
                self.report["_services"].append(service_from_dict(data))
                self.report["services"].append(sid)
            except Exception as exc:  # noqa: BLE001 - one bad service must not stop the rest
                self.failed(f"service {sid}", exc)

    def keep_own(self, data: dict[str, Any], old: Service) -> None:
        """An empty key or place in the export keeps the one set up here."""
        stored = dump_with_secrets(old)
        if data["id"] not in self.coords and data.get("latitude", 0) is None and stored.get("latitude") is not None:
            data["latitude"], data["longitude"] = stored["latitude"], stored["longitude"]
        for name in type(old).model_fields:
            if isinstance(getattr(old, name), SecretStr) and not data.get(name) and name in stored:
                data[name] = stored[name]
        if isinstance(data.get("headers"), dict):
            data["headers"] = {k: v or stored.get("headers", {}).get(k, "") for k, v in data["headers"].items()}

    def playlists(self) -> None:
        for info in self.zf.infolist():
            m = PLAYLIST_FILE.match(info.filename)
            if not m:
                continue
            pid = m.group(1)
            try:
                check_id(pid)
                self.app.scenes.save_playlist(Playlist.model_validate(json.loads(_read(self.zf, info, MAX_JSON))), pid)
                self.report["playlists"].append(pid)
            except Exception as exc:  # noqa: BLE001 - one bad playlist must not stop the rest
                self.failed(f"playlist {pid}", exc)

    def globals(self) -> None:
        """The active playlist and the global values."""
        try:
            if self.manifest.get("active_playlist") in self.report["playlists"]:
                self.app.scenes.select_playlist(self.manifest["active_playlist"])
                self.app.scenes.set_normal(self.manifest["active_playlist"])
            values = _json(self.zf, "globals.json", {})
            if isinstance(values, dict):
                self.app.set_globals({**self.app.globals, **{
                    k: v for k, v in values.items()
                    if isinstance(v, str | int | float | bool) and config.VAR_NAME.fullmatch(k)}})
        except Exception as exc:  # noqa: BLE001
            self.failed("global values", exc)

    def logins(self) -> None:
        """Account logins (secrets.json)."""
        try:
            logins = _json(self.zf, "extra/logins.json", {})
            if not isinstance(logins, dict):
                raise ValueError("not an object")  # noqa: TRY004 - reported like the other bad parts
            for key, value in logins.items():
                self.app.secrets.set(key, value)
        except Exception as exc:  # noqa: BLE001
            self.failed("account logins", exc)

    def mods(self) -> None:
        """Installed mods, they load after a restart."""
        state = _json(self.zf, "extra/mods.json", {})
        disabled = state.get("disabled") or [] if isinstance(state, dict) else []
        for info in self.zf.infolist():
            if not (m := MOD_ZIP.match(info.filename)):
                continue
            try:  # install_zip checks paths and sizes as for mods installed on the Mods page
                _room(self.app, info)
                name = self.app.mods.install_zip(_read(self.zf, info, MAX_MOD_ZIP))
                self.app.mods.set_enabled(name, name not in disabled)
                self.report["restart_required"] = True
            except Exception as exc:  # noqa: BLE001 - one bad mod must not stop the rest
                self.failed(f"mod {m.group(1)}", exc)

    def mod_data(self) -> None:
        """The files mods stored in their data folder."""
        base = (self.app.data_dir / "mod-data").resolve()
        for info in self.zf.infolist():
            if not info.filename.startswith(MOD_DATA) or info.is_dir():
                continue
            try:
                dest = (base / info.filename[len(MOD_DATA):]).resolve()
                if not dest.is_relative_to(base) or dest == base:
                    raise ValueError("unsafe path")
                _room(self.app, info)
                dest.parent.mkdir(parents=True, exist_ok=True)
                _copy(self.zf, info, dest, MAX_FILE["videos"])
            except Exception as exc:  # noqa: BLE001
                self.failed(info.filename, exc)

    def settings(self) -> None:
        """Look and behaviour; with the extras also hardware, server and location."""
        wanted = _json(self.zf, "settings.json", {})
        if isinstance(wanted, dict):
            try:
                old = self.app.settings.model_dump()
                allowed = set(SETTINGS)
                if "hardware" in self.extras:
                    hardware = _json(self.zf, "extra/hardware.json", {})
                    wanted = {**wanted, **(hardware if isinstance(hardware, dict) else {})}
                    allowed |= set(HARDWARE)
                if "location" in self.extras:
                    wanted = {**wanted, **{k: self.location[k] for k in ("latitude", "longitude") if k in self.location}}
                    allowed |= {"latitude", "longitude"}
                new = {**old, **{k: v for k, v in wanted.items() if k in allowed}}
                if isinstance(wanted.get("brightness"), int):
                    new["matrix"] = {**new["matrix"], "brightness": wanted["brightness"]}  # the imported one with hardware
                settings = config.Settings.model_validate(new)
                config.save(self.app.data_dir, settings)
                self.app.settings = settings
                self.app.display.set_brightness(settings.matrix.brightness)
                now = settings.model_dump()
                now["matrix"]["brightness"] = old["matrix"]["brightness"]  # applies without a restart
                self.report["restart_required"] |= any(now[k] != old[k] for k in ("fps", *HARDWARE) if k != "wifi_hotspot")
            except Exception as exc:  # noqa: BLE001
                self.failed("settings", exc)

    def missing_assets(self) -> list[str]:
        """What the imported scenes use but nobody has."""
        refs: dict[str, set[str]] = {"media": set(), "fonts": set()}
        for sid in self.report["scenes"]:
            if sid in self.app.scenes.scenes:
                _asset_refs(self.app.scenes.scenes[sid].model_dump(mode="json"), refs)
        return sorted(
            [n for n in refs["media"] if not n.endswith("_cover")  # covers come from music services at run time
             and not self.app.assets.path("images", n) and not self.app.assets.path("videos", n)]
            + [f"font {n}" for n in refs["fonts"] if not self.app.assets.path("fonts", n)])


def import_zip(app: App, file: BinaryIO, extras: frozenset[str] | set[str] = frozenset()) -> dict[str, Any]:
    """Apply an export; returns what was imported, skipped (with the reason) and is missing.
    extras: the parts of EXTRAS to apply when the file has them.
    Runs in a worker thread: the checked services come back in "_services", for the caller to put
    on the event loop (starting a service starts its fetch task there)."""
    try:
        check_entries(file, MAX_FILES)
        zf = zipfile.ZipFile(file)
    except zipfile.BadZipFile as exc:
        raise ValueError("not a ZIP file") from exc
    with zf:
        return _Import(app, zf, extras).run()
