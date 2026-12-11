import itertools
import random
import sys
import time

import pytest
from PIL import Image

from dotstage.app import App
from dotstage.nodes import REGISTRY, Context, Scene, from_dict

EFFECTS = ("plasma", "lava_lamp", "fire", "matrix_rain", "life", "starfield",
           "fireworks", "aurora", "ripples", "tunnel", "sparkle", "equalizer", "sand", "aquarium",
           "maze", "mandelbrot", "hourglass", "metaballs", "swarm", "automaton", "reaction", "wireframe",
           "curves", "sorting")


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


def test_sand_piles_up_drains_and_starts_over(app):
    sand = from_dict({"type": "sand", "speed": 3})
    sand._rnd = random.Random(1)
    sand.setup((32, 16))
    cells, saw_pile = 32 * 16, False
    for _ in range(3000):
        sand.step()
        assert len(sand._grid) == cells  # grains only live inside the grid
        if not sand._draining:  # nothing gets lost: every grain is falling or settled
            assert cells - sand._grid.count(0) == sand._settled + len(sand._free)
        saw_pile |= sand._settled > cells * 0.5
        if sand._restarts:
            break
    assert saw_pile and sand._restarts == 1
    assert sand._grid.count(0) >= cells - 3  # a fresh, (nearly) empty start
    img = sand.render((32, 16), 0)
    assert img.size == (32, 16)


def test_aquarium_fish_stay_in_the_tank(app):
    tank = from_dict({"type": "aquarium", "fish": 8, "bubbles": 5, "speed": 5})
    tank._rnd = random.Random(2)
    tank.setup((64, 32))
    for f in range(600):
        img = tank.render((64, 32), f / 20)
        for x, y, *_, sprites in tank._fishes:
            fw, fh = sprites[0].size
            assert -1.5 <= x <= 64 - fw + 1.5 and 0 <= y <= tank._floor - fh
        assert all(0 <= b[1] <= tank._floor for b in tank._bubbles)
    assert img.size == (64, 32) and len(tank._fishes) == 8 and tank._bubbles
    assert img.getpixel((5, 31))[0] > 60  # sand at the bottom


def test_maze_is_perfect_and_solved(app):
    maze = from_dict({"type": "maze", "cell": 1})
    maze._rnd = random.Random(3)
    maze.setup((40, 24))
    (gw, gh), grid = maze._dims, maze._grid
    while maze._phase == "carve":
        maze.step()

    def links(x, y):  # neighbors with an open wall in between
        return [(x + dx, y + dy) for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0))
                if 0 <= x + dx < gw and 0 <= y + dy < gh and grid[(maze._at(x, y) + maze._at(x + dx, y + dy)) // 2]]

    edges = sum(len(links(x, y)) for x in range(gw) for y in range(gh)) // 2
    seen, todo = {(0, 0)}, [(0, 0)]
    while todo:
        for n in links(*todo.pop()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    assert len(seen) == gw * gh and edges == gw * gh - 1  # connected with n-1 links: a tree, no cycles
    while maze._phase == "solve":
        maze.step()
    path = maze._stack
    assert maze._phase == "done" and path[0] == (0, 0) and path[-1] == (gw - 1, gh - 1)
    assert all(b in links(*a) for a, b in itertools.pairwise(path))
    assert all(grid[maze._at(*c)] == 3 for c in path) and len(set(path)) == len(path)
    for f in range(4 * 25 + 2):  # the solved maze stays up for 4 s, then a new one starts
        maze.render((40, 24), f / 25)
    assert maze._restarts == 1 and maze._phase == "carve"


def test_mandelbrot_keeps_zooming_and_restarts_at_the_precision_limit(app):
    mod = sys.modules[REGISTRY["mandelbrot"].__module__]
    m = from_dict({"type": "mandelbrot"})
    m.setup((64, 32))
    for f in range(120):  # 6 s at 20 fps, normal speed: 2 doublings, keyframes never hold it up
        img = m.render((64, 32), f / 20)
    assert img.size == (64, 32) and m._kz == 1 and m._z == pytest.approx(2, abs=0.05)
    m._kz = m._z = mod.ZOOM_LIMIT - 1
    for f in range(80):
        m.render((64, 32), f / 20)
    assert m._spot == 1 and m._z < 1  # next spot, from the top again


def test_templates_valid_in_both_languages(app):
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("effects/")}
            assert len(tpls) == 29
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


def test_bounce_glides_bounces_and_changes_color(app):
    ctx = Context(assets=app.assets)
    node = from_dict({"type": "bounce"})  # default: the Dotstage logo, 14x14
    scene = Scene(children=[node])
    boxes, colors = set(), set()
    for f in range(300):  # 30 s at 8 px/s: several bounces on 64x32
        scene.tick(f / 10, ctx, (64, 32))
        frame = scene._layer.convert("RGB")
        box = frame.getbbox()
        assert box and box[2] - box[0] == 14 and box[3] - box[1] == 14  # always whole, never cut off
        boxes.add(box)
        colors.add(max(frame.getcolors(), key=lambda c: sum(c[1]))[1])
    assert {b[0] for b in boxes} >= {0, 50} and {b[1] for b in boxes} >= {0, 18}  # reaches every edge
    assert len(colors) > 2 and (255, 178, 36) in colors  # new colors, and the logo's own in between

    node.color_change = False
    node.height = 100  # larger than the area: shrunk to fit
    scene.tick(31, ctx, (64, 32))
    assert scene._layer.convert("RGB").getbbox()[3] - scene._layer.convert("RGB").getbbox()[1] == 32

    node.asset = "missing"
    scene.tick(32, ctx, (64, 32))
    assert scene._layer.convert("RGB").getbbox() is None  # nothing to bounce: stays black


def test_bounce_on_a_square_panel_does_not_loop_through_the_edge_middles(app):
    ctx = Context(assets=app.assets)
    scene = Scene(children=[from_dict({"type": "bounce", "color_change": False})])
    left = set()  # y where the logo touches the left edge
    for f in range(600):  # 5 min at 8 px/s, 2 frames a second
        scene.tick(f / 2, ctx, (64, 64))
        box = scene._layer.convert("RGB").getbbox()
        if box[0] == 0:
            left.add(box[1])
    assert len(left) >= 4 and max(left) - min(left) > 25  # all along the edge, not only its middle (y 25)


def test_bounce_draws_only_when_it_moves(app):
    scene = Scene(children=[from_dict({"type": "bounce"})])
    ctx = Context(assets=app.assets)
    redraws = sum(scene.tick(f / 25, ctx, (64, 32)) for f in range(250))  # 10 s at 8 px/s
    assert redraws <= 150  # was every frame (200 at 20 fps)
