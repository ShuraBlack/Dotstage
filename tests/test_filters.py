import pytest
from PIL import Image

from dotstage.nodes import Context, Scene, from_dict
from dotstage.nodes.filters import DEFAULTS, Filter, apply_filters


def render(children, size=(16, 8), background="#204080"):
    scene = Scene(background=background, children=[from_dict(c) for c in children])
    scene.tick(0, Context(), size)
    return scene._layer.convert("RGB")


def test_threshold_makes_dark_pixels_transparent():
    img = Image.new("RGBA", (2, 1))
    img.putpixel((0, 0), (40, 40, 40, 255))
    img.putpixel((1, 0), (200, 200, 200, 255))
    out = apply_filters(img, [Filter(type="threshold", amount=64)])
    assert out.getpixel((0, 0))[3] == 0 and out.getpixel((1, 0))[3] == 255


def test_color_key_with_tolerance():
    img = Image.new("RGBA", (3, 1))
    for x, c in enumerate(((0, 255, 0), (20, 240, 10), (255, 0, 0))):
        img.putpixel((x, 0), (*c, 255))
    out = apply_filters(img, [Filter(type="color_key", amount=30, color="#00ff00")])
    assert [out.getpixel((x, 0))[3] for x in range(3)] == [0, 0, 255]


@pytest.mark.parametrize("typ", list(DEFAULTS))
def test_every_filter_keeps_size_and_mode(typ):
    img = Image.new("RGBA", (12, 6))
    img.paste((255, 120, 0, 255), (3, 2, 8, 4))
    out = apply_filters(img, [Filter(type=typ)])
    assert out.size == (12, 6) and out.mode == "RGBA"


def test_filter_on_an_element_leaves_siblings_alone():
    rect = {"type": "rect", "x": 0, "y": 0, "w": 4, "h": 4, "fill": "#ff0000"}
    img = render([rect, {**rect, "x": 8, "filters": [{"type": "invert"}]}])
    assert img.getpixel((1, 1)) == (255, 0, 0)  # untouched
    assert img.getpixel((9, 1)) == (0, 255, 255)  # inverted
    assert img.getpixel((14, 6)) == (0x20, 0x40, 0x80)  # background stays: the filter saw only the rect


def test_threshold_on_an_element_shows_the_background_through():
    img = render([{"type": "rect", "x": 0, "y": 0, "w": 16, "h": 8, "fill": "#101010",
                   "filters": [{"type": "threshold", "amount": 64}]}])
    assert img.getpixel((5, 5)) == (0x20, 0x40, 0x80)


def test_group_filters_its_whole_layer():
    img = render([{"type": "group", "filters": [{"type": "saturation", "amount": 0}], "children": [
        {"type": "rect", "x": 0, "y": 0, "w": 4, "h": 4, "fill": "#ff0000"}]}])
    r, g, b = img.getpixel((1, 1))
    assert r == g == b  # gray


def test_amounts_are_clamped():
    img = Image.new("RGBA", (8, 8), (255, 255, 255, 255))
    apply_filters(img, [Filter(type="blur", amount=10_000), Filter(type="pixelate", amount=-5)])
    with pytest.raises(ValueError):
        Filter(type="sharpen")
