import itertools
import json
import time

from dotstage.nodes import REGISTRY, Context, Group, Node, Scene, bind, from_dict, register
from dotstage.nodes.groups import Clock

SCENE = {
    "type": "scene",
    "name": "demo",
    "background": "#000000",
    "children": [
        {"type": "rect", "x": 1, "y": 1, "w": 2, "h": 2, "fill": "#ff0000", "outline": None},
        {"type": "group", "x": -2, "y": 4, "w": 4, "h": 2, "children": [
            {"type": "rect", "w": 4, "h": 2, "fill": "#00ff00", "outline": None},
        ]},
        {"type": "label", "text": "{weather.temp:.0f}C", "y": 20, "w": 20, "h": 8, "border": "#fff"},
        {"type": "scrolling_text", "text": "hi", "y": 30, "h": 8},
        {"type": "clock"},
    ],
}


def render(scene, now=0.0, ctx=None, size=(16, 16)):
    scene.tick(now, ctx or Context(), size)
    return scene._layer.convert("RGB")


def test_roundtrip_is_lossless():
    scene = from_dict(SCENE)
    dumped = json.loads(scene.model_dump_json())
    assert from_dict(dumped).model_dump() == scene.model_dump()
    assert dumped["children"][1]["children"][0]["fill"] == "#00ff00"  # subclass fields kept


def test_render_pixels_and_negative_offsets():
    img = render(from_dict(SCENE))
    assert img.getpixel((1, 1)) == (255, 0, 0)
    assert img.getpixel((0, 0)) == (0, 0, 0)
    assert img.getpixel((0, 4)) == (0, 255, 0)  # group at x=-2 is clipped, not shifted


def test_update_frequency():
    calls = []

    if "counter" not in REGISTRY:
        @register("counter")
        class Counter(Node):
            def update(self, now, ctx):
                calls.append(now)

    scene = Scene(children=[from_dict({"type": "counter", "update_hz": 1})])
    for frame in range(180):  # 3 s at 60 fps
        scene.tick(frame / 60, Context(), (8, 8))
    assert len(calls) == 3


def test_static_scene_renders_once_and_redraws_on_change():
    scene = from_dict({"type": "scene", "children": [{"type": "rect"}]})
    ctx = Context()
    assert scene.tick(0, ctx, (8, 8))
    assert not scene.tick(0.1, ctx, (8, 8))
    scene.children[0].fill = "#ff0000"
    assert scene.tick(0.2, ctx, (8, 8))


def test_render_hz_throttles_redraws():
    group = Group(render_hz=2, children=[from_dict({"type": "scrolling_text", "speed": 100})])
    ctx = Context()
    renders = sum(group.tick(f / 60, ctx, (32, 8)) for f in range(60))
    assert 2 <= renders <= 3


def test_bind():
    data = {"weather.temp": 21.46, "name": "x"}
    assert bind("{weather.temp:.1f}°C {name} {missing}", data) == "21.5°C x --"
    assert bind("{gone} {gone:.1f} {gone:m:ss}", {"gone": None}) == "-- -- --"  # not "None"
    assert bind("{name:.2f}", data) == "x"  # bad format spec falls back to str()


def test_clock_shows_time():
    clock = Clock(format="%Y", color="#ff0000")
    scene = Scene(children=[clock])
    render(scene, size=(32, 16))
    img = render(scene, now=0.1, size=(32, 16))  # text set by update lands one frame later
    assert clock._parts[0].text.isdigit()
    assert (255, 0, 0) in {c for _, c in img.getcolors()}


def test_scaled_gradient_text_and_decor():
    from PIL import Image as PImage

    from dotstage.i18n import strftime
    from dotstage.nodes.decor import ICONS, scale_mask

    m = PImage.new("L", (2, 2))
    m.putpixel((0, 0), 255)
    m.putpixel((1, 1), 255)
    assert scale_mask(m, 2).size == (4, 4) and scale_mask(m, 3).size == (6, 6)
    scene = Scene(children=[
        from_dict({"type": "gradient", "colors": ["#ff0000", "#0000ff"]}),
        from_dict({"type": "text", "text": "8", "scale": 2, "color": "#00ff00", "color2": "#ffff00", "y": 2}),
        from_dict({"type": "icon", "icon": "bell", "x": 20, "color": "#ffffff"}),
        from_dict({"type": "progress", "value": "{v}", "max": 10, "x": 30, "w": 10, "h": 1, "color": "#ffffff"}),
    ])
    ctx = Context(data={"v": 5})
    scene.tick(0, ctx, (64, 16))
    img = scene._layer.convert("RGB")
    assert img.getpixel((0, 15))[2] > img.getpixel((0, 0))[2]  # gradient goes red -> blue
    assert img.getpixel((34, 0)) == (255, 255, 255) and img.getpixel((36, 0)) != (255, 255, 255)
    assert "bell" in ICONS and (255, 255, 255) in {c for _, c in img.crop((20, 0, 28, 8)).getcolors()}
    assert scene.children[1].bounds(ctx, (64, 16))[3] > ctx.font("").getbbox("Ag")[3]  # scaled
    t = time.struct_time((2026, 12, 4, 10, 0, 0, 4, 338, 0))
    assert strftime("%A %d. %B", "de", t) == "Freitag 04. Dezember"


