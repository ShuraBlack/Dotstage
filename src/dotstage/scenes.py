"""Scene storage (<data>/scenes/<id>.json), playlists (<data>/playlists/<id>.json, one of them
active), rotation, manual pin and overlays.

The web thread never mutates a scene the engine is rendering: edits replace whole objects.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .config import TimeWindow, write_atomic
from .nodes import Scene, from_dict
from .nodes.base import Condition

log = logging.getLogger(__name__)

SCENE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# scene ids that replace built-in screens (dotstage.screens)
SCREENS = ("boot", "notification", "update", "wifi-setup", "ip-address", "idle")

# notifications that come in together take turns
NOTE_TURN = 10  # seconds one stays at most while others wait
MAX_WAIT = 60  # seconds after which a waiting one is no longer worth showing
MAX_WAITING = 20


def rename_refs(value: Any, old: str, new: str, key: str = "") -> Any:
    """A scene or playlist dump with the service `old` renamed to `new`: placeholders {old.…},
    `service` fields, data keys in `key`/`keys` fields ("old.x") and its cover image "old_cover"."""
    if isinstance(value, dict):
        return {k: rename_refs(v, old, new, k) for k, v in value.items()}
    if isinstance(value, list):
        return [rename_refs(v, old, new, key) for v in value]
    if not isinstance(value, str):
        return value
    if key == "service" and value == old:
        return new
    if key in ("key", "keys") and value.startswith(old + "."):
        return new + value[len(old):]
    if key == "asset" and value == f"{old}_cover":
        return f"{new}_cover"
    return value.replace("{" + old + ".", "{" + new + ".")


class PlaylistItem(BaseModel):
    scene: str
    duration: float | None = Field(None, gt=0)  # None = the scene's own duration
    when: Condition | None = None  # skipped while not met
    also: list[Condition] = Field([], max_length=20)  # more conditions besides `when`
    match: Literal["all", "any"] = "all"  # whether all of them must hold or one is enough
    # with `when`: "once" jumps to the scene when the condition becomes true; "while" plays only
    # such scenes as long as it holds; None = just skipped while not met
    trigger: Literal["once", "while"] | None = None
    window: TimeWindow | None = None  # only plays inside this time window

    def plays(self, data: dict[str, Any], t: time.struct_time) -> bool:
        if self.window is not None and not self.window.active(t):
            return False
        if self.when is None:
            return True
        return (all if self.match == "all" else any)(c.check(data) for c in (self.when, *self.also))


class Playlist(BaseModel):
    name: str = Field("", max_length=100)
    items: list[PlaylistItem] = []
    windows: list[TimeWindow] = Field([], max_length=20)  # plays by itself in these (SceneManager.follow_plan)


def check_id(scene_id: str) -> str:
    if not SCENE_ID.match(scene_id):
        raise ValueError(f"invalid scene id {scene_id!r}")  # ids become file names
    return scene_id


class SceneManager:
    def __init__(self, data_dir: Path, data: dict[str, Any] | None = None, size: tuple[int, int] = (64, 32)):
        self.data = {} if data is None else data  # live data store, for playlist conditions
        self.dir = data_dir / "scenes"
        self.playlists_dir = data_dir / "playlists"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.playlists_dir.mkdir(exist_ok=True)
        self.size = size
        self._idle: Scene | None = None
        self.scenes: dict[str, Scene] = {}
        for path in sorted(self.dir.glob("*.json")):
            try:
                self.scenes[path.stem] = self.parse(path.read_text(encoding="utf-8"))
            except Exception:
                log.exception("skipping broken scene %s", path)
        old = data_dir / "playlist.json"  # before 0.6 there was one playlist; the file stays as a backup
        if old.exists() and not any(self.playlists_dir.glob("*.json")):
            write_atomic(self.playlists_dir / "default.json", old.read_bytes())
        self.playlists: dict[str, Playlist] = {}
        for path in sorted(self.playlists_dir.glob("*.json")):
            try:
                self.playlists[path.stem] = Playlist.model_validate_json(path.read_text(encoding="utf-8"))
            except Exception:
                log.exception("skipping broken playlist %s", path)
        if not self.playlists:
            self.playlists["default"] = Playlist(name="Default")
        active = self.playlists_dir / "active"
        self.active = active.read_text(encoding="utf-8").strip() if active.exists() else ""
        if self.active not in self.playlists:
            self.active = next(iter(self.playlists))
        # the playlist outside of all time windows; `active` is the one playing
        normal = self.playlists_dir / "normal"
        self.normal = normal.read_text(encoding="utf-8").strip() if normal.exists() else ""
        if self.normal not in self.playlists:
            self.normal = self.active
        self._planned: str | None = None  # playlist whose time window is open
        self.pinned: str | None = None
        self._overlay: tuple[Scene, float] | None = None
        # notifications waiting for their turn: (scene, seconds, queued at, on_show)
        self._waiting: deque[tuple[Scene, float, float, Callable[[], None]]] = deque(maxlen=MAX_WAITING)
        self._note: tuple[Scene, float] | None = None  # the notification shown last and its start
        self._index = -1
        self._back = False  # the next switch goes to the entry before instead (skip)
        self._switch_at = 0.0
        self._current_id: str | None = None
        self._met: set[tuple] = set()  # "once" triggers whose condition held at the last check
        self._late: set[tuple] = set()  # "once" triggers that came true together with another: up next
        self._oneshot = False  # a "once" trigger is playing: "while" scenes wait for it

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
        overlay = self._overlay  # read once: the engine thread may clear it meanwhile
        if overlay and now < overlay[1]:
            return {"next": self.current_id(), "remaining": overlay[1] - now, "overlay": True}
        if self.pinned in self.scenes:
            return {"next": None, "remaining": None, "overlay": False}
        rotation = self._rotation()
        i = self._next(rotation)
        nxt = rotation[i].scene if i is not None else None
        return {"next": nxt, "remaining": max(0.0, self._switch_at - now), "overlay": False}

    def current_id(self) -> str | None:
        if self.pinned in self.scenes:
            return self.pinned
        return self._current_id

    # --- editing (web thread) --------------------------------------------------
    def save(self, scene_id: str, scene: Scene) -> None:
        check_id(scene_id)
        write_atomic(self.dir / f"{scene_id}.json", scene.model_dump_json(indent=2).encode())
        self.scenes = {**self.scenes, scene_id: scene}

    def rename_service(self, old: str, new: str) -> tuple[list[str], list[str]]:
        """Rewrites every scene and playlist that uses the service `old`; returns their ids."""
        scenes, playlists = [], []
        for sid, scene in self.scenes.items():
            dump = scene.model_dump(mode="json")
            if (renamed := rename_refs(dump, old, new)) != dump:
                self.save(sid, self.parse_dict(renamed))
                scenes.append(sid)
        for pid, playlist in self.playlists.items():
            dump = playlist.model_dump(mode="json")
            if (renamed := rename_refs(dump, old, new)) != dump:
                self.save_playlist(Playlist.model_validate(renamed), pid)
                playlists.append(pid)
        return scenes, playlists

    def delete(self, scene_id: str) -> None:
        """Deletes the scene and its entries in every playlist."""
        check_id(scene_id)
        for pid, playlist in self.playlists.items():
            items = [i for i in playlist.items if i.scene != scene_id]
            if len(items) < len(playlist.items):
                self.save_playlist(playlist.model_copy(update={"items": items}), pid)
        (self.dir / f"{scene_id}.json").unlink(missing_ok=True)
        self.scenes = {k: v for k, v in self.scenes.items() if k != scene_id}
        if self.pinned == scene_id:
            self.pinned = None

    @property
    def playlist(self) -> Playlist:
        """The active playlist."""
        return self.playlists.get(self.active) or Playlist()

    def save_playlist(self, playlist: Playlist, playlist_id: str | None = None) -> None:
        """Create or replace a playlist; default: the active one. The scene on the matrix keeps
        playing: the edited list applies from the next switch (the UI saves every change)."""
        pid = check_id(playlist_id or self.active)
        write_atomic(self.playlists_dir / f"{pid}.json", playlist.model_dump_json(indent=2).encode())
        self.playlists = {**self.playlists, pid: playlist}

    def delete_playlist(self, playlist_id: str) -> None:
        check_id(playlist_id)
        if playlist_id not in self.playlists:
            raise KeyError(playlist_id)
        if playlist_id == self.active:
            raise ValueError("the active playlist cannot be deleted; select another one first")
        if playlist_id == self.normal:
            raise ValueError("this playlist plays again after the current time window; it cannot be deleted now")
        (self.playlists_dir / f"{playlist_id}.json").unlink(missing_ok=True)
        self.playlists = {k: v for k, v in self.playlists.items() if k != playlist_id}

    def select_playlist(self, playlist_id: str) -> None:
        """Play this one: for good, or until the next change by time window if one is open or the
        playlist has time windows itself."""
        if playlist_id not in self.playlists:
            raise KeyError(playlist_id)
        if self._planned is None and not self.playlists[playlist_id].windows:
            self.set_normal(playlist_id)
        write_atomic(self.playlists_dir / "active", playlist_id.encode())
        self._switch_playlist(playlist_id)

    def set_normal(self, playlist_id: str) -> None:
        self.normal = playlist_id
        write_atomic(self.playlists_dir / "normal", playlist_id.encode())

    def follow_plan(self, on: bool = True) -> None:
        """Switches when a playlist's time window opens or closes (the first by id if several are open);
        a playlist chosen by hand stays until then. on=False: as if there were no windows."""
        t = time.localtime()
        target = next((pid for pid, p in sorted(self.playlists.items()) if any(w.active(t) for w in p.windows)),
                      None) if on else None
        if target == self._planned:
            return
        self._planned = target
        if (target or self.normal) != self.active:
            self._switch_playlist(target or self.normal)
        # after a restart outside the window; last, so a full SD card does not stop the switch
        write_atomic(self.playlists_dir / "active", self.normal.encode())

    def _switch_playlist(self, playlist_id: str) -> None:
        self.active = playlist_id
        self._index = -1  # the new list starts from its first entry
        self._restart()

    def _restart(self) -> None:
        self._switch_at = 0.0  # restart rotation with the new list
        self._met, self._late = set(), set()
        self._oneshot = False

    def pin(self, scene_id: str | None) -> None:
        if scene_id is not None and scene_id not in self.scenes:
            raise KeyError(scene_id)
        self.pinned = scene_id
        self._switch_at = 0.0

    def skip(self, back: bool = False) -> None:
        """End the turn of the current entry: on to the next one that may play, or the one before."""
        self._back = back
        self._switch_at = 0.0

    def show_overlay(self, scene: Scene, seconds: float, now: float) -> None:
        """Show a scene with priority (doorbell, timer...) and return to normal afterwards."""
        self._overlay = (scene, now + seconds)

    def queue_overlay(self, scene: Scene, seconds: float, now: float, on_show: Callable[[], None]) -> bool:
        """Like show_overlay, but waits for notifications that came in before. on_show runs in the engine
        thread right before it appears. True if nothing is ahead of it."""
        first = not self._waiting and self._turn_over(now, 0)
        self._waiting.append((scene, seconds, now, on_show))
        return first

    def clear_waiting(self) -> None:
        self._waiting = deque(maxlen=MAX_WAITING)  # a new one: the engine thread may be reading the old
        if self._note:  # the one on screen would stay as an empty box
            self.hide_overlay(self._note[0])

    def _turn_over(self, now: float, waiting: int) -> bool:
        """No notification on screen, or it had its NOTE_TURN while others wait."""
        overlay, note = self._overlay, self._note
        if not (overlay and note and overlay[0] is note[0]):
            return True  # other overlays are replaced right away
        return now >= overlay[1] or (waiting > 0 and now >= note[1] + NOTE_TURN)

    def hide_overlay(self, scene: Scene) -> None:
        """End this overlay now (an overlay that replaced it in the meantime stays)."""
        overlay = self._overlay
        if overlay and overlay[0] is scene:
            self._overlay = (scene, 0.0)  # expired, not None: the engine thread may be unpacking it

    # --- engine thread -----------------------------------------------------------
    def _rotation(self) -> list[PlaylistItem]:
        items = [i for i in self.playlist.items if i.scene in self.scenes]
        return items or [PlaylistItem(scene=sid) for sid in self.scenes if sid not in SCREENS]

    def _next(self, rotation: list[PlaylistItem], back: bool = False) -> int | None:
        """Index of the next item (back: the one before) whose time window and condition hold, None if none does."""
        t = time.localtime()
        for step in range(1, len(rotation) + 1):
            i = (self._index + (-step if back else step)) % len(rotation)
            if rotation[i].plays(self.data, t):
                return i
        return None

    def _play(self, rotation: list[PlaylistItem], i: int, now: float) -> None:
        self._index = i
        self._back = False
        self._current_id = rotation[i].scene
        self._switch_at = now + (rotation[i].duration or self.scenes[self._current_id].duration)

    def _triggers(self, rotation: list[PlaylistItem], busy: bool) -> tuple[int | None, list[int]]:
        """(a "once" item whose condition just became true, "while" items whose condition holds).
        Of several at once the others follow while their condition holds, when not busy with the first."""
        t = time.localtime()
        fired, late, held, met = None, None, [], {}
        for i, item in enumerate(rotation):
            if not (item.trigger and item.when) or not item.plays(self.data, t):
                continue
            if item.trigger == "while":
                held.append(i)
                continue
            key = (i, item.scene, item.when.key)
            met[key] = i
            if key not in self._met:
                if fired is None:
                    fired = key
                else:
                    self._late.add(key)
            elif key in self._late and late is None:
                late = key
        self._met = set(met)
        self._late &= self._met
        if fired is None and not busy:
            fired = late
        if fired is not None:
            self._late.discard(fired)
            return met[fired], held
        return None, held

    def idle(self) -> Scene:
        """What plays while no scene can: your own scene "idle" (System -> Screens), else the built-in
        look, made on first use (the engine starts after the mods, so the typewriter text exists)."""
        if "idle" in self.scenes:
            return self.scenes["idle"]
        if self._idle is None:
            from . import screens  # screens pulls in notifications and wifi; only needed here

            self._idle = self.parse_dict(screens.template("idle", self.size))
        return self._idle

    def _show_waiting(self, now: float) -> None:
        waiting = self._waiting
        while waiting:
            scene, seconds, queued, on_show = waiting.popleft()
            on_show()
            if now - queued <= MAX_WAIT:  # else the display was off or busy: it is in the list only
                self._note = (scene, now)
                self._overlay = (scene, now + seconds)
                return

    def current(self, now: float) -> Scene | None:
        if self._waiting and self._turn_over(now, len(self._waiting)):
            self._show_waiting(now)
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
            return self.idle()
        if any(item.trigger for item in rotation):
            busy = self._oneshot and now < self._switch_at and self._current_id in scenes
            fired, held = self._triggers(rotation, busy)
            if fired is not None:  # just became true: show it right away
                self._play(rotation, fired, now)
                self._oneshot = True
                return scenes[self._current_id]
            if busy:
                return scenes[self._current_id]
            self._oneshot = False
            if held:  # only these, in turn, while their conditions hold
                if self._index not in held or now >= self._switch_at or self._current_id not in scenes:
                    if self._back:
                        i = next((i for i in reversed(held) if i < self._index), held[-1])
                    else:
                        i = next((i for i in held if i > self._index), held[0])
                    self._play(rotation, i, now)
                return scenes[self._current_id]
        if now >= self._switch_at or self._current_id not in scenes:
            i = self._next(rotation, self._back)
            if i is None:  # every condition fails: keep the current scene, look again in a second
                self._back = False
                self._switch_at = now + 1
                return scenes.get(self._current_id) or self.idle()
            self._play(rotation, i, now)
        return scenes[self._current_id]  # looked up by id so saved edits show up immediately
