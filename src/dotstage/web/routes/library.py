"""Templates, mods and assets."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse

from ...assets import KINDS, check_name
from ...editor import render_png
from ...i18n import LANGS
from . import MAX_UPLOAD, bad_request

if TYPE_CHECKING:
    from ...app import App

MAX_VIDEO = 300 * 1024 * 1024


def router(app: App, auth: list[Any]) -> APIRouter:
    api = APIRouter(dependencies=auth)

    # --- templates & mods ----------------------------------------------------------------
    @api.get("/api/templates")
    async def templates(lang: str = "en") -> dict[str, Any]:
        return await asyncio.to_thread(app.templates_for, app.scenes.size, lang if lang in LANGS else "en")

    thumb_lock = asyncio.Lock()  # the gallery asks for several at once: one at a time leaves the matrix its CPU

    @api.get("/api/templates/thumb.png")
    async def template_thumb(name: str, lang: str = "en") -> Response:
        def png() -> bytes | None:
            tpl = app.templates_for(app.scenes.size, lang if lang in LANGS else "en", only=name).get(name)
            return render_png(app.scenes.parse_dict(tpl), app.ctx, app.scenes.size) if tpl else None

        async with thumb_lock:
            data = await asyncio.to_thread(png)
        if data is None:
            raise HTTPException(404, "no such template")
        return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})

    @api.get("/api/mods")
    async def list_mods() -> list[dict[str, Any]]:
        return [
            {**m.info.model_dump(), "enabled": m.info.name not in app.mods.disabled,
             "loaded": m.loaded, "error": m.error, "removable": m.removable, "page": m.page}
            for m in list(app.mods.mods.values())  # an upload may add one meanwhile
        ]

    @api.get("/api/mods/{name}/preview")
    async def mod_preview(name: str) -> FileResponse:
        """The image named by "preview" in the mod's mod.json (the Mods page card)."""
        mod = app.mods.mods.get(name)
        path = (mod.path / mod.info.preview).resolve() if mod and mod.info.preview else None
        if path is None or not path.is_file() or not path.is_relative_to(mod.path.resolve()):
            raise HTTPException(404, "no preview")
        return FileResponse(path)

    mods_lock = asyncio.Lock()  # one after another, but off the event loop: a big mod takes seconds

    @api.post("/api/mods")
    async def upload_mod(file: UploadFile) -> dict[str, str]:
        content = await file.read(MAX_UPLOAD + 1)
        if len(content) > MAX_UPLOAD:
            raise HTTPException(413, "file too large")
        try:
            async with mods_lock:
                name = await asyncio.to_thread(app.mods.install_zip, content)
        except Exception as exc:
            raise bad_request(exc) from exc
        app.restart_required = True
        return {"name": name}

    @api.post("/api/mods/{name}/{action}")
    async def toggle_mod(name: str, action: str) -> dict[str, bool]:
        if action not in ("enable", "disable"):
            raise HTTPException(404, "unknown action")
        try:
            app.mods.set_enabled(name, action == "enable")
        except KeyError as exc:
            raise HTTPException(404, "no such mod") from exc
        app.restart_required = True
        return {"ok": True}

    @api.delete("/api/mods/{name}")
    async def delete_mod(name: str) -> dict[str, bool]:
        try:
            async with mods_lock:
                await asyncio.to_thread(app.mods.remove, name)
        except KeyError as exc:
            raise HTTPException(404, "no such mod or not removable") from exc
        app.restart_required = True
        return {"ok": True}

    # --- assets ------------------------------------------------------------------------
    def _kind(kind: str) -> str:
        if kind not in KINDS:
            raise HTTPException(404, "unknown asset kind")
        return kind

    @api.get("/api/assets/{kind}")
    async def list_assets(kind: str, builtin: bool = False) -> list[str]:
        return app.assets.files(_kind(kind), builtin)

    @api.post("/api/assets/{kind}")
    async def upload_asset(kind: str, file: UploadFile) -> dict[str, str]:
        if _kind(kind) == "videos":  # big: copy from starlette's spooled temp file in chunks
            chunks = iter(lambda: file.file.read(1024 * 1024), b"")
            try:
                await asyncio.to_thread(app.assets.save_stream, kind, file.filename or "", chunks,
                                        MAX_VIDEO)
            except ValueError as exc:
                raise bad_request(exc) from exc
            return {"name": file.filename or ""}
        content = await file.read(MAX_UPLOAD + 1)
        if len(content) > MAX_UPLOAD:
            raise HTTPException(413, "file too large")
        try:
            await asyncio.to_thread(app.assets.save, kind, file.filename or "", content)
        except Exception as exc:
            raise bad_request(exc) from exc
        return {"name": file.filename or ""}

    @api.get("/api/assets/{kind}/{name}")
    async def get_asset(kind: str, name: str) -> FileResponse:
        try:
            path = app.assets.root / _kind(kind) / check_name(kind, name)
        except ValueError as exc:
            raise bad_request(exc) from exc
        if not path.is_file():
            raise HTTPException(404, "not found")
        return FileResponse(path)

    @api.delete("/api/assets/{kind}/{name}")
    async def delete_asset(kind: str, name: str) -> dict[str, bool]:
        try:
            app.assets.delete(_kind(kind), name)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    return api
