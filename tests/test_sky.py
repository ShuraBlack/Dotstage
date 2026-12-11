"""The sky background: time of day or a fixed color, and the weather particles on top."""

import random
import time

import pytest
from PIL import Image

from dotstage.nodes import Context, Scene, from_dict

KINDS = ("auto", "clear", "rain", "storm", "snow", "fog", "clouds", "leaves", "blossoms")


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
@pytest.mark.parametrize("kind", [k for k in KINDS if k not in ("auto", "clear")])
def test_weather_fills_the_area_and_moves(kind, size):
    assert len(set(frames({"type": "sky", "kind": kind}, size))) > 5


def test_clear_day_stands_still(monkeypatch):
    monkeypatch.setattr("dotstage.nodes.sky.local_hour", lambda: 12.0)
    assert len(frames({"type": "sky", "kind": "clear"}, (64, 32))) == 1  # redrawn only every 30 s


def test_fixed_background_and_time_of_day(monkeypatch):
    monkeypatch.setattr("dotstage.nodes.sky.local_hour", lambda: 12.0)
    layer = Image.new("RGBA", (64, 32))
    sky = from_dict({"type": "sky", "kind": "clear", "background": "#102030"})
    sky.update(0, Context())
    sky.draw(layer, None, Context())
    assert layer.getpixel((5, 5)) == (16, 32, 48, 255) and layer.getpixel((5, 30)) == (16, 32, 48, 255)
    sky.background = ""  # by time of day: a midday gradient
    sky.update(0, Context())
    sky.draw(layer, None, Context())
    assert layer.getpixel((5, 0)) != layer.getpixel((5, 31))
    assert sky._look == ("clear", 1.0, False)


def test_stars_only_on_a_clear_night_sky(monkeypatch):
    monkeypatch.setattr("dotstage.nodes.sky.local_hour", lambda: 23.0)
    sky = from_dict({"type": "sky", "kind": "clear"})
    sky.update(0, Context())
    assert sky._stars()
    assert len(set(frames({"type": "sky", "kind": "clear"}, (64, 32)))) > 5  # they twinkle
    sky.background = "#000000"  # a fixed color has no stars
    sky.update(0, Context())
    assert not sky._stars()
    sky.background, sky.kind = "", "rain"
    sky.update(0, Context())
    assert not sky._stars()


def test_auto_follows_the_service():
    node = from_dict({"type": "sky", "service": "wx"})
    ctx = Context()
    layer = Image.new("RGBA", (64, 32))
    for code, kind in ((None, "clear"), (95, "storm"), (73, "snow"), (61, "rain"), (45, "fog"), (2, "clouds"), (0, "clear")):
        ctx.data["wx.code"] = code
        node.update(1, ctx)
        node.draw(layer, None, ctx)
        assert node._look[0] == kind
    node.kind = "leaves"  # a fixed kind ignores the service
    node.update(2, ctx)
    assert node._look[:2] == ("leaves", 1.0)


def test_storm_flashes():
    node = from_dict({"type": "sky", "kind": "storm", "intensity": 1, "background": "#000000"})
    node.update(0, Context())
    node._rnd = random.Random(1)
    node._setup((64, 32))
    flashes = 0
    for f in range(400):
        node._render((64, 32), f / 20, {})
        flashes += node._flash > 0
    assert flashes > 3  # 20 s: several strikes


def test_old_scenes_with_particles_still_load():
    assert from_dict({"type": "sky", "particles": 24}).intensity == pytest.approx(0.6)
    assert from_dict({"type": "sky", "particles": 0}).intensity == 0.1
    assert from_dict({"type": "sky", "particles": 80, "intensity": 0.3}).intensity == 0.3


def test_sky_is_fast():
    node = from_dict({"type": "sky", "kind": "storm", "intensity": 1})
    layer = Image.new("RGBA", (64, 64))
    ctx = Context()
    start = time.perf_counter()
    for f in range(50):
        node.update(f / 25, ctx)
        node.draw(layer, None, ctx)
    assert (time.perf_counter() - start) / 50 < 0.01  # well under 1 ms here; generous for slow CI
