"""Retro games (NES, Game Boy, Game Boy Color, Game Boy Advance): the emulator runs in the browser (page /ext/retro/),
Dotstage only shows the picture.

The page scales every frame to the matrix size and sends it as raw RGB over the WebSocket
/api/ext/retro/stream. While frames arrive, the game is an overlay on the matrix; it ends right away
when the page says "stop" (paused, tab hidden) or disconnects, else a few seconds after the last
frame. Every frame is answered with "ok" and the page sends the next one only then, so a busy Pi
never builds up a backlog of old frames. Save games live on the Pi (<data>/mod-data/retro/saves/),
so they work across browsers and devices. ROMs stay in the browser unless you add them to the
library (<data>/mod-data/retro/roms/: <id>.rom, <id>.png = picture of the last game, library.json);
Dotstage ships and downloads none.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time

from fastapi import HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import Field, PrivateAttr

LINGER = 5.0  # safety net if the page stalls without saying "stop"; short gaps must not flicker
ROM_ID = re.compile(r"^[0-9a-f]{8,64}$")  # hash of the ROM, computed by the page
SAVE_KINDS = ("battery", "state")  # the game's own save RAM / a quick-save snapshot
MAX_SAVE = 4 * 1024 * 1024
MAX_ROM = 32 * 1024 * 1024  # the biggest Game Boy Advance cartridges
MAX_COVER = 256 * 1024


def system_of(rom: bytes) -> str | None:
    """"nes", "gb", "gbc", "gba" from the ROM header; None if this is not a ROM the page can play."""
    if rom[:4] == b"NES\x1a":
        return "nes"
    if len(rom) >= 0xC0 and rom[4:6] == b"\x24\xff" and rom[0xB2] == 0x96:  # logo start + fixed byte
        return "gba"
    if len(rom) >= 0x150 and rom[0x104:0x106] == b"\xce\xed":  # start of the Nintendo logo
        return "gbc" if rom[0x143] & 0x80 else "gb"
    return None


async def read_body(request: Request, limit: int) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "file too large")
    if not data:
        raise HTTPException(400, "empty file")
    return bytes(data)


def write_atomic(path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)  # never a half-written file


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
        write_atomic(path, await read_body(request, MAX_SAVE))
        return {"ok": True, "saved_at": int(time.time())}

    # --- library: your own ROMs kept on the Pi, sent back to any browser to play ------------------
    roms = api.storage_dir / "roms"
    index_path = roms / "library.json"

    def load_index() -> dict:
        try:
            return json.loads(index_path.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def save_index(index: dict) -> None:
        write_atomic(index_path, json.dumps(index, indent=2, ensure_ascii=False).encode())

    def entry(rom: str) -> tuple[dict, dict]:
        index = load_index()
        if not ROM_ID.match(rom) or rom not in index:
            raise HTTPException(404, "not in the library")
        return index, index[rom]

    def clean_name(name: str) -> str:
        return " ".join(name.split())[:80] or "Game"

    @api.router.get("/library")
    async def library() -> list[dict]:
        items = [{**meta, "id": rom, "cover": (roms / f"{rom}.png").is_file(),
                  "saves": [k for k in SAVE_KINDS if save_path(rom, k).is_file()]}
                 for rom, meta in load_index().items()]
        return sorted(items, key=lambda i: -max(i.get("played", 0), i.get("added", 0)))

    @api.router.put("/library/{rom}")
    async def add_rom(rom: str, request: Request, name: str = "") -> dict:
        if not ROM_ID.match(rom):
            raise HTTPException(404, "bad id")
        data = await read_body(request, MAX_ROM)
        system = system_of(data)
        if system is None:
            raise HTTPException(400, "not a NES, Game Boy or Game Boy Advance ROM")
        await asyncio.to_thread(write_atomic, roms / f"{rom}.rom", data)
        index = load_index()
        old = index.get(rom, {})
        index[rom] = {"name": clean_name(name or old.get("name", "")), "system": system, "size": len(data),
                      "added": old.get("added", int(time.time())), "played": old.get("played", 0)}
        save_index(index)
        return {"ok": True, **index[rom]}

    @api.router.get("/library/{rom}/rom")
    async def get_rom(rom: str) -> FileResponse:
        index, meta = entry(rom)
        if not (roms / f"{rom}.rom").is_file():
            raise HTTPException(404, "ROM file missing")
        meta["played"] = int(time.time())
        save_index(index)
        return FileResponse(roms / f"{rom}.rom", media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})

    @api.router.patch("/library/{rom}")
    async def rename_rom(rom: str, body: dict) -> dict:
        index, meta = entry(rom)
        meta["name"] = clean_name(str(body.get("name", "")))
        save_index(index)
        return {"ok": True, "name": meta["name"]}

    @api.router.delete("/library/{rom}")
    async def delete_rom(rom: str, saves: bool = False) -> dict:
        index, _ = entry(rom)
        del index[rom]
        save_index(index)
        for path in [roms / f"{rom}.rom", roms / f"{rom}.png", *([save_path(rom, k) for k in SAVE_KINDS] if saves else [])]:
            path.unlink(missing_ok=True)
        return {"ok": True}

    @api.router.put("/library/{rom}/cover")
    async def put_cover(rom: str, request: Request) -> dict:
        entry(rom)
        data = await read_body(request, MAX_COVER)
        if not data.startswith(b"\x89PNG"):
            raise HTTPException(400, "not a PNG")
        write_atomic(roms / f"{rom}.png", data)
        return {"ok": True}

    @api.router.get("/library/{rom}/cover")
    async def get_cover(rom: str) -> Response:
        entry(rom)
        path = roms / f"{rom}.png"
        if not path.is_file():
            raise HTTPException(404, "no picture yet")
        return Response(path.read_bytes(), media_type="image/png", headers={"Cache-Control": "no-cache"})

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
