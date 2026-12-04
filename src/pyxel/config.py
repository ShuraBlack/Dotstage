"""Settings stored as <data>/settings.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict


class MatrixConfig(BaseModel):
    """Field names match rgbmatrix.RGBMatrixOptions attributes; None = library default.

    Hardware options can only be applied at process start (the library drops root after init).
    """

    model_config = ConfigDict(extra="forbid")

    rows: int = 32
    cols: int = 64
    chain_length: int = 1
    parallel: int = 1
    hardware_mapping: str = "regular"
    gpio_slowdown: int | None = None
    brightness: int = 80
    pwm_bits: int | None = None
    pwm_lsb_nanoseconds: int | None = None
    pwm_dither_bits: int | None = None
    scan_mode: int | None = None
    multiplexing: int | None = None
    row_address_type: int | None = None
    panel_type: str | None = None
    led_rgb_sequence: str | None = None
    pixel_mapper_config: str | None = None
    limit_refresh_rate_hz: int | None = None
    disable_hardware_pulsing: bool | None = None
    show_refresh_rate: bool | None = None
    inverse_colors: bool | None = None
    drop_priv_user: str | None = "pyxel"
    drop_priv_group: str | None = "pyxel"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backend: Literal["auto", "rgbmatrix", "preview"] = "auto"
    fps: int = 60
    matrix: MatrixConfig = MatrixConfig()
    web_host: str = "0.0.0.0"
    web_port: int = 80
    password_hash: str = ""
    github_repo: str = "OWNER/pyxel"
    auto_update: Literal["off", "check", "install"] = "check"


def default_data_dir() -> Path:
    return Path("/var/lib/pyxel") if Path("/var/lib/pyxel").is_dir() else Path("data")


def load(data_dir: Path) -> Settings:
    path = data_dir / "settings.json"
    if not path.exists():
        return Settings()
    return Settings.model_validate_json(path.read_text(encoding="utf-8"))


def save(data_dir: Path, settings: Settings) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "settings.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)  # atomic: a crash mid-write never leaves a truncated settings file


def set_value(settings: Settings, dotted: str, raw: str) -> Settings:
    """Set e.g. 'matrix.rows' from a CLI string; validated by pydantic."""
    data = settings.model_dump()
    *parents, key = dotted.split(".")
    target = data
    for p in parents:
        target = target[p]
    if key not in target:
        raise KeyError(dotted)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = raw  # plain strings like "adafruit-hat" don't need JSON quotes
    target[key] = value
    return Settings.model_validate(data)
