import pytest

from dotstage.nodes import Context, Scene, from_dict
from dotstage.nodes.motion import DEFAULTS, Motion, offset

BG = (0, 0, 0)
RED = (255, 0, 0)


def scene_with(node, size=(16, 8)):
    scene = Scene(children=[from_dict(node)])
    return scene, size


def frame(scene, t, size):
    scene.tick(t, Context(), size)
    return scene._layer.convert("RGB")


def rect(**kw):
    return {"type": "rect", "x": 4, "y": 2, "w": 2, "h": 2, "fill": "#ff0000", "outline": None, **kw}


@pytest.mark.parametrize("typ", list(DEFAULTS))
def test_every_motion_starts_sane(typ):
    dx, dy, opacity = offset([Motion(type=typ)], 0.3, (64, 32))
    assert abs(dx) <= 64 and abs(dy) <= 32 and 0 <= opacity <= 100


def test_bob_moves_up_and_down_and_returns():
    m = [Motion(type="bob", amount=2, speed=1)]
    assert offset(m, 0, (16, 8)) == (0, 0, 100)
    assert offset(m, 0.25, (16, 8)) == (0, 2, 100)
    assert offset(m, 0.75, (16, 8)) == (0, -2, 100)


def test_slide_in_starts_off_screen_and_lands():
    m = [Motion(type="slide_in", edge="right", speed=2)]  # half a second
    assert offset(m, 0, (64, 32))[0] == 64
    assert offset(m, 0.5, (64, 32)) == (0, 0, 100)
    assert offset(m, 5, (64, 32)) == (0, 0, 100)


def test_blink_and_pulse_fade():
    assert offset([Motion(type="blink")], 0.75, (8, 8))[2] == 0
    assert offset([Motion(type="pulse", amount=100)], 0.5, (8, 8))[2] == 0
    assert offset([Motion(type="pulse", amount=50)], 0.5, (8, 8))[2] == 50


def test_moving_element_is_drawn_at_its_offset():
    scene, size = scene_with(rect(motion=[{"type": "sway", "amount": 3}]))
    assert frame(scene, 100, size).getpixel((4, 2)) == RED  # t = 0 at the first tick
    img = frame(scene, 100.25, size)
    assert img.getpixel((7, 2)) == RED and img.getpixel((4, 2)) == BG


def test_time_starts_when_the_scene_appears():
    scene, size = scene_with(rect(motion=[{"type": "sway", "amount": 3}]))
    frame(scene, 100.25, size)
    scene.reset()
    assert frame(scene, 500, size).getpixel((4, 2)) == RED


def test_element_partly_off_screen_and_invisible():
    scene, size = scene_with(rect(x=0, motion=[{"type": "slide_in", "amount": 1, "speed": 0.01}]))
    assert frame(scene, 0, size).getpixel((0, 2)) == RED  # 1 px left: the right column remains
    scene, size = scene_with(rect(motion=[{"type": "blink"}]))
    frame(scene, 0, size)
    assert frame(scene, 0.75, size).getpixel((4, 2)) == BG


def test_moving_group_and_filters_together():
    group = {"type": "group", "x": 2, "y": 0, "w": 8, "h": 8, "motion": [{"type": "bounce", "amount": 2}],
             "children": [rect(x=0, filters=[{"type": "invert"}])]}
    scene, size = scene_with(group)
    assert frame(scene, 0, size).getpixel((2, 2)) == (0, 255, 255)
    img = frame(scene, 0.5, size)  # top of the hop: 2 px up
    assert img.getpixel((2, 0)) == (0, 255, 255) and img.getpixel((2, 3)) == BG


def test_no_redraw_while_the_offset_stays():
    scene, size = scene_with(rect(motion=[{"type": "slide_in", "speed": 10}]))
    frame(scene, 0, size)
    frame(scene, 1, size)  # landed
    assert scene.tick(2, Context(), size) is False


def test_ring_shakes_then_pauses():
    ring = [Motion(type="ring", amount=2)]
    shake = {offset(ring, t / 100, (64, 32))[0] for t in range(40)}
    assert min(shake) < 0 < max(shake)  # left and right while it rings
    assert {offset(ring, t / 100, (64, 32)) for t in range(40, 100)} == {(0, 0, 100)}  # then still
    assert offset(ring, 1.1, (64, 32)) == offset(ring, 0.1, (64, 32))  # and again every cycle
