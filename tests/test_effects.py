import time

import pytest
from PIL import Image

from pyxel.app import App
from pyxel.nodes import REGISTRY, Context, Scene, from_dict

EFFECTS = ("plasma", "lava_lamp", "fire", "matrix_rain", "life", "starfield",
           "fireworks", "aurora", "ripples", "tunnel", "sparkle", "equalizer")


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = App(tmp_path_factory.mktemp("data"), backend="preview")
    assert app.mods.mods["effects"].loaded, app.mods.mods["effects"].error
    return app


@pytest.mark.parametrize("size", [(64, 32), (64, 64)])
@pytest.mark.parametrize("typ", EFFECTS)
def test_effect_fills_area_and_animates(app, typ, size):
    scene = Scene(children=[from_dict({"type": typ})])
    ctx = Context()
    frames = []
    for f in range(30):
        if scene.tick(f / 10, ctx, size):
            frames.append(scene._layer.tobytes())
    assert scene._layer.size == size
    assert scene._layer.convert("RGB").getbbox() is not None  # something is lit
    assert len(set(frames)) > 5  # it moves


def test_effect_as_background_respects_box(app):
    scene = Scene(background="#123456", children=[from_dict({"type": "plasma", "x": 10, "y": 4, "w": 20, "h": 8})])
    scene.tick(0, Context(), (64, 32))
    img = scene._layer.convert("RGB")
    assert img.getpixel((5, 2)) == (0x12, 0x34, 0x56)  # outside: untouched
    assert img.getpixel((20, 8)) != (0x12, 0x34, 0x56)


def test_life_reseeds_when_stagnant(app):
    life = from_dict({"type": "life", "cell": 1})
    life.setup((16, 16))
    life._cells = Image.new("L", (16, 16))
    for bx, by in ((1, 1), (6, 1), (1, 6), (6, 6), (11, 11)):  # blocks: a still life
        for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):
            life._cells.putpixel((bx + x, by + y), 255)
    life.step()
    assert life._reseeds == 0
    life.step()  # same board again -> stuck
    assert life._reseeds == 1
    assert life._cells.histogram()[255] > 20  # fresh random soup


def test_templates_valid_in_both_languages(app):
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("effects/")}
            assert len(tpls) == 15
            for tpl in tpls.values():
                app.scenes.parse_dict(tpl)
    assert app.templates_for((64, 64), "de")["effects/fireplace"]["name"] == "Kamin"
    assert {k for k in app.templates if k.startswith("effects/")} >= {
        "effects/plasma-clock", "effects/plasma-clock@64x64"}


@pytest.mark.parametrize("typ", EFFECTS)
def test_effect_is_fast(app, typ):
    node = REGISTRY[typ]()
    layer = Image.new("RGBA", (64, 64))
    ctx = Context()
    start = time.perf_counter()
    for f in range(50):
        node.update(f / 25, ctx)
        node.draw(layer, None, ctx)
    assert (time.perf_counter() - start) / 50 < 0.01  # ~0.1-0.3 ms here; generous for slow CI