def test_graph_from_list_and_history():
    scene = Scene(children=[
        from_dict({"type": "graph", "key": "x._list", "field": "t", "h": 8, "style": "bars", "color": "#ff0000"}),
        from_dict({"type": "graph", "value": "{v}", "every": 1, "y": 10, "h": 6, "style": "area", "color": "#00ff00"}),
    ])
    ctx = Context(data={"x._list": [{"t": 1}, {"t": 5}, {"t": "bad"}, {"t": 3}], "v": 1})
    for i in range(4):
        ctx.data["v"] = i * 2
        scene.tick(i * 1.0, ctx, (32, 16))
    bars, hist = scene.children
    assert bars._series == (1.0, 5.0, 3.0) and hist._series == (0.0, 2.0, 4.0, 6.0)
    img = scene._layer.convert("RGB")
    assert img.getpixel((15, 0)) == (255, 0, 0)  # middle bar is the highest
    assert img.getpixel((0, 0)) == (0, 0, 0)  # first bar is low
    assert (0, 255, 0) in {c for _, c in img.crop((0, 10, 32, 16)).getcolors()}  # line of the history



def test_color_fields_take_placeholders_in_every_element():
    from dotstage.nodes import Context, Scene, from_dict

    ctx = Context(data={"global.accent": "#ff2d78", "w.color": "#00ff00"})
    scene = Scene(children=[
        from_dict({"type": "rect", "x": 0, "y": 0, "w": 4, "h": 4, "fill": "{global.accent}"}),
        from_dict({"type": "rect", "x": 4, "y": 0, "w": 4, "h": 4, "fill": "{w.color}"}),
        from_dict({"type": "rect", "x": 8, "y": 0, "w": 4, "h": 4, "fill": "{global.missing}"}),
        from_dict({"type": "gradient", "y": 8, "h": 4, "colors": ["{global.accent}", "{global.accent}"]}),
    ])
    scene.tick(0, ctx, (16, 16))
    img = scene._layer.convert("RGB")
    assert img.getpixel((1, 1)) == (0xFF, 0x2D, 0x78)
    assert img.getpixel((5, 1)) == (0, 255, 0)
    assert img.getpixel((9, 1)) == (255, 0, 255)  # unknown: magenta, so it is easy to spot
    assert img.getpixel((5, 9)) == (0xFF, 0x2D, 0x78)
    assert scene.children[0].fill == "{global.accent}"  # the scene keeps its placeholder
    assert scene.model_dump()["children"][3]["colors"] == ["{global.accent}", "{global.accent}"]

    from dotstage.nodes.base import colors_bound

    with colors_bound(scene.children[0], ctx):  # the web thread dumps the scene mid-draw
        assert scene.children[0].fill == "#ff2d78"
        assert scene.model_dump()["children"][0]["fill"] == "{global.accent}"
        assert '"{global.accent}"' in scene.model_dump_json()


def test_element_condition_hides_and_shows_it():
    scene = Scene(children=[
        from_dict({"type": "rect", "w": 4, "h": 4, "fill": "#ff0000", "when": {"key": "spotify.is_playing"}}),
        from_dict({"type": "group", "x": 10, "w": 4, "h": 4, "when": {"key": "n", "op": ">", "value": "2"},
                   "children": [{"type": "rect", "w": 4, "h": 4, "fill": "#00ff00"}]}),
    ])
    ctx = Context(data={"spotify.is_playing": False, "n": 1})
    scene.tick(0, ctx, (16, 8))
    assert scene._layer.getpixel((1, 1))[:3] == scene._layer.getpixel((11, 1))[:3] == (0, 0, 0)  # neither holds
    ctx.data.update({"spotify.is_playing": True, "n": 3})
    assert scene.tick(0.1, ctx, (16, 8))  # a flipped condition redraws without anything else changing
    assert scene._layer.getpixel((1, 1))[:3] == (255, 0, 0) and scene._layer.getpixel((11, 1))[:3] == (0, 255, 0)
    ctx.data["spotify.is_playing"] = ""
    scene.tick(0.2, ctx, (16, 8))
    assert scene._layer.getpixel((1, 1))[:3] == (0, 0, 0) and scene._layer.getpixel((11, 1))[:3] == (0, 255, 0)
    assert scene.model_dump()["children"][0]["when"]["key"] == "spotify.is_playing"
    assert from_dict({"type": "rect", "when": {"key": "", "op": "set"}}).when is None  # empty = no condition


