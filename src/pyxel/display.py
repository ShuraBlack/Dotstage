"""Output backends. Both take one RGB Pillow image per frame."""

from __future__ import annotations

import logging

from PIL import Image

from .config import MatrixConfig

log = logging.getLogger(__name__)


class PreviewDisplay:
    """No hardware. Frames only go to the web preview (dev on Windows, CI)."""

    name = "preview"

    def __init__(self, cfg: MatrixConfig):
        # shortcut: ignores pixel_mapper_config (U-mapper, Rotate), add mapping if previews look wrong
        self.width = cfg.cols * cfg.chain_length
        self.height = cfg.rows * cfg.parallel
        self.brightness = cfg.brightness

    def show(self, frame: Image.Image) -> None:
        pass

    def set_brightness(self, value: int) -> None:
        self.brightness = value


class RGBMatrixDisplay:
    name = "rgbmatrix"

    def __init__(self, cfg: MatrixConfig):
        from rgbmatrix import RGBMatrix, RGBMatrixOptions

        opts = RGBMatrixOptions()
        for key, value in cfg.model_dump(exclude_none=True).items():
            setattr(opts, key, value)
        self.matrix = RGBMatrix(options=opts)  # needs root; library drops to drop_priv_user here
        self.canvas = self.matrix.CreateFrameCanvas()
        self.width = self.matrix.width  # includes pixel mapper transforms
        self.height = self.matrix.height

    @property
    def brightness(self) -> int:
        return self.matrix.brightness

    def show(self, frame: Image.Image) -> None:
        self.canvas.SetImage(frame)
        self.canvas = self.matrix.SwapOnVSync(self.canvas)

    def set_brightness(self, value: int) -> None:
        # brightness is read per frame from the canvas, so set it on both
        self.matrix.brightness = value
        self.canvas.brightness = value


def create(backend: str, cfg: MatrixConfig):
    if backend == "preview":
        return PreviewDisplay(cfg)
    try:
        return RGBMatrixDisplay(cfg)
    except ImportError:
        if backend == "rgbmatrix":
            raise
        log.warning("rgbmatrix module not installed, using preview backend")
        return PreviewDisplay(cfg)
