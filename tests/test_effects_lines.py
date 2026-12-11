import random
import sys
import time

import pytest
from PIL import Image

from dotstage.app import App
from dotstage.nodes import REGISTRY, Context, Scene, from_dict

VARIANTS = [{"type": "wireframe", "shape": s} for s in ("cube", "octahedron", "icosahedron", "torus")] + [
    {"type": "curves", "mode": m} for m in ("spirograph", "lissajous", "pendulum_wave")] + [
    {"type": "sorting", "algorithm": a} for a in ("random", "bubble", "insertion", "quick", "merge", "heap")]


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = App(tmp_path_factory.mktemp("data"), backend="preview")
    assert app.mods.mods["effects"].loaded, app.mods.mods["effects"].error
    return app


@pytest.fixture
def fx(app):
    return sys.modules[REGISTRY["sorting"].__module__]


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
@pytest.mark.parametrize("cfg", VARIANTS, ids=lambda c: "-".join(c.values()))
def test_line_effect_fills_area_and_animates(app, cfg, size):
    scene = Scene(children=[from_dict(cfg)])
    ctx = Context()
    frames = []
    for f in range(30):
        if scene.tick(f / 10, ctx, size):
            frames.append(scene._layer.tobytes())
    assert scene._layer.size == size
    assert scene._layer.convert("RGB").getbbox() is not None
    assert len(set(frames)) > 5


@pytest.mark.parametrize("name", ["bubble", "insertion", "quick", "merge", "heap"])
def test_sort_steps_replayed_sort_the_bars(fx, name):
    rnd = random.Random(5)
    for n in (2, 3, 17, 32):
        vals = list(range(n))
        rnd.shuffle(vals)
        shown, ops = vals[:], list(fx.SORTS[name](vals[:]))
        for op, i, j in ops:  # what the display does with the steps
            if op == "swap":
                shown[i], shown[j] = shown[j], shown[i]
            elif op == "set":
                shown[i] = j
            else:
                assert op == "cmp" and 0 <= i < n and 0 <= j < n
        assert shown == sorted(vals), (name, n)
        assert any(op == "cmp" for op, *_ in ops)


def test_sorting_shuffles_sorts_pauses_and_starts_over(app):
    node = from_dict({"type": "sorting", "algorithm": "random", "speed": 2})
    node._rnd = random.Random(1)
    node.setup((64, 32))
    seen, algos = [], set()
    for _ in range(20 * 40):  # 40 s at 20 fps, a sort takes ~6 s at speed 2
        node.render((64, 32), 0)
        if not seen or seen[-1] != node._phase:
            seen.append(node._phase)
            if node._phase == "done":
                assert node._vals == sorted(node._vals)
        algos.add(node._algo)
    assert seen[:4] == ["shuffle", "sort", "done", "shuffle"]
    assert len(algos) >= 3  # random: a different algorithm each time


def test_spirograph_draws_holds_fades_and_picks_a_new_curve(app):
    node = from_dict({"type": "curves", "speed": 5})
    node._rnd = random.Random(2)
    node.setup((64, 32))
    first = node._spiro
    for f in range(20 * 15):
        img = node.render((64, 32), f / 20)
        if node._spiro != first:
            break
    assert node._spiro != first and img.size == (64, 32)


@pytest.mark.parametrize("cfg", VARIANTS[:8], ids=lambda c: "-".join(c.values()))
def test_line_effect_is_fast(app, cfg):
    node = from_dict(cfg)
    layer = Image.new("RGBA", (64, 64))
    ctx = Context()
    start = time.perf_counter()
    for f in range(50):
        node.update(f / 25, ctx)
        node.draw(layer, None, ctx)
    assert (time.perf_counter() - start) / 50 < 0.01  # ~0.1-0.6 ms here; generous for slow CI
