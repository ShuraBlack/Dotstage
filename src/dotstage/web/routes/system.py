"""The System page: settings, load and log, export and backups, Wi-Fi, updates."""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError, field_validator
from starlette.background import BackgroundTask

from ... import __version__, backup, config, sysinfo, transfer, updater
from ...assets import KINDS
from ...wifi import WifiError
from . import bad_request

if TYPE_CHECKING:
    from ...app import App

log = logging.getLogger(__name__)

MAX_IMPORT = 2 * 1024 * 1024 * 1024  # a whole setup with videos
RESTART_KEYS = {"backend", "fps", "matrix", "web_host", "web_port", "https", "https_port", "https_cert", "https_key"}


class Brightness(BaseModel):
    value: int


class ScheduleSwitch(BaseModel):
    on: bool


class WifiNetwork(BaseModel):
    ssid: str = Field(min_length=1, max_length=32)
    password: str = Field("", pattern=r"^$|^[ -~]{8,63}$", description="WPA2: 8-63 characters; empty = open")
    connect: bool = True

    @field_validator("ssid")
    @classmethod
    def _ssid_bytes(cls, v: str) -> str:
        if len(v.encode()) > 32:
            raise ValueError("network names have at most 32 bytes")
        return v


def _only_brightness(old: dict[str, Any], new: dict[str, Any]) -> bool:
    return {k for k in new if old.get(k) != new[k]} <= {"brightness"}


