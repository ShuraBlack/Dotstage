import random
import time

import pytest
from PIL import Image

from dotstage.app import App
from dotstage.nodes import Context, Scene, from_dict

VARIANTS = ({"type": "swarm"}, {"type": "swarm", "style": "fireflies"},
            *({"type": "automaton", "rule": r} for r in ("langton", "rule30", "rule90", "rule110", "wireworld")),
            {"type": "reaction"})


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = App(tmp_path_factory.mktemp("data"), backend="preview")
    assert app.mods.mods["effects"].loaded, app.mods.mods["effects"].error
    return app


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
@pytest.mark.parametrize("spec", VARIANTS, ids=lambda s: "-".join(map(str, s.values())))
def test_effect_fills_area_and_animates(app, spec, size):
    scene = Scene(children=[from_dict(spec)])
    ctx, frames = Context(), []
    for f in range(40):
        if scene.tick(f / 10, ctx, size):
            frames.append(scene._layer.tobytes())
    assert scene._layer.size == size
    assert scene._layer.convert("RGB").getbbox() is not None  # something is lit
    assert len(set(frames)) > 5  # it moves


@pytest.mark.parametrize("spec", [*VARIANTS, {"type": "swarm", "count": 40}, {"type": "reaction", "speed": 3}],
                         ids=lambda s: "-".join(map(str, s.values())))
def test_effect_is_fast(app, spec):
    scene, ctx = Scene(children=[from_dict(spec)]), Context()
    start = time.perf_counter()
    for f in range(50):
        scene.tick(f / 20, ctx, (64, 64))
    assert (time.perf_counter() - start) / 50 < 0.01  # ~0.1-2 ms here; a Pi 3 is 10-20x slower


def test_langton_starts_over_when_crowded(app):
    a = from_dict({"type": "automaton", "rule": "langton", "cell": 1})
    a.setup((32, 16))
    a._grid[:300] = b"\1" * 300  # 300 of 512 cells painted
    a.render((32, 16), 0)
    assert a._restarts == 1 and a._grid.count(0) > 480


def test_rule90_keeps_growing_and_restarts_when_dead(app):
    a = from_dict({"type": "automaton", "rule": "rule90", "cell": 1})
    a.setup((32, 16))
    for _ in range(40):  # on a ring of 32 cells rule 90 would die after 16 rows
        a._row()
    assert a._restarts == 0 and any(a._grid[-32:])
    a._grid[-32:] = bytes(32)
    a._row()
    assert a._restarts == 1 and any(a._grid[-32:])


def test_wireworld_electrons_do_not_pile_up(app):
    a = from_dict({"type": "automaton", "rule": "wireworld", "cell": 1})
    for seed in range(5):
        a._rnd = random.Random(seed)
        a.setup((64, 32))
        copper = sum(a._wire.histogram()[1:4])
        heads = []
        for _ in range(200):
            a._wire_step()
            heads.append(a._wire.histogram()[1])
        assert a._restarts == 0 and min(heads) > 0
        assert max(heads[100:]) < copper / 6  # one pulse per loop lap; a jammed loop has a head every 3 cells


def test_reaction_grows_then_starts_over_when_settled(app):
    r = from_dict({"type": "reaction"})
    r._rnd = random.Random(1)
    r.setup((64, 32))
    start = r._shown().histogram()[0]
    for _ in range(600):
        r.step()
    assert r._shown().histogram()[0] < start - 200  # the pattern spreads from the seeds
    r._v = Image.new("I", r._v.size)  # died out: noticed within a (sim) second
    for f in range(25):
        r.render((64, 32), f / 20)
    assert r._restarts == 1 and r._preset == 1 and r._shown().getbbox()
