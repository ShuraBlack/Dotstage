"""Live pictures from the browser (pages under /ext/live/): mirror a screen, tab or camera, a drawing
board and a music visualizer. The pages render at matrix size, Dotstage only shows the picture.

Same stream as the retro mod: the page sends raw RGB frames over the WebSocket /api/ext/live/stream.
While frames arrive, the picture is an overlay on the matrix; it ends right away when the page says
"stop" or disconnects, else a few seconds after the last frame. Every frame is answered with "ok"
and the page keeps at most two frames unconfirmed, so a busy Pi never builds up a backlog.
"""

from __future__ import annotations

import time

from fastapi import WebSocket, WebSocketDisconnect
from PIL import Image
from pydantic import Field, PrivateAttr

LINGER = 5.0  # safety net if the page stalls without saying "stop"; short gaps must not flicker


class Screen:
    """Latest frame from the browser, shared by the stream and the live_screen element."""

    frame: Image.Image | None = None
    count = 0


def setup(api) -> None:
    @api.register_node("live_screen")
    class LiveScreen(api.Node):
        """The picture from a Live page (also usable in your own scenes)."""

        update_hz: float = Field(60, ge=0)

        _seen: int = PrivateAttr(-1)

        def update(self, now, ctx):
            if Screen.count != self._seen:
                self._seen = Screen.count
                self.mark_dirty()

        def draw(self, img, draw, ctx):
            if Screen.frame is not None:
                img.paste(Screen.frame, (self.x, self.y))

    @api.router.websocket("/stream")
    async def stream(ws: WebSocket) -> None:
        await ws.accept()
        overlay = api.scenes.parse_dict(  # here, not in setup(): mods load before the scene manager
            {"type": "scene", "name": "Live", "transition": "none", "children": [{"type": "live_screen"}]})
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
                    Screen.frame = Image.frombytes("RGB", size, data)
                    Screen.count += 1
                    api.scenes.show_overlay(overlay, LINGER, time.monotonic())
                await ws.send_text("ok")
        except WebSocketDisconnect:
            pass
        finally:
            api.scenes.hide_overlay(overlay)
