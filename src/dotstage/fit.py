"""Templates on panels of other sizes. Templates are drawn for 64x32 (and some for 64x64); on
another panel the best fitting variant is scaled by a whole number (128x64 = 64x32 twice as big:
positions, sizes and fonts) and centered in what is left. Full-width/-height elements such as
backgrounds and effects keep filling the whole panel. Runs once when a scene is made from a template.
"""

from __future__ import annotations

from typing import Any

from .nodes import REGISTRY

BASE = (64, 32)  # size of a template without "@WxH"
PIXELS = ("x", "y", "w", "h", "r", "x2", "y2", "size", "radius", "border_width", "width", "thickness", "gap",
          "padding")


def best_variant(variants: dict[tuple[int, int], Any], size: tuple[int, int]) -> tuple[int, int] | None:
    """The variant size covering most of the panel at a whole-number scale (exact size first;
    64x32 on smaller panels, as before; None if only bigger variants exist)."""
    if size in variants:
        return size
    fitting = [(min(size[0] // w, size[1] // h) ** 2 * w * h, -abs(w / h - size[0] / size[1]), (w, h))
               for w, h in variants if size[0] >= w and size[1] >= h]
    return max(fitting)[2] if fitting else (BASE if BASE in variants else None)


def _scale_node(node: dict, k: int) -> dict:
    fields = getattr(REGISTRY.get(node.get("type")), "model_fields", {})
    out = dict(node)
    for key in PIXELS:
        if isinstance(out.get(key), int | float) and not isinstance(out.get(key), bool):
            out[key] = out[key] * k
    if isinstance(out.get("points"), list):  # polygon: [[x, y], ...]; graph: a count
        out["points"] = [[c * k for c in p] if isinstance(p, list) else p for p in out["points"]]
    if node.get("type") == "icon":  # size counts for Lucide icons only: grow by it (crisper) or by scale, not both
        size = node.get("size", fields["size"].default)
        if "size" in node:
            out["size"] = size
        if str(node.get("icon")).startswith("lucide:") and size * k <= 48:
            return {**out, "size": size * k}
    if "scale" in fields:
        top = min((m.le for m in fields["scale"].metadata if hasattr(m, "le")), default=None)
        value = (out.get("scale") or fields["scale"].default or 1) * k
        out["scale"] = min(value, top) if top else value  # fonts go up to 4x
    speed = fields.get("speed")
    if speed and "pixels per second" in (speed.description or ""):  # same look: px/s grow with the text
        out["speed"] = out.get("speed", speed.default) * k
    if isinstance(out.get("children"), list):
        out["children"] = [_scale_node(c, k) if isinstance(c, dict) else c for c in out["children"]]
    return out


def fit(tpl: dict, base: tuple[int, int], size: tuple[int, int]) -> dict:
    """The template drawn for base, scaled and centered for a panel of size."""
    k = max(1, min(size[0] // base[0], size[1] // base[1]))
    dx, dy = max(0, (size[0] - base[0] * k) // 2), max(0, (size[1] - base[1] * k) // 2)
    if (k, dx, dy) == (1, 0, 0):
        return tpl
    children = []
    for child in tpl.get("children", []):
        if not isinstance(child, dict):
            children.append(child)
            continue
        fields = getattr(REGISTRY.get(child.get("type")), "model_fields", {})
        node = _scale_node(child, k)
        for pos, dim, shift, full in (("x", "w", dx, base[0]), ("y", "h", dy, base[1])):
            if dim in fields and child.get(pos, 0) == 0 and child.get(dim, fields[dim].default) in (0, full):
                node[pos], node[dim] = 0, 0  # spans the template: spans the panel
            else:
                node[pos] = node.get(pos, 0) + shift
        children.append(node)
    return {**tpl, "children": children}
