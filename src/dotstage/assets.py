"""Fonts and images in <data>/assets/{fonts,images}/.

Font names: "6x10" (BDF bitmap font, best for LEDs), "DejaVuSans:12" or "Roboto.ttf:12"
(TrueType, size in px, default 10). "" = Pillow's built-in font.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from functools import cache, lru_cache
from importlib.resources import files
from itertools import islice
from pathlib import Path

from PIL import BdfFontFile, Image, ImageFont, ImageSequence

log = logging.getLogger(__name__)
# Pillow refuses images over twice this: 4096² like uploads (64 MB as RGBA). Its default (179 Mpx) would let
# a small PNG from a service (cover art, camera) unpack to over 500 MB on a Pi with 1 GB.
Image.MAX_IMAGE_PIXELS = 4096 * 4096 // 2

KINDS = {
    "fonts": {".bdf", ".ttf", ".otf"},
    "images": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"},
    "videos": {".mp4", ".webm", ".mkv", ".mov", ".avi"},
}
MAX_SIDE = 512  # shortcut: images are downscaled on load to bound RAM, raise for huge walls
MAX_FRAMES = 300
MAX_ANIMATION = 16 * 1024 * 1024  # bytes of all frames as RGBA: 100 frames of 200x200, long ones get smaller
DEFAULT_FONT = "6x10"  # bundled public-domain BDF font, crisp on LEDs
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
# common typography outside Latin-1 (song titles, headlines, German quotes) with a plain look-alike
TYPOGRAPHY = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": ",",  # single quotes
    "\u201c": '"', "\u201d": '"', "\u201e": '"',  # double quotes, incl. German „ “
    "\u2013": "-", "\u2014": "-",  # en and em dash
    "\u2022": "·", "\u20ac": "EUR",  # bullet -> middle dot (Latin-1), euro sign
})


def latin1(text):
    """Bitmap fonts only have Latin-1 glyphs: 'ū' becomes 'u', what has no plain form becomes '?'."""
    if isinstance(text, bytes) or text.isascii():
        return text
    text = unicodedata.normalize("NFC", text).translate(TYPOGRAPHY)  # NFC: 'a' + combining dots stays 'ä'
    return "".join(c if ord(c) < 256 else
                   unicodedata.normalize("NFKD", c).encode("latin-1", "ignore").decode("latin-1") or "?"
                   for c in text)


class Latin1Font(ImageFont.ImageFont):
    """BDF font that draws text outside Latin-1 instead of raising UnicodeEncodeError (which made
    the whole element fail on every update)."""

    def getmask(self, text, mode="", *args, **kwargs):
        return super().getmask(latin1(text), mode, *args, **kwargs)

    def getbbox(self, text, *args, **kwargs):
        return super().getbbox(latin1(text), *args, **kwargs)

    def getlength(self, text, *args, **kwargs):
        return super().getlength(latin1(text), *args, **kwargs)


def check_name(kind: str, filename: str) -> str:
    if kind not in KINDS:
        raise ValueError(f"unknown asset kind {kind!r}")
    if not SAFE_NAME.match(filename) or Path(filename).suffix.lower() not in KINDS[kind]:
        raise ValueError(f"invalid {kind} file name {filename!r}")
    return filename


class AssetManager:
    def __init__(self, root: Path):
        self.root = root
        self.cache_dir = root / ".cache"
        # read-only asset folders: fonts shipped with Dotstage, then mods (appended by the loader)
        self.extra_roots: list[Path] = [Path(str(files("dotstage") / "assets_builtin"))]
        self.memory: dict[str, Image.Image] = {}  # images set at runtime (e.g. album covers)
        for d in (*KINDS, ".cache"):
            (root / d).mkdir(parents=True, exist_ok=True)
        self._reset_caches()

    def _reset_caches(self) -> None:
        # per-instance caches; cleared whenever files change
        self.font = cache(self._load_font)
        # shortcut: a scene with more different files than this decodes them again on every draw, raise it then
        self._image = lru_cache(maxsize=32)(self._load_image)
        self._frames = lru_cache(maxsize=8)(self._load_frames)

    def image(self, name: str) -> Image.Image | None:
        return self.memory.get(name) or self._image(name)

    def frames(self, name: str) -> list[tuple[Image.Image, float]]:
        mem = self.memory.get(name)
        return [(mem, 1.0)] if mem else self._frames(name)

    def put_memory(self, name: str, img: Image.Image | None) -> None:
        """Runtime image without touching the SD card; None removes it."""
        if img is None:
            self.memory.pop(name, None)
        else:
            self.memory[name] = _fit(img.convert("RGBA"))

    # --- files (web API) ---------------------------------------------------------
    def files(self, kind: str, builtin: bool = False) -> list[str]:
        """Uploaded files; with builtin=True also those shipped with Dotstage and mods."""
        if kind not in KINDS:
            raise ValueError(f"unknown asset kind {kind!r}")
        roots = [self.root, *self.extra_roots] if builtin else [self.root]
        return sorted({p.name for r in roots if (r / kind).is_dir() for p in (r / kind).iterdir()
                       if p.suffix.lower() in KINDS[kind]})

    def save(self, kind: str, filename: str, content: bytes) -> None:
        path = self.root / kind / check_name(kind, filename)
        if kind == "images":
            self._verify_image(content)
        path.write_bytes(content)
        self._forget(kind, filename)

    def save_stream(self, kind: str, filename: str, chunks, limit: int) -> None:
        """Write a large upload (videos) chunk by chunk instead of holding it in RAM."""
        path = self.root / kind / check_name(kind, filename)
        tmp = path.with_name(f".{path.name}.part")
        size = 0
        try:
            with tmp.open("wb") as fh:
                for chunk in chunks:
                    size += len(chunk)
                    if size > limit:
                        raise ValueError(f"file larger than {limit // (1024 * 1024)} MB")
                    fh.write(chunk)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)

    def path(self, kind: str, name: str) -> Path | None:
        return self._find(kind, name)

    def delete(self, kind: str, filename: str) -> None:
        (self.root / kind / check_name(kind, filename)).unlink(missing_ok=True)
        self._forget(kind, filename)

    def _forget(self, kind: str, filename: str) -> None:
        if kind == "fonts":  # converted copy: a built-in font of the same name would show it
            (self.cache_dir / (Path(filename).stem + ".pil")).unlink(missing_ok=True)
        self._reset_caches()

    @staticmethod
    def _verify_image(content: bytes) -> None:
        import io

        with Image.open(io.BytesIO(content)) as img:
            if img.width * img.height > 4096 * 4096:
                raise ValueError("image too large")
            img.load()  # verify() would let a file through that was cut off

    # --- loading (engine thread) ---------------------------------------------------
    def _find(self, kind: str, stem: str) -> Path | None:
        stem = "dotstage-boot" if stem == "pyxel-boot" else stem  # its name before the rename
        if not SAFE_NAME.match(stem):
            return None
        for root in (self.root, *self.extra_roots):
            folder = root / kind
            exact = folder / stem
            if exact.is_file() and exact.suffix.lower() in KINDS[kind]:
                return exact
            for ext in sorted(KINDS[kind]):
                if (folder / (stem + ext)).is_file():
                    return folder / (stem + ext)
        return None

    def _load_font(self, name: str):
        name = name or DEFAULT_FONT
        stem, _, size = name.partition(":")
        path = self._find("fonts", stem)
        try:
            if path is None:
                raise FileNotFoundError(name)
            if path.suffix.lower() == ".bdf":
                font = Latin1Font()
                font._load_pilfont(str(self._bdf_to_pil(path)))  # what ImageFont.load() does
                return font
            return ImageFont.truetype(str(path), int(size or 10))
        except Exception as exc:  # noqa: BLE001 - a bad font file must not break rendering
            log.warning("font %r unavailable (%s), using default", name, exc)
            return ImageFont.load_default()

    def _bdf_to_pil(self, path: Path) -> Path:
        """Pillow can't load BDF directly; convert once to .pil/.pbm in the cache."""
        target = self.cache_dir / (path.stem + ".pil")
        if not target.exists() or target.stat().st_mtime < path.stat().st_mtime:
            part = self.cache_dir / (path.stem + ".part.pil")  # save() writes .pil and .pbm
            with path.open("rb") as fp:
                BdfFontFile.BdfFontFile(fp).save(str(part))
            part.with_suffix(".pbm").replace(target.with_suffix(".pbm"))
            part.replace(target)  # last: only a complete pair counts as cached
        return target

    def _load_image(self, name: str) -> Image.Image | None:
        path = self._find("images", name)
        if path is None:
            # "" = nothing picked yet (e.g. the GIF template); <service>_cover/_image only exist in RAM
            # once the service has fetched one. shortcut: matched by the put_memory names the
            # built-in mods use; a mod with another suffix still warns, give put_memory a flag then.
            if name and not name.endswith(("_cover", "_image")):
                log.warning("image %r not found", name)
            return None
        try:
            with Image.open(path) as img:
                img.draft("RGB", (MAX_SIDE, MAX_SIDE))  # big JPEGs: decoded smaller right away
                return _fit(img.convert("RGBA"))
        except Exception as exc:  # noqa: BLE001 - None is cached, an error would come back on every frame
            log.warning("image %r is damaged (%s)", name, exc)
            return None

    def _load_frames(self, name: str) -> list[tuple[Image.Image, float]]:
        """(frame, seconds) pairs of an animated GIF/WebP; one frame for still images."""
        path = self._find("images", name)
        if path is None:
            return []
        frames = []
        try:
            with Image.open(path) as img:
                count = min(getattr(img, "n_frames", 1), MAX_FRAMES)
                scale = min(1.0, (MAX_ANIMATION / (count * img.width * img.height * 4)) ** 0.5)
                side = min(MAX_SIDE, max(1, int(max(img.size) * scale)))
                for f in islice(ImageSequence.Iterator(img), MAX_FRAMES):
                    frames.append((_fit(f.convert("RGBA"), side), max(0.02, f.info.get("duration", 100) / 1000)))
        except Exception as exc:  # noqa: BLE001 - as above; the frames before the damage still play
            log.warning("image %r is damaged after %d frames (%s)", name, len(frames), exc)
        return frames


def _fit(img: Image.Image, side: int = MAX_SIDE) -> Image.Image:
    if max(img.size) > side:
        img.thumbnail((side, side), Image.Resampling.LANCZOS)
    return img
