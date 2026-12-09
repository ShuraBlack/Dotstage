"""Whole-setup export/import (System -> Export & import): a ZIP with scenes, playlists, services,
globals, the look-and-behaviour settings and the uploaded assets, to hand to someone else.

Never in it: hardware, network, password, webhook token, location (also not the coordinates of
services), OAuth logins and other entries of
secrets.json, and mod code. API keys of services only on request. Importing overwrites scenes,
services and playlists with the same id and keeps everything else; whatever needs a mod that is
missing here is skipped and reported, as are assets the imported scenes use but nobody has.
"""

from __future__ import annotations

import json
import logging
import re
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
SETTINGS = ("transition", "transition_time", "boot_animation", "fps", "auto_update", "show_ip", "schedule")
MAX_JSON = 5 * 1024 * 1024
MAX_FILE = {"images": 10 * 1024 * 1024, "fonts": 10 * 1024 * 1024, "videos": 300 * 1024 * 1024}  # as uploads
MAX_FILES = 5000
ID = r"[A-Za-z0-9_-]{1,64}"
SCENE_FILE = re.compile(rf"^scenes/({ID})\.json$")
PLAYLIST_FILE = re.compile(rf"^playlists/({ID})\.json$")
ASSET_FILE = re.compile(r"^assets/(images|videos|fonts)/([^/\\]+)$")


def _mod_of(cls: type) -> str:
    """"weather" for classes from the mod dotstage_mods.weather, "" for the core."""
    module = cls.__module__
    return module.split(".")[1] if module.startswith("dotstage_mods.") else ""


def export_zip(app: App, path: Path, keys: bool = False) -> None:
    """Write the export to path; keys=True also writes the API keys of the services."""
    s = app.settings
    manifest = {
        "dotstage_export": FORMAT, "version": __version__, "keys": keys,
        "display": [app.display.width, app.display.height], "active_playlist": app.scenes.active,
        # what to tell the receiver when a scene or service of a mod can't load there
        "node_mods": {t: m for t, c in REGISTRY.items() if (m := _mod_of(c))},
        "service_mods": {t: m for t, c in SERVICE_TYPES.items() if (m := _mod_of(c))},
    }
    settings = s.model_dump(mode="json", include=set(SETTINGS)) | {"brightness": s.matrix.brightness}
    services = []
    for svc in app.services.services.values():
        data = dump_with_secrets(svc) if keys else svc.model_dump(mode="json")
        if not keys:
            for name in type(svc).model_fields:
                if isinstance(getattr(svc, name), SecretStr):
                    data[name] = ""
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


def _read(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """The member's bytes, at most limit (the size in the ZIP header may lie)."""
    with zf.open(info) as fh:
        data = fh.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{info.filename} is larger than {limit // (1024 * 1024)} MB")
    return data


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


def import_zip(app: App, path: Path) -> dict[str, Any]:
    """Apply an export; returns what was imported, skipped (with the reason) and is missing.
    Runs in a worker thread: the checked services come back in "_services", for the caller to put
    on the event loop (starting a service starts its fetch task there)."""
    try:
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
                old = app.services.services.get(sid)
                if old is not None:  # an empty key in the export keeps the one set up here
                    stored = dump_with_secrets(old)
                    for name in type(old).model_fields:
                        if isinstance(getattr(old, name), SecretStr) and not data.get(name) and name in stored:
                            data[name] = stored[name]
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
            values = _json(zf, "globals.json", {})
            if isinstance(values, dict):
                app.set_globals({**app.globals, **{k: v for k, v in values.items()
                                                   if isinstance(v, str | int | float | bool)
                                                   and re.fullmatch(r"[A-Za-z0-9_]{1,40}", k)}})
        except Exception as exc:  # noqa: BLE001
            failed("global values", exc)

        wanted = _json(zf, "settings.json", {})
        if isinstance(wanted, dict):
            try:
                old = app.settings.model_dump()
                new = {**old, **{k: v for k, v in wanted.items() if k in SETTINGS}}
                if isinstance(wanted.get("brightness"), int):
                    new["matrix"] = {**old["matrix"], "brightness": wanted["brightness"]}
                settings = config.Settings.model_validate(new)
                config.save(app.data_dir, settings)
                app.settings = settings
                app.display.set_brightness(settings.matrix.brightness)
                report["restart_required"] = settings.fps != old["fps"]
            except Exception as exc:  # noqa: BLE001
                failed("settings", exc)

    refs: dict[str, set[str]] = {"media": set(), "fonts": set()}
    for sid in report["scenes"]:
        if sid in app.scenes.scenes:
            _asset_refs(app.scenes.scenes[sid].model_dump(mode="json"), refs)
    if app.settings.boot_animation not in ("", "dotstage", "pyxel"):
        refs["media"].add(app.settings.boot_animation)
    report["missing_assets"] = sorted(
        [n for n in refs["media"] if not n.endswith("_cover")  # covers come from music services at run time
         and not app.assets.path("images", n) and not app.assets.path("videos", n)]
        + [f"font {n}" for n in refs["fonts"] if not app.assets.path("fonts", n)])
    report["needed_mods"] = sorted(report["needed_mods"])
    return report
