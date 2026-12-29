"""Doom (shareware episode) in the browser (page /ext/doom/), shown on the matrix like the retro mod.

The engine is jacobenget/doom.wasm (GPL-2.0, Chocolate Doom via doomgeneric, the shareware DOOM1.WAD
built in). It is not shipped with Dotstage: the first start downloads it from a pinned commit, checks
its SHA-256 and keeps it in <data>/mod-data/doom/doom.wasm. The picture comes from the page like the
retro mod's (see dotstage/browser_screen.py). Doom's six save slots live on the Pi (<data>/mod-data/doom/saves/).
"""

from __future__ import annotations

import hashlib

from fastapi import HTTPException, Request, Response

from dotstage.browser_screen import BrowserScreen, add_stream
from dotstage.config import write_atomic
from dotstage.mods_builtin.retro import read_body

ENGINE_URL = ("https://raw.githubusercontent.com/jacobenget/doom.wasm/"
              "25ea598859a7dba4e2f86ea0354d583e1b3f5ecd/examples/browser/assets/doom.wasm")  # v0.1.0
ENGINE_SHA256 = "8edfe49a7583fd975199969302d8e9adcf8e714d0af72bf3e672f991fd810faa"
ENGINE_MAX = 8 * 1024 * 1024
SLOTS = 6  # Doom's save menu
MAX_SAVE = 1024 * 1024  # vanilla saves stay under 180 KB


def setup(api) -> None:
    @api.register_node("doom_screen")
    class DoomScreen(BrowserScreen):
        """The game picture from the Doom page (also usable in your own scenes)."""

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
        data = await read_body(request, MAX_SAVE)
        path.parent.mkdir(exist_ok=True)
        write_atomic(path, data)
        return {"ok": True}

    add_stream(api, DoomScreen, "Doom")
