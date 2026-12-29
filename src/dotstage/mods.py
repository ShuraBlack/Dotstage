"""Mods: folders in <data>/mods/<name>/ with mod.json and __init__.py providing setup(api).

    # mod.json
    {"name": "hello", "version": "1.0.0", "description": "...", "min_dotstage": "0.1.0"}

    # __init__.py
    def setup(api):
        @api.register_node("hello_text")
        class HelloText(api.Widget): ...

Optional: templates/*.json (scene templates), assets/{fonts,images}/ and web/ (a page served at
/ext/<name>/, with routes from api.router under /api/ext/<name>/) next to __init__.py.
Built-in types use exactly the same decorators; dotstage/mods_builtin/ holds mods shipped with Dotstage. Mods load once at start; changes need a restart.
"""

from __future__ import annotations

import importlib.util
import io
import json
import logging
import shutil
import sys
import time
import zipfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import APIRouter
from pydantic import AliasChoices, BaseModel, Field, StringConstraints

from . import __version__, nodes, services, transitions
from .config import load_json, write_atomic
from .scenes import SCENE_ID
from .transfer import check_entries
from .updater import parse_version

if TYPE_CHECKING:
    from .app import App

log = logging.getLogger(__name__)

MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_ZIP_FILES = 2000


class ModInfo(BaseModel):
    name: str = Field(pattern=SCENE_ID.pattern)
    version: str = "0.0.0"
    description: str = ""
    min_dotstage: str = Field("0", validation_alias=AliasChoices("min_dotstage", "min_pyxel"))
    # for sharing mods (docs/extending/mods.md); all optional
    author: str = ""
    homepage: str = Field("", pattern=r"^(https?://\S+)?$")
    license: str = ""  # SPDX id, e.g. MIT
    tags: list[Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]*$")]] = []
    sizes: list[Annotated[str, StringConstraints(pattern=r"^\d+x\d+$")]] = []  # made or tested for
    preview: str = Field("", pattern=r"^([\w-]+/)*[\w.-]+\.(png|gif|jpe?g|webp)$|^$")  # image file in the mod folder


@dataclass
class Mod:
    info: ModInfo
    path: Path
    enabled: bool = True
    loaded: bool = False
    error: str = ""
    removable: bool = True  # False for --mods dev folders
    router: APIRouter | None = None  # routes the mod registered via api.router

    @property
    def page(self) -> str:
        """URL of the mod's own web page, "" if it has none."""
        return f"/ext/{self.info.name}/" if self.loaded and (self.path / "web" / "index.html").is_file() else ""


class ModAPI:
    """Everything a mod may use. Keep the reference from setup() to use it later (e.g. in a service)."""

    # building blocks
    register_node = staticmethod(nodes.register)
    register_service = staticmethod(services.register_service)
    register_transition = staticmethod(transitions.register_transition)
    Node, Widget, Group, Context = nodes.Node, nodes.Widget, nodes.Group, nodes.Context
    bind = staticmethod(nodes.bind)  # "{key:fmt}" placeholders -> text
    Service = services.Service
    get_json, get_bytes = staticmethod(services.get_json), staticmethod(services.get_bytes)
    post_form, post_json, post_bytes = (
        staticmethod(services.post_form), staticmethod(services.post_json), staticmethod(services.post_bytes))

    def __init__(self, app: App, mod: Mod):
        self._app = app
        self._mod = mod
        self.mod_dir = mod.path
        self.name = mod.info.name
        self.log = logging.getLogger(f"dotstage.mods.{mod.info.name}")

    @property
    def data(self) -> dict[str, Any]:
        """Data store, keys like "weather.temp"."""
        return self._app.ctx.data

    @property
    def assets(self):
        return self._app.assets

    @property
    def storage_dir(self) -> Path:
        """<data>/mod-data/<mod>/ for the mod's own files; survives updates and restarts."""
        path = self._app.data_dir / "mod-data" / self.name
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def display_size(self) -> tuple[int, int]:
        return (self._app.display.width, self._app.display.height)

    @property
    def brightness(self) -> int:
        """Current matrix brightness 0-100; 0 = display off (rendering and services pause)."""
        return self._app.display.brightness

    @property
    def scheduled_brightness(self) -> int:
        """Brightness the schedule asks for right now (outside its windows: the matrix setting)."""
        return self._app.settings.brightness_at(time.localtime())

    def has_service(self, service: Any) -> bool:
        """Whether this exact service object is still active (False once edited, disabled or deleted)."""
        return self._app.services.services.get(service.id) is service

    def set_brightness(self, value: int) -> None:
        """Temporary: not saved, the brightness schedule's next change overrides it."""
        self._app.display.set_brightness(max(0, min(100, int(value))))

    @property
    def router(self) -> APIRouter:
        """FastAPI router for HTTP and WebSocket routes, served under /api/ext/<mod>/ (login required)."""
        if self._mod.router is None:
            self._mod.router = APIRouter()
        return self._mod.router

    @property
    def scenes(self):
        return self._app.scenes

    def show_overlay(self, scene: dict | str, seconds: float) -> None:
        """Show a scene (JSON dict or saved scene id) on top of everything for some seconds."""
        if isinstance(scene, str):
            obj = self._app.scenes.scenes[scene]
        else:
            obj = self._app.scenes.parse_dict(scene)
        self._app.scenes.show_overlay(obj, seconds, time.monotonic())

    def notify(self, title: str, text: str = "", color: str = "#ffaa00", duration: float = 10) -> None:
        """Push a notification (list + overlay), same as POST /api/notify."""
        from .notifications import Notification

        self._app.notifications.push(
            Notification(title=title, text=text, color=color, duration=duration))

    def add_template(self, name: str, scene: dict) -> None:
        self._app.templates[f"{self.name}/{name}"] = scene


