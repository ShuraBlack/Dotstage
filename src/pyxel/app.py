"""Wires everything together: settings -> display -> engine thread -> asyncio side."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import time
from importlib.resources import files
from pathlib import Path

from . import config, display, updater
from .assets import AssetManager
from .boot import BootScreen
from .editor import EditorPreview
from .engine import Engine
from .i18n import localize_template
from .mods import ModManager
from .nodes import Context
from .notifications import NotificationCenter
from .scenes import SceneManager
from .secrets_store import SecretStore
from .services import ServiceManager

log = logging.getLogger(__name__)


class App:
    def __init__(self, data_dir: Path, backend: str | None = None, mod_paths: list[Path] | None = None):
        self.data_dir = data_dir
        self.settings = config.load(data_dir)
        # matrix first: it needs root and drops privileges right after init
        self.display = display.create(backend or self.settings.backend, self.settings.matrix)
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            log.warning("still running as root (preview backend or drop_priv_user unset)")
        # boot animation on the matrix while everything else loads (no hardware -> nothing to show)
        self.boot = None if self.display.name == "preview" else BootScreen.start(
            self.display, self.settings.boot_animation, data_dir / "assets")
        self.assets = AssetManager(data_dir / "assets")
        self.ctx = Context(data={}, assets=self.assets)
        self.globals: dict = {}
        try:
            self.set_globals(json.loads((data_dir / "globals.json").read_text("utf-8")), save=False)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            log.exception("ignoring broken globals.json")
        self.templates: dict[str, dict] = {
            f"pyxel/{p.name.removesuffix('.json')}": json.loads(p.read_text("utf-8"))
            for p in (files("pyxel") / "templates").iterdir() if p.name.endswith(".json")
        }
        # mods before scenes and services: those may use node/service types from mods
        self.mods = ModManager(self, data_dir, mod_paths)
        self.mods.load_all()
        self.scenes = SceneManager(data_dir, self.ctx.data, (self.display.width, self.display.height))
        self.notifications = NotificationCenter(self)
        if not self.settings.notify_token:
            self.settings.notify_token = secrets.token_urlsafe(24)
            config.save(data_dir, self.settings)
        self.secrets = SecretStore(data_dir / "secrets.json")
        self.services = ServiceManager(data_dir, self.ctx.data, self.secrets)
        self.engine = Engine(self.display, self.scenes, self.ctx, self.settings.fps,
                             transition=lambda: (self.settings.transition, self.settings.transition_time))
        self.editor = EditorPreview(self.ctx, (self.display.width, self.display.height))
        self.restart_required = False
        self._server = None

    def templates_for(self, size: tuple[int, int], lang: str = "en") -> dict[str, dict]:
        """One template per name: the "name@WxH" variant matching the display, else the plain one,
        translated to lang."""
        out: dict[str, dict] = {}
        for key, tpl in self.templates.items():
            name, _, variant = key.partition("@")
            if variant == f"{size[0]}x{size[1]}" or (not variant and name not in out):
                out[name] = tpl
        return {name: localize_template(tpl, lang) for name, tpl in out.items()}

    def request_restart(self) -> None:
        """Exit cleanly; systemd (Restart=always) starts the new process."""
        log.info("restart requested")
        if self._server:
            self._server.should_exit = True

    async def _schedule(self) -> None:
        """Applies settings.schedule when its target changes (window start/end, edits); manual
        brightness changes in between stay until the next change. At brightness 0 (scheduled or
        manual) rendering and service fetching pause."""
        applied = None
        while True:
            target = self.settings.brightness_at(time.localtime())
            if target != applied:
                self.display.set_brightness(target)
                applied = target
            off = self.display.brightness == 0
            if off != self.engine.paused:
                log.info("display %s", "off: pausing rendering and services" if off else "on: resuming")
                self.engine.paused = off
                if off:
                    await self.services.pause()
                else:
                    self.services.resume()
            await asyncio.sleep(2)

    def set_globals(self, values: dict, save: bool = True) -> None:
        """Your own values (colors, texts, numbers) -> placeholders {global.<name>} everywhere."""
        if save:
            path = self.data_dir / "globals.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(values, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        for key in [k for k in self.ctx.data if k.startswith("global.")]:
            self.ctx.data.pop(key, None)
        self.ctx.data.update({f"global.{k}": v for k, v in values.items()})
        self.globals = dict(values)

    async def _update_screen(self) -> None:
        """Boot animation + "Updating" on the matrix while the root updater installs; it restarts
        Pyxel when done, otherwise (error) the scenes come back."""
        screen = None
        while True:
            try:
                status = updater.read_status(self.data_dir)
            except (OSError, ValueError):
                status = {}
            # shortcut: a run killed mid-install leaves "installing" behind, so trust it for 30 min only
            installing = (status.get("state") == "installing"
                          and time.time() - status.get("updated_at", 0) < 1800)
            if installing and screen is None:
                screen = await asyncio.to_thread(
                    BootScreen.start, self.display, self.settings.boot_animation or "pyxel",
                    self.data_dir / "assets", "Updating", self.assets.font(""))
                self.engine.hold = screen is not None
            elif not installing and screen is not None:
                await asyncio.to_thread(screen.finish, 0)
                screen = None
                self.engine.hold = False
                self.display.show(self.engine.frame)
            await asyncio.sleep(1)

    async def run(self) -> None:
        log.info("display %s %dx%d", self.display.name, self.display.width, self.display.height)
        import uvicorn

        from .web.api import create_api

        if self.boot:
            await asyncio.to_thread(self.boot.finish)
            self.boot = None
        self.engine.start()
        self.services.start()
        server_config = uvicorn.Config(
            create_api(self), host=self.settings.web_host, port=self.settings.web_port,
            log_level="warning", access_log=False,
        )
        self._server = uvicorn.Server(server_config)
        log.info("web UI on http://%s:%d", self.settings.web_host, self.settings.web_port)
        tasks = [asyncio.create_task(self._update_screen()), asyncio.create_task(self._schedule())]
        try:
            await self._server.serve()
        finally:
            for task in tasks:
                task.cancel()
            await self.services.stop()
            self.engine.stop()
