"""Doom (shareware episode) in the browser (page /ext/doom/), shown on the matrix like the retro mod.

The engine is jacobenget/doom.wasm (GPL-2.0, Chocolate Doom via doomgeneric, the shareware DOOM1.WAD
built in). It is not shipped with Dotstage: the first start downloads it from a pinned commit, checks
its SHA-256 and keeps it in <data>/mod-data/doom/doom.wasm. Frames come over the WebSocket
/api/ext/doom/stream exactly like the retro stream (raw RGB at matrix size, "ok" per frame, "stop"
returns the matrix to the playlist). Doom's six save slots live on the Pi (<data>/mod-data/doom/saves/).
"""

from __future__ import annotations

import hashlib
import time

from fastapi import HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from PIL import Image
from pydantic import Field, PrivateAttr

from dotstage.mods_builtin.retro import LINGER, read_body, write_atomic

ENGINE_URL = ("https://raw.githubusercontent.com/jacobenget/doom.wasm/"
              "25ea598859a7dba4e2f86ea0354d583e1b3f5ecd/examples/browser/assets/doom.wasm")  # v0.1.0
ENGINE_SHA256 = "8edfe49a7583fd975199969302d8e9adcf8e714d0af72bf3e672f991fd810faa"
ENGINE_MAX = 8 * 1024 * 1024
SLOTS = 6  # Doom's save menu
MAX_SAVE = 1024 * 1024  # vanilla saves stay under 180 KB


class Screen:
    """Latest frame from the browser, shared by the stream and the doom_screen element."""

    frame: Image.Image | None = None
    count = 0


def setup(api) -> None:
    @api.register_node("doom_screen")
    class DoomScreen(api.Node):
        """The game picture from the Doom page (also usable in your own scenes)."""

        update_hz: float = Field(60, ge=0)

        _seen: int = PrivateAttr(-1)

        def update(self, now, ctx):
            if Screen.count != self._seen:
                self._seen = Screen.count
                self.mark_dirty()

        def draw(self, img, draw, ctx):
            if Screen.frame is not None:
                img.paste(Screen.frame, (self.x, self.y))

    engine = api.storage_dir / "doom.wasm"

    @api.router.get("/engine")
    async def get_engine() -> Response:
        if not engine.is_file():
            try:
                data = await api.get_bytes(ENGINE_URL, timeout=60, limit=ENGINE_MAX)
            except Exception as e:  # offline, GitHub down …: the page shows the reason
                raise HTTPException(502, f"could not download the Doom engine: {e}") from e
            if hashlib.sha256(data).hexdigest() != ENGINE_SHA256:
                raise HTTPException(502, "downloaded Doom engine has the wrong checksum")
            write_atomic(engine, data)
        return Response(engine.read_bytes(), media_type="application/wasm")

    def save_path(slot: int):
        if not 0 <= slot < SLOTS:
            raise HTTPException(404, "unknown save slot")
        return api.storage_dir / "saves" / f"{slot}.dsg"

    @api.router.get("/saves")
    async def list_saves() -> list[int]:
        return [slot for slot in range(SLOTS) if save_path(slot).is_file()]

    @api.router.get("/saves/{slot}")
    async def get_save(slot: int) -> Response:
        path = save_path(slot)
        if not path.is_file():
            raise HTTPException(404, "no save yet")
        return Response(path.read_bytes(), media_type="application/octet-stream", headers={"Cache-Control": "no-store"})

    @api.router.put("/saves/{slot}")
    async def put_save(slot: int, request: Request) -> dict:
        path = save_path(slot)
        write_atomic(path, await read_body(request, MAX_SAVE))
        return {"ok": True}

    @api.router.websocket("/stream")
    async def stream(ws: WebSocket) -> None:
        await ws.accept()
        overlay = api.scenes.parse_dict(  # here, not in setup(): mods load before the scene manager
            {"type": "scene", "name": "Doom", "transition": "none", "children": [{"type": "doom_screen"}]})
        size = api.display_size
        await ws.send_json({"width": size[0], "height": size[1]})  # the page scales to this
        expected = size[0] * size[1] * 3
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                data = msg.get("bytes")
                if data is None:  # text "stop": paused or tab hidden
                    api.scenes.hide_overlay(overlay)
                    continue
                if len(data) == expected:  # else wrong size (e.g. the display changed): ignore
                    Screen.frame = Image.frombytes("RGB", size, data)
                    Screen.count += 1
                    api.scenes.show_overlay(overlay, LINGER, time.monotonic())
                await ws.send_text("ok")
        except WebSocketDisconnect:
            pass
        finally:
            api.scenes.hide_overlay(overlay)
