"""Wires everything together: settings -> display -> engine thread -> asyncio side."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from . import config, display
from .engine import Engine
from .nodes import Context
from .scenes import SceneManager

log = logging.getLogger(__name__)


class App:
    def __init__(self, data_dir: Path, backend: str | None = None):
        self.data_dir = data_dir
        self.settings = config.load(data_dir)
        # matrix first: it needs root and drops privileges right after init
        self.display = display.create(backend or self.settings.backend, self.settings.matrix)
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            log.warning("still running as root (preview backend or drop_priv_user unset)")
        self.scenes = SceneManager(data_dir)
        self.ctx = Context()
        self.engine = Engine(self.display, self.scenes, self.ctx, self.settings.fps)

    async def run(self) -> None:
        log.info("display %s %dx%d", self.display.name, self.display.width, self.display.height)
        self.engine.start()
        try:
            await asyncio.Event().wait()  # shortcut: placeholder until the web server runs here
        finally:
            self.engine.stop()