def test_empty_color():
    scene = Scene(children=[from_dict({"type": "data_list", "key": "x._list", "empty_color": "#ff0000"})])
    assert (255, 0, 0) in {c for _, c in render(scene, size=(64, 32)).getcolors()}


def test_sizes_are_bounded():
    """A scene from an import with a huge circle or layer would stall the render loop or fill the RAM."""
    import pytest
    from pydantic import ValidationError

    for node in ({"type": "circle", "r": 1_000_000}, {"type": "rect", "w": 10, "radius": 99_999},
                 {"type": "group", "w": 30_000, "h": 30_000}, {"type": "line", "width": 50_000}):
        with pytest.raises(ValidationError):
            from_dict(node)
    assert from_dict({"type": "circle", "r": 4096}).r == 4096


def test_values_that_only_look_running_stay_as_they_are():
    from dotstage.nodes.base import Condition, live

    odd = {"rate": "1.5", "at": "2026-12-11"}  # an API's own object, published as a data value
    assert live(odd) is odd
    assert Condition(key="k", op="==", value="x").check({"k": odd}) is False  # playlist keeps rotating
    assert bind("{k}", {"k": odd}).startswith("{")


def test_a_broken_element_does_not_freeze_the_scene():
    from dotstage.nodes.base import Widget

    class Broken(Node):
        def tick(self, now, ctx, size):
            raise RuntimeError("bad data value")

    class BrokenWidget(Widget):
        def build(self, ctx, size):
            raise RuntimeError("bad data value")

    scene = Scene(children=[Broken(), BrokenWidget(), from_dict({"type": "text", "text": "A", "color": "#0f0"})])
    for i in range(3):
        scene.tick(i, Context(), (16, 16))  # raised before: the engine showed the same frame forever
    assert scene._layer.getbbox() is not None  # the healthy text is drawn


def test_updates_keep_their_rate_when_frames_come_late():
    import random

    calls = []

    class Tick(Node):
        update_hz: float = 1

        def update(self, now, ctx):
            calls.append(now)

    node, rnd = Tick(), random.Random(1)
    for f in range(25 * 600):  # 10 minutes at 25 fps, each frame up to 30 ms late
        node.tick(f / 25 + rnd.random() * 0.03, Context(), (8, 8))
    assert len(calls) >= 600  # was ~590: every late frame pushed all following updates back


def _rotating(times, size=(32, 16), **fields):
    from dotstage.nodes.groups import RotatingText
    node = RotatingText(**fields)
    ctx = Context(data={"v": 7})
    out = []
    for t in times:
        node.tick(t, ctx, size)
        node.tick(t, ctx, size)  # parts follow update() one tick later
        cur, nxt = node._parts
        out.append([(p.text, p.x, p.y, p._alpha) for p in (cur, nxt) if p.visible])
    return node, out


def test_rotating_text_switches_with_animation():
    node, (start, mid, after) = _rotating([0, 3.2, 3.5], texts=["a", "{v}"], interval=3, switch_time=0.4)
    assert node.layer_size((32, 16))[1] == Context().font("").getbbox("Ag")[3] < 16  # one line of the default font, not the parent's height
    assert start == [("a", 13, 0, 100)]  # centered
    (_, _, y1, _), (text2, _, y2, _) = mid
    assert text2 == "{v}" and y1 < 0 < y2  # slides up: old one leaves at the top, new one comes from below
    assert after == [("{v}", 13, 0, 100)]
    _, (start, mid) = _rotating([0, 3.2], texts=["a", "b"], animation="fade")
    assert start == [("a", 13, 0, 100)] and 0 < mid[0][3] < 100 and mid[1][1:3] == (13, 0)


def test_rotating_text_scrolls_long_texts():
    long = "a long text that does not fit"
    _, frames = _rotating([0, 0.9, 2, 30], texts=[long, "b"], speed=10)
    assert frames[0][0][1] == frames[1][0][1] == 0  # rests at its start first
    assert frames[2][0][1] == -10  # then scrolls
    assert frames[3] == [("b", 13, 0, 100)]  # and the next one comes only after its end
    _, frames = _rotating([0, 1], texts=["a"], scroll="always", speed=10)
    assert frames[0][0][1] == 32 and frames[1][0][1] == 22  # comes in on the right
    _, frames = _rotating([0, 100], texts=["a"])
    assert frames[1] == [("a", 13, 0, 100)]  # a single text that fits just stays


