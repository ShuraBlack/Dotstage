"""hourglass and metaballs of the effects mod."""

import random
import time

import pytest
from PIL import Image

from dotstage.app import App
from dotstage.nodes import REGISTRY, Context, Scene, from_dict


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = App(tmp_path_factory.mktemp("data"), backend="preview")
    assert app.mods.mods["effects"].loaded, app.mods.mods["effects"].error
    return app


def frames(node: dict, size, n=40, data=None) -> list[bytes]:
    scene = Scene(children=[from_dict(node)])
    ctx = Context(data=data or {})
    out = []
    for f in range(n):
        if scene.tick(f / 10, ctx, size):
            out.append(scene._layer.tobytes())
    assert scene._layer.size == size
    assert scene._layer.convert("RGB").getbbox() is not None  # something is lit
    return out


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
@pytest.mark.parametrize("node", [{"type": "hourglass"}, {"type": "metaballs"}])
def test_effect_fills_area_and_animates(app, node, size):
    assert len(set(frames(node, size))) > 5  # it moves


@pytest.mark.parametrize("typ", ["hourglass", "metaballs"])
def test_effect_is_fast(app, typ):
    node = REGISTRY[typ]()
    layer = Image.new("RGBA", (64, 64))
    ctx = Context()
    start = time.perf_counter()
    for f in range(50):
        node.update(f / 25, ctx)
        node.draw(layer, None, ctx)
    assert (time.perf_counter() - start) / 50 < 0.01  # ~0.1-0.6 ms here; generous for slow CI


def test_hourglass_runs_through_turns_and_starts_over(app):
    glass = from_dict({"type": "hourglass", "duration": 5})
    glass._rnd = random.Random(2)
    glass.setup((32, 32))
    walls = bytes(glass._grid)
    assert glass._grains > 50
    for frame in range(5 * 30 + 1):  # 5 s at 30 frames per second
        glass.render((32, 32), frame / 30)
    for _ in range(60):  # the last grains land
        if glass._turn >= 0:
            break
        frame += 1
        glass.render((32, 32), frame / 30)
    sand = sum(1 for a, b in zip(glass._grid, walls, strict=True) if b == 0 and a)
    assert glass._turn >= 0 and glass._poured == glass._grains and sand == glass._grains  # nothing lost
    assert all(a == 255 for a, b in zip(glass._grid, walls, strict=True) if b == 255)  # walls stay walls
    for i in range(1, 2 * 30 + 1):  # turning over, then a full top again
        img = glass.render((32, 32), (frame + i) / 30)
    assert glass._turns == 1 and glass._poured < 5 and img.size == (32, 32)


def test_hourglass_keeps_real_time_when_frames_are_late(app):
    glass = from_dict({"type": "hourglass", "duration": 60})
    glass.setup((32, 32))
    for i in range(1, 31):  # 1 frame a second instead of 30
        glass.render((32, 32), 100 + i)
    assert 28 < glass._elapsed < 31
    glass.reset()  # the scene was away for a while: it goes on where it was
    glass.render((32, 32), 900)
    assert glass._elapsed < 31


def test_effects_draw_as_often_as_asked_and_follow_a_color(app):
    ctx = Context(data={"global.c": "#ff0000"}, assets=app.assets)
    glass = from_dict({"type": "hourglass", "color": "{global.c}", "update_hz": 20})
    scene = Scene(children=[glass])
    assert sum(scene.tick(5 + f / 60 + 0.013 * (f % 2), ctx, (32, 32)) for f in range(60)) >= 19
    before = list(glass._pal)
    ctx.data["global.c"] = "#0000ff"
    scene.tick(7, ctx, (32, 32))
    assert glass._pal != before
