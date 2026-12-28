import pytest

from dotstage.fit import best_variant, fit

BOTH = {(64, 32): "wide", (64, 64): "square"}


@pytest.mark.parametrize(("panel", "base"), [
    ((64, 32), (64, 32)), ((64, 64), (64, 64)),  # made for it
    ((128, 64), (64, 32)), ((128, 128), (64, 64)), ((192, 64), (64, 32)),  # whole multiples
    ((96, 48), (64, 32)), ((64, 128), (64, 64)), ((128, 32), (64, 32)),  # biggest that fits, centered
    ((32, 16), (64, 32)),  # smaller panel: as before
])
def test_best_variant(panel, base):
    assert best_variant(BOTH, panel) == base


def test_square_only_templates_stay_off_wide_panels():
    assert best_variant({(64, 64): "square"}, (64, 32)) is None


def test_scaled_twice_and_full_width_stays_full():
    tpl = {"type": "scene", "children": [
        {"type": "gradient", "colors": ["#000000", "#ffffff"]},  # spans everything
        {"type": "text", "text": "hi", "x": 32, "y": 2, "align": "center"},
        {"type": "scrolling_text", "text": "long", "x": 0, "y": 10, "w": 64, "h": 8, "speed": 12},
        {"type": "polygon", "x": 5, "y": 3, "points": [[0, 0], [3, 2], [0, 4]]},
        {"type": "group", "x": 4, "y": 20, "w": 20, "h": 10, "children": [{"type": "icon", "icon": "bell", "x": 2}]},
    ]}
    bg, text, scroll, poly, group = fit(tpl, (64, 32), (128, 64))["children"]
    assert (bg.get("x", 0), bg.get("w", 0)) == (0, 0)
    assert (text["x"], text["y"], text["scale"]) == (64, 4, 2)
    assert (scroll["x"], scroll["w"], scroll["h"], scroll["scale"], scroll["speed"]) == (0, 0, 16, 2, 24)
    assert poly["points"] == [[0, 0], [6, 4], [0, 8]]
    assert (group["x"], group["w"], group["children"][0]["x"], group["children"][0]["scale"]) == (8, 40, 4, 2)


def test_centered_when_no_multiple_fits_and_unchanged_on_its_own_size():
    tpl = {"type": "scene", "children": [{"type": "text", "text": "hi", "x": 32, "y": 2}]}
    assert fit(tpl, (64, 32), (128, 32))["children"][0]["x"] == 64  # 32 + (128 - 64) / 2
    assert fit(tpl, (64, 32), (64, 32)) is tpl
    icons = [{"type": "icon", "icon": "lucide:sun"}, {"type": "icon", "icon": "lucide:sun", "size": 20},
             {"type": "icon", "icon": "bell", "size": 20}]
    sun, big, bell = fit({"type": "scene", "children": icons}, (64, 32), (192, 96))["children"]
    assert (sun["size"], sun.get("scale", 1)) == (48, 1)  # grown once, not by size and scale
    assert (big["size"], big["scale"]) == (20, 3) and bell["scale"] == 3  # over 48: enlarged instead
    assert fit({"type": "scene", "children": [{"type": "text", "scale": 3}]}, (64, 32),
               (256, 128))["children"][0]["scale"] == 4  # fonts go up to 4x
