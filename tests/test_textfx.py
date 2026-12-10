import pytest

from dotstage.app import App
from dotstage.nodes import Context, Scene, from_dict

ANIMATIONS = ("none", "typewriter", "decode", "drop", "fade", "wave", "glitch")
COLOR_FX = ("solid", "rainbow", "pulse", "flicker", "shine")


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = App(tmp_path_factory.mktemp("data"), backend="preview")
    assert app.mods.mods["textfx"].loaded, app.mods.mods["textfx"].error
    return app


def frames(node: dict, times, size=(64, 32)):
    scene, ctx, out = Scene(children=[from_dict({"type": "animated_text", "font": "6x10", **node})]), Context(), []
    scene.children[0]._rnd.seed(1)  # flicker and glitch are random: same frames on every run
    f = 0
    for t in times:
        while f / 25 <= t:
            scene.tick(f / 25, ctx, size)
            f += 1
        out.append(scene._layer.convert("RGB").copy())
    return out


@pytest.mark.parametrize("color_fx", COLOR_FX)
@pytest.mark.parametrize("animation", ANIMATIONS)
def test_every_combination_draws_and_moves(app, animation, color_fx):
    imgs = frames({"text": "Hello", "y": 10, "animation": animation, "color_fx": color_fx},
                  [1 + i * 0.12 for i in range(40)])
    assert sum(bool(img.getbbox()) for img in imgs) > len(imgs) * 0.8  # lit except while an intro restarts
    if (animation, color_fx) not in {("none", "solid"), ("typewriter", "solid"), ("decode", "solid"),
                                     ("drop", "solid"), ("fade", "solid")}:
        assert len({img.tobytes() for img in imgs}) > 2  # it keeps moving


def lit(img):
    return img.convert("L").point(lambda v: 255 if v else 0).histogram()[255]


def test_typewriter_reveals_then_repeats(app):
    a, b, c, d = frames({"text": "Hello world", "animation": "typewriter", "hold": 1}, [0.2, 0.6, 1.2, 2.1])
    assert lit(a) < lit(b) < lit(c)  # letters appear one by one
    assert lit(d) < lit(c)  # cycle = 11/12 s + 1 s hold: started over


def test_decode_settles_on_the_real_text(app):
    plain, = frames({"text": "PYXEL", "animation": "none"}, [3])
    decoded, = frames({"text": "PYXEL", "animation": "decode", "hold": 0}, [3])
    assert decoded.tobytes() == plain.tobytes()


def test_fade_is_transparent_over_a_background(app):
    scene = Scene(background="#204080", children=[from_dict({"type": "animated_text", "text": "X", "font": "6x10",
                                                              "animation": "fade", "hold": 2})])
    ctx = Context()
    scene.tick(0, ctx, (16, 16))
    scene.tick(0.12, ctx, (16, 16))  # fading in: no dark pixels on the blue background
    assert scene._layer.convert("RGB").getchannel("B").getextrema()[0] >= 0x80


def test_templates_valid_in_both_languages(app):
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("textfx/")}
            assert len(tpls) == 7
            for tpl in tpls.values():
                app.scenes.parse_dict(tpl)
    assert app.templates_for((64, 32), "de")["textfx/typewriter"]["children"][0]["text"] == "Willkommen"


def test_finished_text_is_not_redrawn_every_frame(app):
    scene = Scene(children=[from_dict({"type": "animated_text", "text": "Hi", "animation": "decode",
                                       "hold": 0, "font": "6x10"})])
    redraws = sum(scene.tick(f / 25, Context(), (64, 32)) for f in range(250))  # 10 s, the intro takes 0.4 s
    assert redraws < 30  # was 250