class ModManager:
    def __init__(self, app: App, data_dir: Path, extra: list[Path] | None = None):
        self.app = app
        self.dir = data_dir / "mods"
        self.state_path = data_dir / "mods.json"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.disabled: set[str] = set(load_json(self.state_path, {}).get("disabled", []))
        self.mods: dict[str, Mod] = {}
        builtin = Path(str(files("dotstage") / "mods_builtin"))
        folders = [(p, False) for p in sorted(builtin.iterdir()) if (p / "mod.json").exists()]
        folders += [(p, True) for p in sorted(self.dir.iterdir()) if p.is_dir() and not p.name.startswith(".")]
        folders += [(Path(p), False) for p in extra or []]
        for path, removable in folders:
            try:
                info = ModInfo.model_validate_json((path / "mod.json").read_text("utf-8"))
            except Exception as exc:  # noqa: BLE001 - shown in the UI
                log.warning("invalid mod in %s: %s", path, exc)
                info = ModInfo(name=path.name if SCENE_ID.match(path.name) else "invalid")
                self.mods[info.name] = Mod(info, path, error=f"mod.json: {exc}", removable=removable)
                continue
            self.mods[info.name] = Mod(info, path, info.name not in self.disabled, removable=removable)

    def load_all(self) -> None:
        for mod in self.mods.values():
            if mod.enabled and not mod.error:
                self._load(mod)

    def _load(self, mod: Mod) -> None:
        if parse_version(mod.info.min_dotstage)[0] > parse_version(__version__)[0]:  # rc.1 of a version counts as it
            mod.error = f"needs Dotstage {mod.info.min_dotstage}"
            return
        try:
            module_name = f"dotstage_mods.{mod.info.name}"
            spec = importlib.util.spec_from_file_location(
                module_name, mod.path / "__init__.py", submodule_search_locations=[str(mod.path)])
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module  # lets the mod import its own submodules
            spec.loader.exec_module(module)
            module.setup(ModAPI(self.app, mod))
            if (mod.path / "assets").is_dir():
                self.app.assets.extra_roots.append(mod.path / "assets")
            for tpl in sorted((mod.path / "templates").glob("*.json")):
                self.app.templates[f"{mod.info.name}/{tpl.stem}"] = json.loads(tpl.read_text("utf-8"))
            mod.loaded = True
            log.info("loaded mod %s %s", mod.info.name, mod.info.version)
        except Exception as exc:
            log.exception("mod %s failed to load", mod.info.name)
            mod.error = f"{type(exc).__name__}: {exc}"

    # --- management (web API); all take effect after a restart ---------------------------
    def set_enabled(self, name: str, enabled: bool) -> None:
        if name not in self.mods:
            raise KeyError(name)
        (self.disabled.discard if enabled else self.disabled.add)(name)
        write_atomic(self.state_path, json.dumps({"disabled": sorted(self.disabled)}).encode(), 0o600)

    def remove(self, name: str) -> None:
        mod = self.mods.get(name)
        if mod is None or not mod.removable:
            raise KeyError(name)
        shutil.rmtree(mod.path)
        del self.mods[name]

    def install_zip(self, content: bytes) -> str:
        """Unpack a mod zip (mod.json at the root or in one top folder) into <data>/mods/<name>."""
        check_entries(io.BytesIO(content), MAX_ZIP_FILES)
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
                raise ValueError("zip is too large")
            manifests = [i.filename for i in infos if i.filename.endswith("mod.json")
                         and i.filename.count("/") <= 1]
            if len(manifests) != 1:
                raise ValueError("zip must contain exactly one mod.json (at the top level)")
            prefix = manifests[0][: -len("mod.json")]
            info = ModInfo.model_validate_json(zf.read(manifests[0]))
            tmp = self.dir / f".{info.name}.tmp"
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir()
            root = tmp.resolve()
            try:
                for i in infos:
                    if not i.filename.startswith(prefix):
                        continue
                    dest = (tmp / i.filename[len(prefix):]).resolve()
                    if not dest.is_relative_to(root):
                        raise ValueError(f"unsafe path in zip: {i.filename}")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(i))
            except Exception:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
        target = self.dir / info.name
        shutil.rmtree(target, ignore_errors=True)
        tmp.rename(target)
        self.mods[info.name] = Mod(info, target, info.name not in self.disabled)
        return info.name