def router(app: App, auth: list[Any]) -> APIRouter:
    api = APIRouter(dependencies=auth)

    # --- SD card (Assets and Mods pages), RAM, CPU and Python (System page) -------------------------
    @api.get("/api/system/storage")
    async def storage() -> dict[str, Any]:
        return await asyncio.to_thread(sysinfo.storage, app.data_dir, app.assets.root, KINDS,
                                       list(app.mods.mods.values()))

    @api.get("/api/system/memory")
    async def memory() -> dict[str, Any]:
        """Now, plus % used every 10 s over the last 15 minutes ([[unix time, %], …])."""
        return {**sysinfo.memory(), "history": list(app.ram_history)}

    @api.get("/api/system/cpu")
    async def cpu() -> dict[str, Any]:
        """Load per core every 10 s over the last 15 minutes ([[unix time, [% per core], °C or None], …]),
        the cores reserved with isolcpus and undervoltage since the start."""
        return {"isolated": sysinfo.isolated_cores(), "undervoltage": app.undervoltage, "history": list(app.cpu_history)}

    @api.get("/api/system/python")
    async def python() -> dict[str, Any]:
        """Python version and behaviour; loop_ms = how long the event loop took to come back to this request."""
        start = time.perf_counter()
        await asyncio.sleep(0)
        delay = 1000 * (time.perf_counter() - start)
        return {**sysinfo.python(), "tasks": len(asyncio.all_tasks()), "loop_ms": round(delay, 2)}

    @api.get("/api/system/logs")
    async def logs(after: int = 0) -> list[dict[str, Any]]:
        """Log lines since number `after` (0 = all kept, the last 1000)."""
        return sysinfo.LOGS.since(after)

    # --- settings & system ----------------------------------------------------------------
    @api.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        return {
            "settings": app.settings.model_dump(mode="json", exclude={"password_hash", "backup_password"}),
            "schema": config.Settings.model_json_schema(),
            "restart_required": app.restart_required,
            "https": {"port": app.https_port, "error": app.https_error,
                      "own_ca": (app.data_dir / "tls" / "ca.crt").is_file()},
        }

    @api.put("/api/settings")
    async def put_settings(body: dict[str, Any]) -> dict[str, bool]:
        try:
            new = config.Settings.model_validate(
                {**body, "password_hash": app.settings.password_hash,  # empty = keep the stored one
                 "backup_password": body.get("backup_password") or app.settings.backup_password},
                context=config.STRICT)
        except ValidationError as exc:
            raise bad_request(exc) from exc
        old = app.settings.model_dump()
        config.save(app.data_dir, new)
        app.settings = new
        if new.matrix.brightness != old["matrix"]["brightness"]:
            app.display.set_brightness(new.matrix.brightness)
        changed = {k for k, v in new.model_dump().items() if old[k] != v}
        if changed & RESTART_KEYS and not (
            changed == {"matrix"} and _only_brightness(old["matrix"], new.matrix.model_dump())
        ):
            app.restart_required = True
        return {"ok": True, "restart_required": app.restart_required}

    @api.post("/api/brightness")
    async def brightness(body: Brightness) -> dict[str, bool]:
        value = max(0, min(100, body.value))
        app.display.set_brightness(value)
        app.settings.matrix.brightness = value
        config.save(app.data_dir, app.settings)
        return {"ok": True}

    @api.post("/api/schedule")
    async def schedule_switch(body: ScheduleSwitch) -> dict[str, bool]:
        """Follow the schedule (brightness and playlists by time of day) or not; applied within 2 s."""
        app.settings.schedule_on = body.on
        config.save(app.data_dir, app.settings)
        return {"ok": True}

    # --- whole setup: export / import (System) --------------------------------------------
    def _temp_zip() -> Path:
        fd, name = tempfile.mkstemp(suffix=".zip", dir=app.data_dir)  # not /tmp: may be RAM on a Pi
        os.close(fd)
        return Path(name)

    @api.get("/api/export")
    async def export_all(keys: bool = False, extras: bool = False) -> FileResponse:
        """Scenes, playlists, services (API keys only with keys=true), globals, settings, assets;
        extras=true: also location, account logins, hardware & server settings and mods."""
        path = _temp_zip()
        try:
            await asyncio.to_thread(transfer.export_zip, app, path, keys, extras)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return FileResponse(path, media_type="application/zip", filename=f"dotstage-{time.strftime('%Y-%m-%d')}.zip",
                            background=BackgroundTask(path.unlink, missing_ok=True))

    @api.get("/api/backups")
    async def list_backups() -> dict[str, Any]:
        return {"files": [{"name": p.name, "bytes": (st := p.stat()).st_size, "time": st.st_mtime}
                          for p in reversed(backup.files(app.data_dir))], "error": app.backup_error}

    @api.post("/api/backups")
    async def backup_now() -> dict[str, str]:
        try:
            app.backup_error = await asyncio.to_thread(backup.make, app)
        except OSError as exc:
            raise bad_request(exc) from exc
        return {"error": app.backup_error}

    @api.get("/api/backups/{name}")
    async def get_backup(name: str) -> FileResponse:
        # from the folder's listing, not built from the request: nothing the browser sends reaches the path
        path = next((p for p in backup.files(app.data_dir) if p.name == name), None)
        if path is None or not path.is_file():
            raise HTTPException(404, "no such backup")
        return FileResponse(path, media_type="application/zip", filename=name)

    @api.post("/api/import")
    async def import_all(file: UploadFile, extras: str = "") -> dict[str, Any]:
        """Apply an export: same ids are overwritten, the rest stays; returns what was skipped and why.
        extras: comma-separated parts of transfer.EXTRAS to apply too, if the file has them."""
        if (file.size or 0) > MAX_IMPORT:
            raise HTTPException(413, "file too large")
        try:  # straight from starlette's temporary file
            report = await asyncio.to_thread(transfer.import_zip, app, file.file, set(extras.split(",")))
        except ValueError as exc:
            raise bad_request(exc) from exc
        for svc in report.pop("_services"):
            try:
                app.services.put(svc)
            except Exception as exc:  # the other services still go in
                log.exception("import: service %s failed", svc.id)
                report["services"].remove(svc.id)
                report["skipped"][f"service {svc.id}"] = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        app.restart_required = app.restart_required or report["restart_required"]
        app.engine.redraw()
        return report

    @api.post("/api/restart")
    async def restart() -> dict[str, bool]:
        app.request_restart()
        return {"ok": True}

    # --- Wi-Fi (NetworkManager, see dotstage.wifi) ---------------------------------------------
    async def nm(fn, *args):
        if not app.wifi.enabled:
            raise HTTPException(400, "Wi-Fi management needs NetworkManager (Raspberry Pi OS)")
        try:
            return await asyncio.to_thread(fn, *args)
        except WifiError as exc:
            msg = str(exc)
            if "privileges" in msg.lower() or "not authorized" in msg.lower():
                msg += " (Dotstage may not change networks yet: run the installer again with the option 'wifi')"
            raise HTTPException(400, msg) from None

    async def saved_network(name: str) -> str:
        """Only saved Wi-Fi networks, never the hotspot or a wired connection."""
        if name not in {n["name"] for n in await nm(app.wifi.nm.saved)}:
            raise HTTPException(404, "no saved Wi-Fi network with this name")
        return name

    @api.get("/api/wifi")
    async def wifi_state() -> dict[str, Any]:
        w = app.wifi
        ssid, psk = w.credentials()
        saved = await nm(w.nm.saved) if w.enabled else []
        return {"available": w.enabled, "status": w.status, "saved": saved, "error": w.error,
                "hotspot": {"ssid": ssid, "password": psk, "ip": "10.42.0.1"}}

    @api.get("/api/wifi/scan")
    async def wifi_scan() -> list[dict[str, Any]]:
        if app.wifi.status["mode"] == "hotspot":  # the chip can't scan while it is the access point
            return app.wifi.last_scan
        found = await nm(app.wifi.nm.scan)
        app.wifi.last_scan = found
        return found

    @api.post("/api/wifi")
    async def wifi_add(body: WifiNetwork) -> dict[str, bool]:
        await nm(app.wifi.nm.add, body.ssid, body.password)
        if body.connect:
            app.wifi.task = asyncio.create_task(app.wifi.connect_later(body.ssid))
        return {"ok": True}

    @api.post("/api/wifi/{name}/connect")
    async def wifi_connect(name: str) -> dict[str, bool]:
        app.wifi.task = asyncio.create_task(app.wifi.connect_later(await saved_network(name)))
        return {"ok": True}

    @api.delete("/api/wifi/{name}")
    async def wifi_delete(name: str) -> dict[str, bool]:
        await nm(app.wifi.nm.delete, await saved_network(name))
        return {"ok": True}

    # --- updates (performed by the root updater service, see dotstage.updater) -------------------
    @api.get("/api/update")
    async def update_status() -> dict[str, Any]:
        state = updater.read_state(updater.PREFIX)
        return {
            **updater.read_status(app.data_dir),
            "installed": updater.installed(),
            "running_version": __version__,
            "repo": state.get("repo", ""),
            "previous": Path(state["previous"]).name if state.get("previous") else "",
            "pending": (app.data_dir / updater.REQUEST).exists(),
            "log": updater.read_log(app.data_dir),
        }

    @api.post("/api/poweroff")
    async def poweroff() -> dict[str, bool]:
        if not updater.installed():  # the root updater service does it
            raise HTTPException(409, "shutting down needs the full install (install.sh)")
        updater.request(app.data_dir, "poweroff")
        return {"ok": True}

    @api.post("/api/update/{action}")
    async def update_action(action: str) -> dict[str, bool]:
        if not updater.installed():
            raise HTTPException(409, "updater not installed (install.sh sets it up)")
        try:
            updater.request(app.data_dir, action)
        except ValueError as exc:
            raise HTTPException(404, "unknown action") from exc
        return {"ok": True}

    return api
