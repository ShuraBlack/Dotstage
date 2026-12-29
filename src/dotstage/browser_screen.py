"""Pictures from a mod's own web page on the matrix (the live, retro and doom mods).

The page (web/page.js, `Page.connect`) sends raw RGB frames at matrix size over the WebSocket
/api/ext/<mod>/stream. While frames arrive, the picture is an overlay on the matrix; it ends right
away when the page says "stop" or disconnects, else a few seconds after the last frame. Every frame
is answered with "ok" and the page keeps at most two frames unconfirmed, so a busy Pi never builds
up a backlog.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, ClassVar

from fastapi import HTTPException, Request, WebSocket, WebSocketDisconnect
from PIL import Image
from pydantic import Field, PrivateAttr

from .nodes import Node

if TYPE_CHECKING:
    from .mods import ModAPI

LINGER = 5.0  # safety net if the page stalls without saying "stop"; short gaps must not flicker


class BrowserScreen(Node):
    """Element that shows the latest frame from the page. Each mod registers its own subclass."""

    update_hz: float = Field(60, ge=0)

    frame: ClassVar[Image.Image | None] = None  # set by the stream on the subclass
    count: ClassVar[int] = 0

    _seen: int = PrivateAttr(-1)

    def update(self, now, ctx):
        if self.count != self._seen:
            self._seen = self.count
            self.mark_dirty()

    def draw(self, img, draw, ctx):
        if self.frame is not None:
            img.paste(self.frame, (self.x, self.y))


async def read_body(request: Request, limit: int) -> bytes:
    """The raw file a page uploads (ROMs, save games); 413 above limit, 400 when empty."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "file too large")
    if not data:
        raise HTTPException(400, "empty file")
    return bytes(data)


def add_stream(api: ModAPI, node: type[BrowserScreen], title: str) -> None:
    """The route /api/ext/<mod>/stream; its frames show in elements of the class `node`."""

    @api.router.websocket("/stream")
    async def stream(ws: WebSocket) -> None:
        await ws.accept()
        overlay = api.scenes.parse_dict(  # here, not in setup(): mods load before the scene manager
            {"type": "scene", "name": title, "transition": "none", "children": [{"type": node.type_name}]})
        size = api.display_size
        await ws.send_json({"width": size[0], "height": size[1]})  # the page renders at this size
        expected = size[0] * size[1] * 3
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                data = msg.get("bytes")
                if data is None:  # text "stop": nothing to show right now
                    api.scenes.hide_overlay(overlay)
                    continue
                if len(data) == expected:  # else wrong size (e.g. the display changed): ignore
                    node.frame = Image.frombytes("RGB", size, data)
                    node.count += 1
                    api.scenes.show_overlay(overlay, LINGER, time.monotonic())
                await ws.send_text("ok")
        except WebSocketDisconnect:
            pass
        finally:
            api.scenes.hide_overlay(overlay)
