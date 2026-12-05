"""Scene storage (<data>/scenes/<id>.json), playlist rotation, manual pin and overlays.

The web thread never mutates a scene the engine is rendering: edits replace whole objects.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .nodes import Scene, from_dict

log = logging.getLogger(__name__)

SCENE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

DEFAULT_SCENE = {
    "type": "scene",
    "name": "Welcome",
    "children": [
        {"type": "clock", "format": "%H:%M:%S", "color": "#ffaa00"},
    ],
}


def _num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


class Condition(BaseModel):
    """Play a playlist item only if a data key (e.g. "spotify.is_playing") matches."""

    key: str = Field(min_length=1)
    op: Literal["set", "unset", "==", "!=", ">", "<"] = "set"
    value: str = ""

    def check(self, data: dict[str, Any]) -> bool:
        v = data.get(self.key)
        if self.op in ("set", "unset"):
            return bool(v) == (self.op == "set")  # missing, "", 0 and False count as unset
        a, b = _num(v), _num(self.value)
        if self.op in (">", "<"):
            return a is not None and b is not None and (a > b if self.op == ">" else a < b)
        same = a == b if a is not None and b is not None else str(v).lower() == self.value.strip().lower()
        return same == (self.op == "==")


class PlaylistItem(BaseModel):
    scene: str
    duration: float | None = Field(None, gt=0)  # None = the scene's own duration
    when: Condition | None = None  # skipped while not met


class Playlist(BaseModel):
    items: list[PlaylistItem] = []


def check_id(scene_id: str) -> str:
    if not SCENE_ID.match(scene_id):
        raise ValueError(f"invalid scene id {scene_id!r}")  # ids become file names
    return scene_id


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class SceneManager:
    def __init__(self, data_dir: Path, data: dict[str, Any] | None = None):
        self.data = {} if data is None else data  # live data store, for playlist conditions
        self.dir = data_dir / "scenes"
        self.playlist_path = data_dir / "playlist.json"
        self.dir.mkdir(parents=True, exist_ok=True)
        if not any(self.dir.glob("*.json")):
            _write_atomic(self.dir / "welcome.json", json.dumps(DEFAULT_SCENE, indent=2))
        self.scenes: dict[str, Scene] = {}
        for path in sorted(self.dir.glob("*.json")):
            try:
                self.scenes[path.stem] = self.parse(path.read_text(encoding="utf-8"))
            except Exception:
                log.exception("skipping broken scene %s", path)
        self.playlist = (
            Playlist.model_validate_json(self.playlist_path.read_text(encoding="utf-8"))
            if self.playlist_path.exists()
            else Playlist()
        )
        self.pinned: str | None = None
        self._overlay: tuple[Scene, float] | None = None
        self._index = -1
        self._switch_at = 0.0
        self._current_id: str | None = None

    @staticmethod
    def parse(text: str) -> Scene:
        return SceneManager.parse_dict(json.loads(text))

    @staticmethod
    def parse_dict(data: dict) -> Scene:
        scene = from_dict(data)
        if not isinstance(scene, Scene):
            raise ValueError("root node must have type 'scene'")  # noqa: TRY004 - bad input
        return scene

    def upcoming(self, now: float) -> dict:
        """What the status bar shows: next scene in the rotation and seconds left."""
        if self._overlay and now < self._overlay[1]:
            return {"next": self.current_id(), "remaining": self._overlay[1] - now, "overlay": True}
        if self.pinned in self.scenes:
            return {"next": None, "remaining": None, "overlay": False}
        rotation = self._rotation()
        i = self._next(rotation)
        nxt = rotation[i][0] if i is not None else None
        return {"next": nxt, "remaining": max(0.0, self._switch_at - now), "overlay": False}

    def current_id(self) -> str | None:
        if self.pinned in self.scenes:
            return self.pinned
        return self._current_id

    # --- editing (web thread) --------------------------------------------------
    def save(self, scene_id: str, scene: Scene) -> None:
        check_id(scene_id)
        _write_atomic(self.dir / f"{scene_id}.json", scene.model_dump_json(indent=2))
        self.scenes = {**self.scenes, scene_id: scene}

    def delete(self, scene_id: str) -> None:
        check_id(scene_id)
        (self.dir / f"{scene_id}.json").unlink(missing_ok=True)
        self.scenes = {k: v for k, v in self.scenes.items() if k != scene_id}
        if self.pinned == scene_id:
            self.pinned = None

    def save_playlist(self, playlist: Playlist) -> None:
        _write_atomic(self.playlist_path, playlist.model_dump_json(indent=2))
        self.playlist = playlist
        self._switch_at = 0.0  # restart rotation with the new list

    def pin(self, scene_id: str | None) -> None:
        if scene_id is not None and scene_id not in self.scenes:
            raise KeyError(scene_id)
        self.pinned = scene_id
        self._switch_at = 0.0

    def show_overlay(self, scene: Scene, seconds: float, now: float) -> None:
        """Show a scene with priority (doorbell, timer...) and return to normal afterwards."""
        self._overlay = (scene, now + seconds)

    # --- engine thread -----------------------------------------------------------
    def _rotation(self) -> list[tuple[str, float | None, Condition | None]]:
        items = [(i.scene, i.duration, i.when) for i in self.playlist.items if i.scene in self.scenes]
        return items or [(sid, None, None) for sid in self.scenes]

    def _next(self, rotation: list) -> int | None:
        """Index of the next item whose condition holds, None if none does."""
        for step in range(1, len(rotation) + 1):
            i = (self._index + step) % len(rotation)
            if rotation[i][2] is None or rotation[i][2].check(self.data):
                return i
        return None

    def current(self, now: float) -> Scene | None:
        if self._overlay:
            scene, until = self._overlay
            if now < until:
                return scene
            self._overlay = None
        scenes = self.scenes
        if self.pinned in scenes:
            return scenes[self.pinned]
        rotation = self._rotation()
        if not rotation:
            return None
        if now >= self._switch_at or self._current_id not in scenes:
            i = self._next(rotation)
            if i is None:  # every condition fails: keep the current scene, look again in a second
                self._switch_at = now + 1
                return scenes.get(self._current_id)
            self._index = i
            self._current_id, duration, _ = rotation[i]
            self._switch_at = now + (duration or scenes[self._current_id].duration)
        return scenes[self._current_id]  # looked up by id so saved edits show up immediately
