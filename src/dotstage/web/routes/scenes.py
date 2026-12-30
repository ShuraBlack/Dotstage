"""Scenes, the scene editor, playlists and the built-in screens."""

from __future__ import annotations

import asyncio
import io
import json
import re
from functools import cache
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image, ImageDraw
from pydantic import ValidationError

from ... import screens
from ...editor import element_bounds, render_png
from ...nodes import REGISTRY
from ...nodes.decor import ICONS, icon_mask, is_icon, lucide_names
from ...scenes import SCREENS, Playlist, check_id
from ...services import SERVICE_TYPES
from ...transitions import TRANSITIONS
from . import bad_request, strict

if TYPE_CHECKING:
    from ...app import App


class PlaylistImport(Playlist):
    scenes: dict[str, dict[str, Any]] = {}


def router(app: App, auth: list[Any]) -> APIRouter:
    api = APIRouter(dependencies=auth)

    # --- types (for schema-generated editors) ---------------------------------------
    @cache  # types only change with a restart, and building all schemas is slow
    def types_json() -> bytes:
        return json.dumps({
            "nodes": {name: cls.model_json_schema() for name, cls in sorted(REGISTRY.items())},
            "services": {name: {**cls.model_json_schema(), "x-help": cls.help}
                         for name, cls in sorted(SERVICE_TYPES.items())},
            "transitions": ["none", *sorted(TRANSITIONS)],
        }, ensure_ascii=False, separators=(",", ":")).encode()

    @api.get("/api/types")
    async def types() -> Response:
        return Response(await asyncio.to_thread(types_json), media_type="application/json")

    # --- scenes ----------------------------------------------------------------------
    @api.get("/api/scenes")
    async def list_scenes() -> dict[str, Any]:
        return {sid: s.model_dump(mode="json") for sid, s in app.scenes.scenes.items()}

    @api.get("/api/scenes/{scene_id}")
    async def get_scene(scene_id: str) -> dict[str, Any]:
        if scene_id not in app.scenes.scenes:
            raise HTTPException(404, "no such scene")
        return app.scenes.scenes[scene_id].model_dump(mode="json")

    @api.put("/api/scenes/{scene_id}")
    async def put_scene(scene_id: str, body: dict[str, Any]) -> dict[str, bool]:
        try:
            check_id(scene_id)
            scene = app.scenes.parse_dict(body)
        except (ValueError, ValidationError) as exc:
            raise bad_request(exc) from exc
        app.scenes.save(scene_id, scene)
        return {"ok": True}

    @api.delete("/api/scenes/{scene_id}")
    async def delete_scene(scene_id: str) -> dict[str, bool]:
        try:
            app.scenes.delete(scene_id)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    # --- editor: render scenes that are not on the matrix -------------------------------
    def _parse(body: dict[str, Any]):
        try:
            return app.scenes.parse_dict(body)
        except (ValueError, ValidationError) as exc:
            raise bad_request(exc) from exc

    @api.put("/api/editor/scene")
    async def editor_scene(body: dict[str, Any], live: bool = False) -> dict[str, Any]:
        """Scene open in the editor -> live stream (WS /api/preview?source=editor) + element boxes.
        live=true: also on the matrix (live edit) until DELETE /api/editor/live or the editor closes."""
        scene = _parse(body)
        bounds = element_bounds(scene, app.ctx, app.scenes.size)
        app.editor.set_scene(scene)
        if live:
            app.editor.watch()  # counts as open right away, before its stream connects
            app.engine.live = _parse(body)  # own copy: the editor thread ticks the other one
        return {"bounds": bounds}

    @api.delete("/api/editor/live")
    async def editor_live_off() -> dict[str, bool]:
        app.engine.live = None
        return {"ok": True}

    @api.post("/api/render")
    async def render(body: dict[str, Any]) -> Response:
        png = await asyncio.to_thread(render_png, _parse(body), app.ctx, app.scenes.size)
        return Response(png, media_type="image/png")

    @api.get("/api/icons")
    async def icons() -> dict[str, list[str]]:
        """Names for the icon node: the pixel icons and all Lucide icons (use as "lucide:<name>")."""
        return {"pixel": list(ICONS), "lucide": list(lucide_names())}

    @api.get("/api/icons/{name}.png")
    async def icon_png(name: str, size: int = Query(24, ge=6, le=48)) -> Response:
        """White icon on transparent, for the picker."""
        if not is_icon(name):
            raise HTTPException(404, "no such icon")
        img = Image.new("RGBA", icon_mask(name, size).size, (255, 255, 255, 0))
        img.putalpha(icon_mask(name, size))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    @api.get("/api/fonts/{name}.png")
    async def font_png(name: str, size: int = Query(10, ge=4, le=64)) -> Response:
        """Sample text in white on transparent, drawn like on the matrix; size only counts for TrueType."""
        if app.assets.path("fonts", name) is None:
            raise HTTPException(404, "no such font")

        def png() -> bytes:
            font, text = app.assets.font(f"{name}:{size}"), "AaBbCc 0123 äöü"
            x, y, right, bottom = (int(v) for v in font.getbbox(text))
            img = Image.new("RGBA", (max(right - x, 1), max(bottom - y, 1)))
            draw = ImageDraw.Draw(img)
            draw.fontmode = "1"
            draw.text((-x, -y), text, font=font)
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return buf.getvalue()

        return Response(await asyncio.to_thread(png), media_type="image/png", headers={"Cache-Control": "no-store"})

    @api.get("/api/scenes/{scene_id}/thumb.png")
    async def scene_thumb(scene_id: str) -> Response:
        if scene_id not in app.scenes.scenes:
            raise HTTPException(404, "no such scene")
        copy = app.scenes.parse_dict(app.scenes.scenes[scene_id].model_dump())  # never tick the live one
        png = await asyncio.to_thread(render_png, copy, app.ctx, app.scenes.size)
        return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})

    @api.post("/api/scenes/{scene_id}/pin")
    async def pin_scene(scene_id: str) -> dict[str, bool]:
        try:
            app.scenes.pin(scene_id)
        except KeyError as exc:
            raise HTTPException(404, "no such scene") from exc
        return {"ok": True}

    @api.post("/api/unpin")
    async def unpin() -> dict[str, bool]:
        app.scenes.pin(None)
        return {"ok": True}

    def _skip(back: bool) -> dict[str, bool]:
        if app.scenes.pinned in app.scenes.scenes:
            raise HTTPException(409, "a scene is pinned; resume the playlist first")
        app.scenes.skip(back)
        return {"ok": True}

    @api.post("/api/next")
    async def next_scene() -> dict[str, bool]:
        return _skip(back=False)

    @api.post("/api/previous")
    async def previous_scene() -> dict[str, bool]:
        return _skip(back=True)

    @api.get("/api/playlist")
    async def get_playlist() -> Playlist:
        return app.scenes.playlist

    @api.put("/api/playlist")
    async def put_playlist(body: Playlist) -> dict[str, bool]:
        app.scenes.save_playlist(strict(body))
        return {"ok": True}

    # several playlists, one active
    def _playlist(pid: str) -> Playlist:
        if pid not in app.scenes.playlists:
            raise HTTPException(404, "unknown playlist")
        return app.scenes.playlists[pid]

    @api.get("/api/playlists")
    async def list_playlists() -> dict[str, Any]:
        return {"active": app.scenes.active, "playlists": [
            {"id": pid, "name": p.name or pid, "count": len(p.items), "timed": bool(p.windows),
             "scenes": sorted({i.scene for i in p.items})} for pid, p in app.scenes.playlists.items()]}

    @api.get("/api/playlists/{pid}")
    async def get_playlist_by_id(pid: str) -> Playlist:
        return _playlist(pid)

    @api.put("/api/playlists/{pid}")
    async def put_playlist_by_id(pid: str, body: Playlist) -> dict[str, bool]:
        try:
            app.scenes.save_playlist(strict(body), pid)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    @api.delete("/api/playlists/{pid}")
    async def delete_playlist(pid: str) -> dict[str, bool]:
        _playlist(pid)
        try:
            app.scenes.delete_playlist(pid)
        except ValueError as exc:
            raise bad_request(exc) from exc
        return {"ok": True}

    @api.post("/api/playlists/{pid}/activate")
    async def activate_playlist(pid: str) -> dict[str, bool]:
        _playlist(pid)
        app.scenes.select_playlist(pid)
        return {"ok": True}

    @api.get("/api/playlists/{pid}/export")
    async def export_playlist(pid: str) -> dict[str, Any]:
        """The playlist with the scenes it uses, so it can be imported on another Dotstage."""
        p = _playlist(pid)
        used = {i.scene for i in p.items} or set(app.scenes.scenes)  # empty list = all scenes
        return {"dotstage_playlist": 1, **p.model_dump(mode="json"), "name": p.name or pid, "scenes": {
            sid: s.model_dump(mode="json") for sid, s in app.scenes.scenes.items() if sid in used}}

    @api.post("/api/playlists/import")
    async def import_playlist(body: PlaylistImport) -> dict[str, Any]:
        """A new playlist from an export; its scenes are added unless one with that id exists."""
        strict(body)
        new = {}
        for sid, data in body.scenes.items():
            if sid in app.scenes.scenes:
                continue  # never overwrite your own scene
            try:
                check_id(sid)
                new[sid] = app.scenes.parse_dict(data)
            except (ValueError, ValidationError) as exc:
                raise bad_request(ValueError(f"scene {sid!r}: {exc}")) from exc
        base = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:50] or "playlist"
        pid, n = base, 2
        while pid in app.scenes.playlists:
            pid, n = f"{base}-{n}", n + 1
        for sid, scene in new.items():
            app.scenes.save(sid, scene)
        app.scenes.save_playlist(Playlist(name=body.name or pid, items=body.items), pid)
        return {"id": pid, "added_scenes": sorted(new), "kept_scenes": sorted(set(body.scenes) - set(new))}

    # --- built-in screens you can redesign (boot, notification, update) ---------------------------
    @api.get("/api/screens")
    async def list_screens() -> list[dict[str, Any]]:
        return [{"id": s, "custom": s in app.scenes.scenes} for s in SCREENS]

    @api.post("/api/screens/{screen}")
    async def customize_screen(screen: str) -> dict[str, str]:
        """Your own scene for this screen, starting from the built-in look (kept if it exists)."""
        if screen not in SCREENS:
            raise HTTPException(404, "unknown screen")
        if screen not in app.scenes.scenes:
            app.scenes.save(screen, app.scenes.parse_dict(screens.template(screen, app.scenes.size)))
        return {"id": screen}

    return api
