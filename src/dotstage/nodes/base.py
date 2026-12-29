"""Node tree: primitives (leaves), widgets (built from primitives) and groups/scenes.

Scheduling per node:
- update_hz: how often update() runs (0 = once, when the node starts).
- render_hz: upper limit for how often a change gets re-rasterized (0 = every frame it changed).
Containers cache their RGBA layer and only redraw when a descendant reported a change.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import cache
from typing import Any, ClassVar, Literal

from PIL import Image, ImageColor, ImageDraw, ImageFont
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    SerializeAsAny,
    field_validator,
    model_serializer,
)

from .filters import Filter, _opacity, apply_filters
from .motion import Motion
from .motion import offset as motion_offset

log = logging.getLogger(__name__)
NO_SHIFT = (0, 0, 100)  # motion: (dx, dy, opacity %)


def _num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


class Condition(BaseModel):
    """Data condition, e.g. "spotify.is_playing" is set: for playlist items and for elements."""

    key: str = Field(min_length=1)
    op: Literal["set", "unset", "==", "!=", ">", "<"] = "set"
    value: str = ""

    def check(self, data: dict[str, Any]) -> bool:
        v = live(data.get(self.key))
        if self.op in ("set", "unset"):
            return bool(v) == (self.op == "set")  # missing, "", 0 and False count as unset
        a, b = _num(v), _num(self.value)
        if self.op in (">", "<"):
            return a is not None and b is not None and (a > b if self.op == ">" else a < b)
        same = a == b if a is not None and b is not None else str(v).lower() == self.value.strip().lower()
        return same == (self.op == "==")

REGISTRY: dict[str, type[Node]] = {}
MAX_PX = 4096  # sizes far beyond any panel; drawing a huge circle or layer would stall the render loop


def register(type_name: str):
    """Class decorator: makes a node type loadable from JSON by its "type" field."""

    def deco(cls: type[Node]) -> type[Node]:
        old = REGISTRY.get(type_name)
        if old is not None and old.__module__ != cls.__module__:  # same module = mod reloaded
            raise ValueError(f"node type {type_name!r} already registered")
        cls.type_name = type_name
        REGISTRY[type_name] = cls
        return cls

    return deco


def from_dict(data: dict[str, Any]) -> Node:
    try:
        cls = REGISTRY[data["type"]]
    except KeyError:
        raise ValueError(f"unknown node type {data.get('type')!r}") from None
    return cls.model_validate(data)


@dataclass
class Context:
    """What nodes may read while updating/drawing. Only the engine thread touches nodes."""

    data: dict[str, Any] = field(default_factory=dict)
    assets: Any = None  # AssetManager; None in tests
    still: bool = False  # one picture only (thumbnails): no background work such as a video's ffmpeg

    def font(self, name: str) -> Any:
        return self.assets.font(name) if self.assets else ImageFont.load_default()

    def image(self, name: str) -> Image.Image | None:
        return self.assets.image(name) if self.assets else None

    def frames(self, name: str) -> list[tuple[Image.Image, float]]:
        return self.assets.frames(name) if self.assets else []


_PLACEHOLDER = re.compile(r"\{([\w.\-]+)(?::([^{}]*))?\}")


def running(value: float, rate: float, maximum: float | None = None) -> dict[str, float]:
    """A data value that keeps moving between fetches, e.g. a song's position: placeholders read
    `value + seconds since now * rate`, at most `maximum`. Plain JSON, so it can be published."""
    out = {"from": value, "at": time.time(), "rate": rate}
    return out if maximum is None else {**out, "max": maximum}


def live(value: Any) -> Any:
    """The current value of a running() value; anything else unchanged."""
    if isinstance(value, dict) and "rate" in value and "at" in value:
        try:
            v = value.get("from", 0) + (time.time() - value["at"]) * value["rate"]
            return min(v, value["max"]) if "max" in value else v
        except TypeError:  # an API's own object that only looks like one, e.g. {"rate": "1.2", "at": "..."}
            pass
    return value


def bind(text: str, data: dict[str, Any]) -> str:
    """Replace {key} / {key:fmt} with values from the data store; unknown and empty (None) ones show '--'.
    The extra format "m:ss" shows seconds as minutes:seconds (e.g. a song's position)."""

    def sub(m: re.Match) -> str:
        value, spec = live(data.get(m.group(1))), m.group(2) or ""
        if value is None:
            return "--"
        try:
            if spec == "m:ss":
                secs = max(0, int(value))
                return f"{secs // 60}:{secs % 60:02d}"
            return format(value, spec)
        except (ValueError, TypeError):
            return str(value)

    return _PLACEHOLDER.sub(sub, text)


# field names that hold colors (as in the web UI's color picker)
COLOR_FIELD = re.compile(r"(color|fill|outline|background|border|shadow|track|marker)2?$|^colors$")


def bind_color(value: str, data: dict[str, Any]) -> str:
    """A color with placeholders, e.g. "{global.accent}" or "{weather_warnings.color}40";
    magenta when it does not resolve to a color, so the mistake is visible."""
    bound = bind(value, data)
    try:
        ImageColor.getrgb(bound)
    except ValueError:
        return "#ff00ff"
    return bound


@cache
def _color_fields(cls: type) -> tuple[str, ...]:
    return tuple(name for name in cls.model_fields if COLOR_FIELD.search(name))


def _color_refs(node: Node) -> tuple[str, ...]:
    """Data keys the colors of an element (and of its filters) refer to."""
    values = [f.color for f in node.filters]
    for name in _color_fields(type(node)):
        value = node.__dict__.get(name)
        values += value if isinstance(value, list) else [value]
    return tuple(m[1] for v in values if isinstance(v, str) and "{" in v for m in _PLACEHOLDER.finditer(v))


# held while colors are swapped and while a scene is dumped: the web thread saving a scene never sees
# a resolved color without its placeholder. Reentrant: dumping a node dumps its children.
_SWAP = threading.RLock()


@contextmanager
def colors_bound(node: Node, ctx: Context):
    """While drawing, color fields with placeholders hold the resolved colors, so every element
    (also from mods) supports them; the stored scene keeps the placeholders."""
    saved = {}
    for name in _color_fields(type(node)):
        value = node.__dict__.get(name)
        if (isinstance(value, str) and "{" in value) or (
                isinstance(value, list) and any(isinstance(v, str) and "{" in v for v in value)):
            saved[name] = value
    if not saved:
        yield
        return
    bound = {name: bind_color(value, ctx.data) if isinstance(value, str) else
             [bind_color(v, ctx.data) if isinstance(v, str) and "{" in v else v for v in value]
             for name, value in saved.items()}
    with _SWAP:
        node._unbound = saved  # a scene dumped meanwhile (web thread) shows the placeholders
        node.__dict__.update(bound)  # __dict__: bypasses validation and dirty marking
    try:
        yield
    finally:
        with _SWAP:
            node.__dict__.update(saved)
            node._unbound = None


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    type_name: ClassVar[str] = ""
    type: str = ""
    name: str = ""
    x: int = 0
    y: int = 0
    visible: bool = True
    when: Condition | None = Field(None, description="only drawn while this data condition holds")
    update_hz: float = Field(0, ge=0)
    render_hz: float = Field(0, ge=0)
    filters: list[Filter] = Field([], description="applied in order to what this element draws")
    motion: list[Motion] = Field([], description="simple animations, combined")

    _started: bool = PrivateAttr(False)
    _dirty: bool = PrivateAttr(True)
    _when_met: bool = PrivateAttr(True)  # result of `when` at the last tick
    _on: bool = PrivateAttr(False)  # the parent drew it at the last tick
    _unbound: dict | None = PrivateAttr(None)  # placeholder colors while colors_bound() draws
    _next_update: float = PrivateAttr(0.0)
    _next_render: float = PrivateAttr(0.0)
    _t0: float = PrivateAttr(0.0)  # when the node started: time base of its motion
    _shift: tuple[int, int, int] = PrivateAttr(NO_SHIFT)
    _broken: bool = PrivateAttr(False)  # it failed: logged once, not every frame
    _color_keys: tuple[str, ...] | None = PrivateAttr(None)  # see _color_refs(), None = look again
    _color_seen: list | None = PrivateAttr(None)  # their values at the last tick

    @model_serializer(mode="wrap")
    def _keep_placeholders(self, handler):
        with _SWAP:
            data = handler(self)
            unbound = self._unbound
        if unbound and isinstance(data, dict):
            data.update(unbound)
        return data

    @field_validator("when", mode="before")
    @classmethod
    def _no_empty_condition(cls, v: Any) -> Any:
        return None if isinstance(v, dict) and not v.get("key") else v  # just added in the editor

    def model_post_init(self, _ctx: Any) -> None:
        if not self.type:
            self.type = self.type_name
        elif self.type != self.type_name:
            raise ValueError(f"type {self.type!r} does not match class {type(self).__name__}")

    def __setattr__(self, key: str, value: Any) -> None:
        super().__setattr__(key, value)
        if not key.startswith("_"):
            self._dirty = True  # any config change (e.g. from the web editor) forces a redraw
            self._color_keys = None

    def __getattr__(self, name: str) -> Any:
        # private attributes (_dirty, _layer ...) are read every frame; pydantic's own lookup takes
        # ~25x as long and was about a third of the render time
        try:
            return self.__pydantic_private__[name]
        except (KeyError, TypeError):
            return super().__getattr__(name)

    # --- override in subclasses -------------------------------------------------
    def update(self, now: float, ctx: Context) -> None:
        """Change state; call self.mark_dirty() when the look changed."""

    def draw(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: Context) -> None:
        """Paint onto the parent layer at (self.x, self.y)."""

    def bounds(self, ctx: Context, parent: tuple[int, int]) -> tuple[int, int, int, int] | None:
        """(x, y, w, h) in parent coordinates, for selecting/dragging in the editor. None = unknown."""
        return None

    # --- engine -------------------------------------------------------------------
    def mark_dirty(self) -> None:
        self._dirty = True

    def reset(self) -> None:
        self._started = False
        self._dirty = True
        self._next_update = self._next_render = 0.0
        self._broken = False

    def tick(self, now: float, ctx: Context, size: tuple[int, int]) -> bool:
        """Run due updates. True if the node changed and may be re-rendered now."""
        if self._color_keys is None:
            self._color_keys = _color_refs(self)
        if self._color_keys:
            seen = [ctx.data.get(k) for k in self._color_keys]
            if seen != self._color_seen:
                if self._color_seen is not None:
                    self._colors_changed()
                self._color_seen = seen
        if self.when is not None and self.when.check(ctx.data) != self._when_met:
            self._when_met = not self._when_met
            self._dirty = True  # the parent has to draw it again, or leave it out
        if not self._started:
            self._t0 = now
        shift = motion_offset(self.motion, now - self._t0, size) if self.motion else NO_SHIFT
        if shift != self._shift:
            self._shift = shift
            self._dirty = True  # the parent draws it at the new place
        if not self._started:
            self._started = True
            self._run_update(now, ctx)
            self._dirty = True
        elif self.update_hz and now >= self._next_update:
            self._run_update(now, ctx)
        if self.update_hz and now >= self._next_update:
            self._next_update = _next(self._next_update, now, self.update_hz)
        if self._dirty and (not self.render_hz or now >= self._next_render):
            self._dirty = False
            if self.render_hz:
                self._next_render = _next(self._next_render, now, self.render_hz)
            return True
        return False

    def _colors_changed(self) -> None:
        self.type = self.type  # like an edited field: also drops pictures and palettes made from the old color

    def _failed(self, what: str) -> None:
        """Log the current exception, once until the element is reset: some would fail on every frame."""
        if not self._broken:
            self._broken = True
            log.exception("%s failed in %s %r", what, self.type, self.name)

    def _run_update(self, now: float, ctx: Context) -> None:
        try:
            self.update(now, ctx)
        except Exception:  # noqa: BLE001 - logged by _failed()
            # a broken node (e.g. from a mod) must not stop the render loop
            self._failed("update")


def _next(due: float, now: float, hz: float) -> float:
    """Next due time on a fixed grid. `now + period` would add the frame's lateness every time: a
    1 Hz clock with seconds skipped one about every 3 minutes."""
    due += 1 / hz
    return due if due > now else now + 1 / hz  # fell behind (start, pause, slow frame): start over


def _paste(dst: Image.Image, src: Image.Image, x: int, y: int, opacity: int) -> None:
    """alpha_composite at (x, y), which may be partly or fully outside dst; opacity in %."""
    if opacity <= 0 or x >= dst.width or y >= dst.height or -x >= src.width or -y >= src.height:
        return
    if opacity < 100:
        src = _opacity(src.copy(), opacity, None)
    dst.alpha_composite(src, dest=(max(0, x), max(0, y)), source=(max(0, -x), max(0, -y)))


def _bound_filters(node: Node, ctx: Context) -> list[Filter]:
    return [f.model_copy(update={"color": bind_color(f.color, ctx.data)}) if "{" in f.color else f
            for f in node.filters]


class Container(Node):
    """Node with its own cached layer. w/h of 0 = size of the parent."""

    w: int = Field(0, ge=0, le=MAX_PX)
    h: int = Field(0, ge=0, le=MAX_PX)

    _layer: Image.Image | None = PrivateAttr(None)

    def parts(self) -> list[Node]:
        return []

    def layer_size(self, parent: tuple[int, int]) -> tuple[int, int]:
        return (self.w or parent[0], self.h or parent[1])

    def reset(self) -> None:
        super().reset()
        for p in self.parts():
            p.reset()

    def tick(self, now: float, ctx: Context, size: tuple[int, int]) -> bool:
        inner = self.layer_size(size)
        changed = False
        for p in self.parts():
            if not p.visible and not p._on:
                continue  # switched off: no work at all, e.g. no ffmpeg for a video
            due = False
            try:
                due = p.tick(now, ctx, inner)
            except Exception:  # noqa: BLE001 - one broken element must not freeze the scene (or kill the editor thread)
                p._failed("tick")
            shown = p.visible and p._when_met
            changed |= shown != p._on or (shown and due)  # a hidden one keeps running without a redraw
            p._on = shown
        if changed:
            self._dirty = True
        if super().tick(now, ctx, size) or self._layer is None:  # parent size: for its own motion
            self._render(ctx, inner)
            return True
        return False

    def _colors_changed(self) -> None:
        self._dirty = True  # its parts get the placeholders and look for themselves: no rebuild

    def _render(self, ctx: Context, size: tuple[int, int]) -> None:
        if self._layer is None or self._layer.size != size:
            self._layer = Image.new("RGBA", size)
        else:
            self._layer.paste((0, 0, 0, 0), (0, 0, *size))
        draw = ImageDraw.Draw(self._layer)
        draw.fontmode = "1"  # no anti-aliasing: blurry edges look bad on LEDs
        try:
            with colors_bound(self, ctx):
                self.draw_background(self._layer, draw, ctx)
        except Exception:  # noqa: BLE001 - logged by _failed()
            self._failed("background")
        for p in self.parts():
            if not p.visible or not p._when_met:
                continue
            try:
                with colors_bound(p, ctx):
                    dx, dy, opacity = p._shift
                    if isinstance(p, Container) and p._shift != NO_SHIFT:  # it filtered its own layer
                        if p._layer is not None:
                            _paste(self._layer, p._layer, p.x + dx, p.y + dy, opacity)
                    elif not isinstance(p, Container) and (p.filters or p._shift != NO_SHIFT):
                        own = Image.new("RGBA", size)
                        own_draw = ImageDraw.Draw(own)
                        own_draw.fontmode = "1"
                        p.draw(own, own_draw, ctx)
                        _paste(self._layer, apply_filters(own, _bound_filters(p, ctx)), dx, dy, opacity)
                    else:
                        p.draw(self._layer, draw, ctx)
            except Exception:  # noqa: BLE001 - logged by _failed()
                p._failed("draw")
        if self.filters:
            try:
                self._layer = apply_filters(self._layer, _bound_filters(self, ctx))
            except Exception:  # noqa: BLE001 - logged by _failed()
                self._failed("filters")

    def draw_background(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: Context) -> None:
        pass

    def bounds(self, ctx, parent):
        return (self.x, self.y, *self.layer_size(parent))

    def draw(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: Context) -> None:
        if self._layer is not None:
            img.alpha_composite(self._layer, (self.x, self.y))


class Widget(Container):
    """Reusable block built from primitives. Only the widget's own fields are serialized;
    build() recreates the parts whenever a field changes."""

    _parts: list[Node] = PrivateAttr(default_factory=list)
    _built: bool = PrivateAttr(False)

    def __setattr__(self, key: str, value: Any) -> None:
        super().__setattr__(key, value)
        if not key.startswith("_"):
            self._built = False

    def build(self, ctx: Context, size: tuple[int, int]) -> list[Node]:
        return []

    def parts(self) -> list[Node]:
        return self._parts

    def reset(self) -> None:
        self._built = False
        super().reset()

    def tick(self, now: float, ctx: Context, size: tuple[int, int]) -> bool:
        if not self._built:
            try:
                self._parts = self.build(ctx, self.layer_size(size))
            except Exception:  # stays empty until a field changes or the scene restarts
                log.exception("build failed in %s %r", self.type, self.name)
                self._parts = []
            self._built = True
            self._dirty = True
        return super().tick(now, ctx, size)


@register("group")
class Group(Container):
    children: list[SerializeAsAny[Node]] = []

    @field_validator("children", mode="before")
    @classmethod
    def _load_children(cls, value: Any) -> Any:
        return [from_dict(c) if isinstance(c, dict) else c for c in value]

    def parts(self) -> list[Node]:
        return self.children
