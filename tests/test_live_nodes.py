"""The animated pictures of live data: they move, and they cope with missing data and odd sizes."""

import json
from pathlib import Path

import pytest

import dotstage
from dotstage.nodes import Context, from_dict

MODS = Path(dotstage.__file__).parent / "mods_builtin"
NODES = {"iss_map": "iss", "flight_sky": "flights", "quake_map": "quakes", "solar_flow": "solar",
         "water_level": "pegel", "print_view": "printer3d"}


def frames(kind, data, size=(64, 32), **fields):
    scene = from_dict({"type": "scene", "children": [{"type": kind, **fields}]})
    out = []
    for i in range(4):
        scene.tick(100 + i * 0.4, Context(data=data), size)
        out.append(scene._layer.tobytes())
    assert not scene.children[0]._broken  # errors are only logged
    return out


@pytest.mark.parametrize("kind", NODES)
def test_moves_and_survives(app, kind):
    data = json.loads((MODS / NODES[kind] / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64), (128, 64)):
        assert len(set(frames(kind, data, size))) > 1
    frames(kind, {})  # service without data yet
    frames(kind, dict.fromkeys(data))  # every value None
    for w, h in ((8, 8), (9, 40), (60, 9), (3, 3)):
        frames(kind, data, w=w, h=h)
    frames(kind, data, x=-10, y=-5, w=64, h=32)


def test_solar_flow_direction(app):
    def lit(grid, load):
        node = from_dict({"type": "solar_flow", "sun_color": "#0000ff", "grid_color": "#ff0000"})
        img = node.render((64, 32), 0, {"power": 500, "grid": grid, "load": load})
        return img.getpixel((45, 26))[:3]

    assert lit(-200, 300) == (0, 0, 255)  # surplus: solar power to the grid
    assert lit(200, 700) == (255, 0, 0)  # grid power to the house
