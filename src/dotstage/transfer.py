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
from typing import TYPE_CHECKING, Any

from pydantic import SecretStr, ValidationError

from . import __version__, config
from .assets import KINDS
from .nodes import REGISTRY
from .scenes import Playlist, check_id
from .services import SERVICE_TYPES, service_from_dict
from .services.base import dump_with_secrets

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


def import_zip(app: App, path: Path, extras: frozenset[str] | set[str] = frozenset()) -> dict[str, Any]:
    """Apply an export; returns what was imported, skipped (with the reason) and is missing.
    extras: the parts of EXTRAS to apply when the file has them.
    Runs in a worker thread: the checked services come back in "_services", for the caller to put
    on the event loop (starting a service starts its fetch task there)."""
    try:
        with path.open("rb") as fp:
            check_entries(fp, MAX_FILES)
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError("not a ZIP file") from exc
    with zf:
        manifest = _json(zf, "manifest.json", {})
        if not isinstance(manifest, dict) or manifest.get("dotstage_export") != FORMAT:
            raise ValueError("not a Dotstage export")
        if len(zf.infolist()) > MAX_FILES:
            raise ValueError("too many files")
        node_mods, service_mods = manifest.get("node_mods") or {}, manifest.get("service_mods") or {}
        report: dict[str, Any] = {"scenes": [], "playlists": [], "services": [], "assets": [], "skipped": {},
                                  "missing_assets": [], "needed_mods": set(), "restart_required": False,
                                  "_services": []}
        in_file = [e for e in manifest.get("extras") or [] if e in EXTRAS]
        extras = {e for e in in_file if e in extras}
        report["extras"] = sorted(extras)
        report["extras_not_chosen"] = [e for e in in_file if e not in extras]
        location = _json(zf, "extra/location.json", {}) if "location" in extras else {}
        location = location if isinstance(location, dict) else {}
        coords = location.get("services") if isinstance(location.get("services"), dict) else {}

        def skip(what: str, reason: str, mod: str = "") -> None:
            report["skipped"][what] = f"needs the mod {mod!r}" if mod else reason
            if mod:
                report["needed_mods"].add(mod)

        def failed(what: str, exc: Exception) -> None:
            """Reported for this part while the rest goes on; unexpected errors in full in the log."""
            if not isinstance(exc, ValueError | ValidationError):
                log.exception("import: %s failed", what)
            skip(what, str(exc).splitlines()[0] if str(exc) else type(exc).__name__)

        # assets first, so scenes that use them show them right away
        for info in zf.infolist():
            m = ASSET_FILE.match(info.filename)
            if not m:
                continue
            kind, name = m.groups()
            try:
                _room(app, info)
                if kind == "videos":
                    with zf.open(info) as fh:
                        app.assets.save_stream(kind, name, iter(lambda: fh.read(1024 * 1024), b""),
                                               MAX_FILE[kind])
                else:
                    app.assets.save(kind, name, _read(zf, info, MAX_FILE[kind]))
                report["assets"].append(f"{kind}/{name}")
            except Exception as exc:  # noqa: BLE001 - one bad file must not stop the rest
                failed(f"assets/{kind}/{name}", exc)

        for info in zf.infolist():
            m = SCENE_FILE.match(info.filename)
            if not m:
                continue
            sid = m.group(1)
            try:
                data = json.loads(_read(zf, info, MAX_JSON))
                if missing := _missing_type(data, REGISTRY):
                    skip(f"scene {sid}", f"unknown element {missing!r}", node_mods.get(missing, ""))
                    continue
                app.scenes.save(sid, app.scenes.parse_dict(data))
                report["scenes"].append(sid)
            except Exception as exc:  # noqa: BLE001 - one bad scene must not stop the rest
                failed(f"scene {sid}", exc)

        for data in _json(zf, "services.json", []):
            sid = data.get("id", "?") if isinstance(data, dict) else "?"
            if not isinstance(data, dict) or data.get("type") not in SERVICE_TYPES:
                typ = data.get("type") if isinstance(data, dict) else None
                skip(f"service {sid}", f"unknown service type {typ!r}", service_mods.get(typ, ""))
                continue
            try:
                c = coords.get(sid)
                if "latitude" in data and isinstance(c, list) and len(c) == 2:
                    data["latitude"], data["longitude"] = c
                old = app.services.services.get(sid)
                if old is not None:  # an empty key or place in the export keeps the one set up here
                    stored = dump_with_secrets(old)
                    if sid not in coords and data.get("latitude", 0) is None and stored.get("latitude") is not None:
                        data["latitude"], data["longitude"] = stored["latitude"], stored["longitude"]
                    for name in type(old).model_fields:
                        if isinstance(getattr(old, name), SecretStr) and not data.get(name) and name in stored:
                            data[name] = stored[name]
                    if isinstance(data.get("headers"), dict):
                        data["headers"] = {k: v or stored.get("headers", {}).get(k, "")
                                           for k, v in data["headers"].items()}
                report["_services"].append(service_from_dict(data))
                report["services"].append(sid)
            except Exception as exc:  # noqa: BLE001 - one bad service must not stop the rest
                failed(f"service {sid}", exc)

        for info in zf.infolist():
            m = PLAYLIST_FILE.match(info.filename)
            if not m:
                continue
            pid = m.group(1)
            try:
                check_id(pid)
                app.scenes.save_playlist(Playlist.model_validate(json.loads(_read(zf, info, MAX_JSON))), pid)
                report["playlists"].append(pid)
            except Exception as exc:  # noqa: BLE001 - one bad playlist must not stop the rest
                failed(f"playlist {pid}", exc)
        try:
            if manifest.get("active_playlist") in report["playlists"]:
                app.scenes.select_playlist(manifest["active_playlist"])
                app.scenes.set_normal(manifest["active_playlist"])
            values = _json(zf, "globals.json", {})
            if isinstance(values, dict):
                app.set_globals({**app.globals, **{k: v for k, v in values.items()
                                                   if isinstance(v, str | int | float | bool)
                                                   and config.VAR_NAME.fullmatch(k)}})
        except Exception as exc:  # noqa: BLE001
            failed("global values", exc)

        if "logins" in extras:
            try:
                logins = _json(zf, "extra/logins.json", {})
                if not isinstance(logins, dict):
                    raise ValueError("not an object")  # noqa: TRY004 - reported like the other bad parts
                for key, value in logins.items():
                    app.secrets.set(key, value)
            except Exception as exc:  # noqa: BLE001
                failed("account logins", exc)

        if "mods" in extras:
            state = _json(zf, "extra/mods.json", {})
            disabled = state.get("disabled") or [] if isinstance(state, dict) else []
            for info in zf.infolist():
                if not (m := MOD_ZIP.match(info.filename)):
                    continue
                try:  # install_zip checks paths and sizes as for mods installed on the Mods page
                    _room(app, info)
                    name = app.mods.install_zip(_read(zf, info, MAX_MOD_ZIP))
                    app.mods.set_enabled(name, name not in disabled)
                    report["restart_required"] = True
                except Exception as exc:  # noqa: BLE001 - one bad mod must not stop the rest
                    failed(f"mod {m.group(1)}", exc)
            base = (app.data_dir / "mod-data").resolve()
            for info in zf.infolist():
                if not info.filename.startswith(MOD_DATA) or info.is_dir():
                    continue
                try:
                    dest = (base / info.filename[len(MOD_DATA):]).resolve()
                    if not dest.is_relative_to(base) or dest == base:
                        raise ValueError("unsafe path")
                    _room(app, info)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    _copy(zf, info, dest, MAX_FILE["videos"])
                except Exception as exc:  # noqa: BLE001
                    failed(info.filename, exc)

        wanted = _json(zf, "settings.json", {})
        if isinstance(wanted, dict):
            try:
                old = app.settings.model_dump()
                allowed = set(SETTINGS)
                if "hardware" in extras:
                    hardware = _json(zf, "extra/hardware.json", {})
                    wanted = {**wanted, **(hardware if isinstance(hardware, dict) else {})}
                    allowed |= set(HARDWARE)
                if "location" in extras:
                    wanted = {**wanted, **{k: location[k] for k in ("latitude", "longitude") if k in location}}
                    allowed |= {"latitude", "longitude"}
                new = {**old, **{k: v for k, v in wanted.items() if k in allowed}}
                if isinstance(wanted.get("brightness"), int):
                    new["matrix"] = {**new["matrix"], "brightness": wanted["brightness"]}  # the imported one with hardware
                settings = config.Settings.model_validate(new)
                config.save(app.data_dir, settings)
                app.settings = settings
                app.display.set_brightness(settings.matrix.brightness)
                now = settings.model_dump()
                now["matrix"]["brightness"] = old["matrix"]["brightness"]  # applies without a restart
                report["restart_required"] |= any(now[k] != old[k] for k in ("fps", *HARDWARE) if k != "wifi_hotspot")
            except Exception as exc:  # noqa: BLE001
                failed("settings", exc)

    refs: dict[str, set[str]] = {"media": set(), "fonts": set()}
    for sid in report["scenes"]:
        if sid in app.scenes.scenes:
            _asset_refs(app.scenes.scenes[sid].model_dump(mode="json"), refs)
    report["missing_assets"] = sorted(
        [n for n in refs["media"] if not n.endswith("_cover")  # covers come from music services at run time
         and not app.assets.path("images", n) and not app.assets.path("videos", n)]
        + [f"font {n}" for n in refs["fonts"] if not app.assets.path("fonts", n)])
    report["needed_mods"] = sorted(report["needed_mods"])
    return report
