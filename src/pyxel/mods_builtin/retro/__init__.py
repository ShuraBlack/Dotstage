"""Retro games (NES, Game Boy, Game Boy Color): the emulator runs in the browser (page /ext/retro/),
Pyxel only shows the picture.

The page scales every frame to the matrix size and sends it as raw RGB over the WebSocket
/api/ext/retro/stream. While frames arrive, the game is an overlay on the matrix; it ends right away
when the page says "stop" (paused, tab hidden) or disconnects, else a few seconds after the last
frame. Every frame is answered with "ok" and the page sends the next one only then, so a busy Pi
never builds up a backlog of old frames. ROMs never leave the browser; save games do:
they live on the Pi (<data>/mod-data/retro/saves/), so they work across browsers and devices.
"""

from __future__ import annotations

import os
import re
import time

from fastapi import HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from PIL import Image
from pydantic import Field, PrivateAttr

LINGER = 5.0  # safety net if the page stalls without saying "stop"; short gaps must not flicker
ROM_ID = re.compile(r"^[0-9a-f]{8,64}$")  # hash of the ROM, computed by the page
SAVE_KINDS = ("battery", "state")  # the game's own save RAM / a quick-save snapshot
MAX_SAVE = 4 * 1024 * 1024


class Screen:
    """Latest frame from the browser, shared by the stream and the retro_screen element."""

    frame: Image.Image | None = None
    count = 0


def setup(api) -> None:
    @api.register_node("retro_screen")
    class RetroScreen(api.Node):
        """The game picture from the Retro page (also usable in your own scenes)."""

        update_hz: float = Field(60, ge=0)

        _seen: int = PrivateAttr(-1)

        def update(self, now, ctx):
            if Screen.count != self._seen:
                self._seen = Screen.count
                self.mark_dirty()

        def draw(self, img, draw, ctx):
            if Screen.frame is not None:
                img.paste(Screen.frame, (self.x, self.y))

    def save_path(rom: str, kind: str):
        if not ROM_ID.match(rom) or kind not in SAVE_KINDS:
            raise HTTPException(404, "unknown save")
        return api.storage_dir / "saves" / f"{rom}.{kind}"

    @api.router.get("/saves/{rom}/{kind}")
    async def get_save(rom: str, kind: str) -> Response:
        path = save_path(rom, kind)
        if not path.is_file():
            raise HTTPException(404, "no save yet")
        return Response(path.read_bytes(), media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store", "X-Saved-At": str(int(path.stat().st_mtime))})

    @api.router.put("/saves/{rom}/{kind}")
    async def put_save(rom: str, kind: str, request: Request) -> dict:
        path = save_path(rom, kind)
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_SAVE:
                raise HTTPException(413, "save too large")
        if not data:
            raise HTTPException(400, "empty save")
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)  # never a half-written save
        return {"ok": True, "saved_at": int(time.time())}

    @api.router.websocket("/stream")
    async def stream(ws: WebSocket) -> None:
        await ws.accept()
        overlay = api.scenes.parse_dict(  # here, not in setup(): mods load before the scene manager
            {"type": "scene", "name": "Retro", "transition": "none", "children": [{"type": "retro_screen"}]})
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