def test_a_color_that_changes_alone_is_redrawn():
    ctx = Context(data={"global.accent": "#ff0000"})
    scene = Scene(children=[
        from_dict({"type": "rect", "w": 4, "h": 4, "fill": "{global.accent}"}),
        from_dict({"type": "label", "x": 4, "w": 4, "h": 4, "text": "", "background": "{global.accent}"}),
        from_dict({"type": "rect", "x": 8, "w": 4, "h": 4, "fill": "#ffffff",
                   "filters": [{"type": "tint", "color": "{global.accent}"}]}),
    ])

    def colors(now):
        img = render(scene, now, ctx)
        return [img.getpixel((x, 1)) for x in (1, 5, 9)]

    assert colors(0) == [(255, 0, 0)] * 3
    assert not scene.tick(0.5, ctx, (16, 16))  # nothing changed: nothing drawn
    ctx.data["global.accent"] = "#0000ff"
    assert colors(1) == [(0, 0, 255)] * 3
    assert scene.children[2].filters[0].color == "{global.accent}"


def test_graph_shows_the_latest_of_a_history_and_takes_any_color():
    from dotstage.nodes.charts import Graph

    ctx = Context(data={"history._temp": list(range(10)), "x._hours": list(range(10))})
    for key, want in (("history._temp", (7, 8, 9)), ("x._hours", (0, 1, 2))):
        graph = Graph(key=key, points=3, h=8, color="#0f0")
        img = render(Scene(children=[graph]), ctx=ctx)
        assert graph._series == want
        assert not [c for _, c in img.getcolors() if c[0]]  # green only, no magenta


def test_a_broken_background_or_draw_is_logged_once(caplog):
    @register("test_bad_draw")
    class BadDraw(Node):
        update_hz: float = 10

        def update(self, now, ctx):
            self.mark_dirty()

        def draw(self, img, draw, ctx):
            raise RuntimeError("boom")

    scene = Scene(background="nonsense", children=[BadDraw()])
    img = render(scene)
    assert img.getpixel((0, 0)) == (255, 0, 255)  # visible mistake instead of a frozen matrix
    for i in range(1, 9):
        scene.tick(i / 4, Context(), (16, 16))
    assert len([r for r in caplog.records if "draw failed" in r.message]) == 1


def test_a_short_text_that_always_scrolls_never_jumps_away():
    node = from_dict({"type": "scrolling_text", "text": "i", "always": True, "gap": 2, "speed": 10})
    ctx = Context()
    node.tick(0, ctx, (64, 8))
    seen = []
    for i in range(1, 200):
        node.update(node._start + i / 10, ctx)
        seen.append({p.x for p in node._parts})
    for a, b in itertools.pairwise(seen):
        assert all({x, x - 1, x - 2} & b or x < -60 for x in a)  # each copy moves on or is out


def test_enlarging_keeps_diagonals_round():
    from PIL import Image

    from dotstage.nodes.decor import scale_mask

    def rows(k: int) -> list[str]:
        m = Image.new("L", (3, 3))
        m.putdata([255 if ch == "#" else 0 for ch in "#...#...#"])  # a diagonal line
        out = scale_mask(m, k)
        data = out.tobytes()
        return ["".join("#" if v else "." for v in data[y * out.width:(y + 1) * out.width]) for y in range(out.height)]

    assert rows(2) == ["##....", "###...", ".###..", "..###.", "...###", "....##"]
    assert rows(3) == ["###......", "###......", "####.....", "..####...", "...###...", "...####..",
                       ".....####", "......###", "......###"]


def test_text_partly_outside_is_painted_like_in_the_middle():
    from PIL import Image

    from dotstage.nodes.decor import paint

    mask = Image.new("L", (6, 6), 255)
    whole = Image.new("RGBA", (12, 12))
    paint(whole, mask, 3, 3, "#ff0000", "#0000ff")
    part = Image.new("RGBA", (4, 4))
    paint(part, mask, -2, -2, "#ff0000", "#0000ff")
    assert part.tobytes() == whole.crop((5, 5, 9, 9)).tobytes()
    paint(part, mask, 50, 0, "#ff0000")  # fully outside: nothing


def test_hidden_elements_do_not_redraw_the_scene():
    scroll = {"type": "scrolling_text", "text": "long text " * 9, "color": "#ff0000"}
    for hidden in ({"visible": False}, {"when": {"key": "on", "op": "set"}}):
        scene = Scene(children=[from_dict({**scroll, **hidden})])
        ctx = Context(data={})
        assert scene.tick(0, ctx, (64, 32))
        assert not any(scene.tick(i / 20, ctx, (64, 32)) for i in range(1, 40))
        if "when" in hidden:
            ctx.data["on"] = 1
        else:
            scene.children[0].visible = True
        scene.tick(3, ctx, (64, 32))
        assert scene.tick(4, ctx, (64, 32)) and scene._layer.convert("RGB").getbbox()
        if "when" in hidden:
            ctx.data.clear()
        else:
            scene.children[0].visible = False
        assert scene.tick(5, ctx, (64, 32)) and not scene._layer.convert("RGB").getbbox()  # gone at once
