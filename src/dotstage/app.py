"""Wires everything together: settings -> display -> engine thread -> asyncio side."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import secrets
import time
from collections import deque
from importlib.resources import files
from pathlib import Path
from typing import Any

from . import backup, config, display, fit, screens, sysinfo, updater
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
from .services import base as services_base
from .wifi import WifiWatch

log = logging.getLogger(__name__)
WATCHDOG = 120  # seconds without a sign of life after which systemd restarts Dotstage
WEB_IDLE = 10  # seconds without a status poll after which the web UI counts as closed (it polls every 3 s)


class App:
    def __init__(self, data_dir: Path, backend: str | None = None, mod_paths: list[Path] | None = None):
        self.data_dir = data_dir
        logging.getLogger().addHandler(sysinfo.LOGS)  # for the System page; added once however many Apps
        self.settings = config.load(data_dir)
        services_base.home_location = lambda: (self.settings.latitude, self.settings.longitude)
        # matrix first: it needs root and drops privileges right after init
        self.display = display.create(backend or self.settings.backend, self.settings.matrix)
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            if backend != "preview":  # web server and mods as root: only when asked for by hand
                raise SystemExit("still running as root after starting the matrix: refusing to go on "
                                 "(the library should have switched to the dotstage user)")
            log.warning("running as root (--backend preview)")
        # boot animation on the matrix while everything else loads (no hardware -> nothing to show);
        # your own boot scene needs the mods for its elements, so it starts once they are loaded
        own_boot = (data_dir / "scenes" / "boot.json").is_file()
        self.boot = None if self.display.name == "preview" or own_boot else BootScreen.start(
            self.display, "dotstage", data_dir / "assets")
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
            f"dotstage/{p.name.removesuffix('.json')}": json.loads(p.read_text("utf-8"))
            for p in (files("dotstage") / "templates").iterdir() if p.name.endswith(".json")
        }
        # mods before scenes and services: those may use node/service types from mods
        self.mods = ModManager(self, data_dir, mod_paths)
        self.mods.load_all()
        self.scenes = SceneManager(data_dir, self.ctx.data, (self.display.width, self.display.height))
        if own_boot and self.display.name != "preview" and "boot" in self.scenes.scenes:
            self.boot = screens.SceneScreen(self.display, self.scenes.scenes["boot"], self.ctx)
        self.notifications = NotificationCenter(self)
        if not self.settings.notify_token:
            self.settings.notify_token = secrets.token_urlsafe(24)
            config.save(data_dir, self.settings)
        self.secrets = SecretStore(data_dir / "secrets.json")
        self.services = ServiceManager(data_dir, self.ctx.data, self.secrets)
        self.wifi = WifiWatch(self)
        self.engine = Engine(self.display, self.scenes, self.ctx, self.settings.fps,
                             transition=lambda: (self.settings.transition, self.settings.transition_time))
        self.editor = EditorPreview(self.ctx, (self.display.width, self.display.height))
        self.engine.live_ok = self.editor.alive
        self.restart_required = False
        self._servers: list = []
        self.https_port: int | None = None  # set while HTTPS is being served
        self.https_error = ""
        self.backup_error = ""  # why the last automatic backup or its upload failed
        self.web_seen = -WEB_IDLE  # monotonic time of the last status poll of a logged-in, visible tab
        self.ram_history: deque[tuple[float, float]] = deque(maxlen=90)  # (time, % used), 15 min
        # the Pi's own supply: too low now (None: unknown), when last, how often since the start
        self.undervoltage: dict[str, Any] = {"now": None, "last": None, "count": 0}
        self.cpu_history: deque[tuple[float, list[float], float | None]] = deque(maxlen=90)  # (time, % per core, °C)

    def templates_for(self, size: tuple[int, int], lang: str = "en", only: str = "") -> dict[str, dict]:
        """One template per name, translated to lang: the "name@WxH" variant made for the display,
        else the best fitting one scaled and centered (see fit.py). only: just this one."""
        variants: dict[str, dict[tuple[int, int], dict]] = {}
        for key, tpl in self.templates.items():
            name, _, variant = key.partition("@")
            if only and name != only:
                continue
            w, _, h = variant.partition("x")
            variants.setdefault(name, {})[(int(w), int(h)) if variant else fit.BASE] = tpl
        out = {}
        for name, by_size in variants.items():
            base = fit.best_variant(by_size, size)
            if base is not None:
                out[name] = localize_template(fit.fit(by_size[base], base, size), lang)
        return out

    def request_restart(self) -> None:
        """Exit cleanly; systemd (Restart=always) starts the new process."""
        log.info("restart requested")
        for server in self._servers:
            server.should_exit = True

    async def _schedule(self) -> None:
        """Applies settings.schedule and the playlists' time windows when their target changes (window
        start/end, edits, schedule_on); manual changes in between stay until the next change. At brightness 0 (scheduled or
        manual) rendering and service fetching pause."""
        applied, ticks, last_cores, failed = None, 0, [], False
        while True:
            try:
                if ticks % 5 == 0 and (mem := sysinfo.memory())["total"]:  # every 10 s, for the System page
                    self.ram_history.append((time.time(), 100 * (mem["total"] - mem["available"]) / mem["total"]))
                if ticks % 5 == 0 and (cores := sysinfo.core_jiffies()):
                    if len(cores) == len(last_cores):  # the first reading only sets the start
                        self.cpu_history.append((time.time(), sysinfo.core_load(last_cores, cores), sysinfo.cpu_temp()))
                    last_cores = cores
                ticks += 1
                self._check_voltage()
                self.scenes.follow_plan(self.settings.schedule_on)
                target = self.settings.brightness_at(time.localtime(), time.monotonic() - self.web_seen < WEB_IDLE)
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
                failed = False
            except Exception:  # e.g. SD card full: the schedule must go on
                if not failed:  # once, not every 2 s
                    log.exception("schedule step failed")
                failed = True
            await asyncio.sleep(2)

    def _check_voltage(self) -> None:
        low, seen = sysinfo.undervoltage(), self.undervoltage
        if low:
            if not seen["now"]:
                seen["count"] += 1
                if seen["count"] == 1:  # once: it can come and go every few seconds
                    log.warning("undervoltage: the Pi's power supply drops too low, the matrix may flicker")
            seen["last"] = time.time()
        seen["now"] = low

    async def _watchdog(self) -> None:
        """Tells systemd that the render thread and this event loop still run. Switched on from here, not
        with WatchdogSec= in the unit: after a rollback, a version without this would be killed over and over."""
        sysinfo.sd_notify(f"WATCHDOG_USEC={WATCHDOG * 1_000_000}")
        stuck = False
        while True:
            if self.engine.alive():
                stuck = False
                sysinfo.sd_notify("WATCHDOG=1")
            elif not stuck:
                stuck = True
                log.error("the render thread is stuck, systemd restarts Dotstage unless it recovers")
            await asyncio.sleep(10)

    async def _backups(self) -> None:
        """settings.backup: checked every 10 min, the first time 10 min after the start."""
        wait = 0
        while True:
            await asyncio.sleep(600)
            wait -= 1
            if wait <= 0 and backup.due(self.settings, self.data_dir, time.time()):
                try:
                    self.backup_error = await asyncio.to_thread(backup.make, self)
                except Exception as exc:  # e.g. disk full: every try can write hundreds of MB
                    wait = 36  # 6 hours
                    log.exception("backup failed")
                    self.backup_error = str(exc) or type(exc).__name__

    async def _serve_https(self, web) -> None:
        """Second server with TLS next to the plain HTTP one (webhooks keep working over HTTP).
        Errors (no openssl, port taken, bad files) only disable HTTPS, shown under System."""
        import socket

        import uvicorn

        from . import tls

        class Quiet(uvicorn.Server):  # the HTTP server owns the signal handlers
            def capture_signals(self):
                return contextlib.nullcontext()

        s = self.settings
        try:
            if s.https_cert or s.https_key:
                cert, key = Path(s.https_cert), Path(s.https_key)
                if not (cert.is_file() and key.is_file()):
                    raise ValueError("certificate or key file not found")
            else:
                cert, key = await asyncio.to_thread(tls.ensure, self.data_dir)
            server = Quiet(uvicorn.Config(web, ssl_certfile=str(cert), ssl_keyfile=str(key), lifespan="off",
                                          log_level="warning", access_log=False))
            names = await asyncio.to_thread(tls.hosts)
            server.config.load()  # raises on unreadable or mismatched files
            sock = socket.create_server((s.web_host, s.https_port))  # raises if the port is taken
        except Exception as exc:  # noqa: BLE001 - any failure: stay on HTTP and show why
            self.https_error = str(exc) or type(exc).__name__
            log.error("HTTPS disabled: %s", self.https_error)
            return
        self._servers.append(server)
        self.https_port = s.https_port
        log.info("web UI on https://%s:%d", s.web_host, s.https_port)
        renew = None if s.https_cert or s.https_key else asyncio.create_task(
            self._renew_cert(server.config.ssl, names))
        try:
            await server.serve(sockets=[sock])
        finally:
            self.https_port = None
            if renew:
                renew.cancel()

    async def _renew_cert(self, context, names: list[str]) -> None:
        """A new address (DHCP, another network): new connections get a certificate that covers it."""
        from . import tls

        while True:
            await asyncio.sleep(60)
            try:
                now = await asyncio.to_thread(tls.hosts)
                if set(now) <= set(names):  # nothing new (or just offline)
                    continue
                context.load_cert_chain(*await asyncio.to_thread(tls.ensure, self.data_dir, now))
                names = now
            except Exception:  # keep the old one, try again
                log.exception("renewing the HTTPS certificate failed")

    def set_globals(self, values: dict, save: bool = True) -> None:
        """Your own values (colors, texts, numbers) -> placeholders {global.<name>} everywhere."""
        if save:
            config.write_atomic(self.data_dir / "globals.json",
                                json.dumps(values, indent=2, ensure_ascii=False).encode())
        for key in [k for k in self.ctx.data.copy() if k.startswith("global.")]:  # services write meanwhile
            self.ctx.data.pop(key, None)
        self.ctx.data.update({f"global.{k}": v for k, v in values.items()})
        self.globals = dict(values)

    async def _update_screen(self) -> None:
        """Boot animation + "Updating" on the matrix while the root updater installs; it restarts
        Dotstage when done, otherwise (error) the scenes come back."""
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
                scene = self.scenes.scenes.get("update") or self.scenes.parse_dict(
                    screens.template("update", self.scenes.size))
                screen = screens.SceneScreen(self.display, scene, self.ctx)
                self.engine.hold = True
            elif not installing and screen is not None:
                await asyncio.to_thread(screen.finish, 0)
                screen = None
                self.engine.hold = False
                self.engine.redraw()  # the engine thread draws the scene again: only one thread at the panel
            await asyncio.sleep(1)

    async def run(self) -> None:
        log.info("display %s %dx%d", self.display.name, self.display.width, self.display.height)
        if updater.needs_migration() and updater.installed():
            # paths, user and units still carry the old name: the root updater renames them right away
            log.info("installed as Pyxel, asking the updater to rename it to Dotstage")
            updater.request(self.data_dir, "check")
        import uvicorn

        from .web.api import create_api

        if self.boot:
            await asyncio.to_thread(self.boot.finish)
            self.boot = None
        self.engine.start()
        self.services.start()
        web = create_api(self)
        server_config = uvicorn.Config(
            web, host=self.settings.web_host, port=self.settings.web_port,
            log_level="warning", access_log=False,
        )
        self._servers = [uvicorn.Server(server_config)]
        log.info("web UI on http://%s:%d", self.settings.web_host, self.settings.web_port)
        tasks = [asyncio.create_task(self._update_screen()), asyncio.create_task(self._schedule()),
                 asyncio.create_task(self.wifi.run()), asyncio.create_task(self._backups()),
                 asyncio.create_task(self._watchdog())]
        if self.settings.https:
            tasks.append(asyncio.create_task(self._serve_https(web)))
        try:
            await self._servers[0].serve()
        finally:
            for server in self._servers[1:]:
                server.should_exit = True
            if self.settings.https:
                await asyncio.wait([tasks[-1]], timeout=3)  # the HTTPS server closes its connections
            for task in tasks:
                task.cancel()
            await self.services.stop()
            self.engine.stop()
