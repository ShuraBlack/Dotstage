import asyncio
import io

import pytest
from PIL import Image

from dotstage import mods
from dotstage.app import App
from dotstage.mods_builtin import widgets
from dotstage.nodes import Context, Scene, from_dict
from dotstage.services import SERVICE_TYPES
from dotstage.util import shrink

RED_X = (0xFF, 0x30, 0x30)


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = App(tmp_path_factory.mktemp("data"), backend="preview")
    assert app.mods.mods["widgets"].loaded, app.mods.mods["widgets"].error
    return app


def render(nodes, ctx, size=(64, 32), times=(0,)):
    scene = Scene(children=[from_dict(n) for n in nodes])
    for t in times:
        scene.tick(t, ctx, size)
    return scene, scene._layer.convert("RGB")


def test_qr_fits_or_shows_a_marker(app):
    wifi = "WIFI:T:WPA;S:Guest;P:welcome123;;"
    assert widgets.qr_mask(wifi, 1).size == (31, 31)  # version 3 + 1 module border: fits 64x32
    assert widgets.qr_mask("x" * 3000, 0) is None  # beyond version 40
    _, img = render([{"type": "qr_code", "text": wifi, "w": 32, "h": 32}], Context())
    colors = {c for _, c in img.getcolors()}
    assert (255, 255, 255) in colors and (0, 0, 0) in colors and RED_X not in colors
    assert img.getpixel((0, 0)) == (255, 255, 255)  # quiet zone
    _, img = render([{"type": "qr_code", "text": "{t}", "w": 32, "h": 32}], Context(data={"t": "x" * 120}))
    assert img.getpixel((16, 16)) == RED_X and (255, 255, 255) not in {c for _, c in img.getcolors()}


def test_gauge_angles_and_threshold_colors(app):
    assert widgets.gauge_angle(0, -135, 135) == -135
    assert widgets.gauge_angle(0.5, -135, 135) == 0
    assert widgets.gauge_angle(1, 90, -90) == -90  # counter-clockwise works too
    th, cs = [60, 85], ["#ffff00", "#ff0000"]
    assert [widgets.threshold_color(v, "#00ff00", th, cs) for v in (10, 60, 84, 85, 99)] == \
        ["#00ff00", "#ffff00", "#ffff00", "#ff0000", "#ff0000"]
    node = {"type": "gauge", "value": "{v}", "min": 0, "max": 100, "w": 32, "h": 32, "color": "#00ff00",
            "track": "#202020", "thresholds": th, "colors": cs, "text": "{v}"}
    _, img = render([node], Context(data={"v": 90}))
    assert img.getpixel((16, 1)) == (255, 0, 0)  # top of the ring (50 %) is lit in the 85+ color
    assert (255, 255, 255) in {c for _, c in img.getcolors()}  # centered text
    _, img = render([node], Context(data={"v": 10}))
    assert img.getpixel((16, 1)) == (0x20, 0x20, 0x20)  # only the track up there
    assert (0, 255, 0) in {c for _, c in img.getcolors()}


def test_odometer_rolls_changed_digits(app):
    assert widgets.roll("19", "57", 0.5) == [("1", "5", 0.5), ("9", "7", 0.5)]
    assert widgets.roll("42", "43", 0.2) == [("4", "4", 1.0), ("2", "3", 0.2)]
    assert widgets.roll("9", "10", 0.3) == [(" ", "1", 0.3), ("9", "0", 0.3)]  # right-aligned
    ctx = Context(data={"v": 19})
    scene, first = render([{"type": "odometer", "text": "{v}", "font": "6x10"}], ctx)
    node = scene.children[0]
    ctx.data["v"] = 57
    scene.tick(1.0, ctx, (64, 32))
    scene.tick(1.25, ctx, (64, 32))
    assert (node._from, node._to, node._p) == ("19", "57", 0.5)
    mid = scene._layer.convert("RGB").copy()
    scene.tick(1.6, ctx, (64, 32))
    assert node._p == 1.0
    _, plain = render([{"type": "text", "text": "57", "font": "6x10"}], Context())
    assert scene._layer.convert("RGB").tobytes() == plain.tobytes()  # settles on the plain text
    assert mid.tobytes() not in (plain.tobytes(), first.tobytes())


def test_sprite_frames_over_time(app):
    assert [widgets.frame_at(k / 8, 4, 8, "loop") for k in range(6)] == [0, 1, 2, 3, 0, 1]
    assert [widgets.frame_at(k / 8, 4, 8, "ping-pong") for k in range(8)] == [0, 1, 2, 3, 2, 1, 0, 1]
    assert widgets.frame_at(5, 1, 8, "loop") == 0
    sheet = Image.new("RGBA", (24, 16))  # 3 x 2 frames of 8x8, each one solid color
    reds = [40, 80, 120, 160, 200, 240]
    for i, r in enumerate(reds):
        sheet.paste((r, 0, 0, 255), (i % 3 * 8, i // 3 * 8, i % 3 * 8 + 8, i // 3 * 8 + 8))
    app.assets.put_memory("test_sheet", sheet)
    ctx = Context(assets=app.assets)
    scene = Scene(children=[from_dict({"type": "sprite", "asset": "test_sheet", "frame_w": 8, "frame_h": 8,
                                       "frames": 5, "fps": 10})])
    seen = []
    for k in range(7):
        scene.tick(k / 10 + 0.01, ctx, (32, 32))
        seen.append(scene._layer.getpixel((3, 3))[0])
    assert seen == [40, 80, 120, 160, 200, 40, 80]  # frames: limits it to the first five
    assert scene._layer.getpixel((9, 3))[:3] == (0, 0, 0)  # only one frame is drawn


def test_camera_shrinks_and_draws(app, monkeypatch):
    big = Image.new("RGB", (1280, 720), (200, 30, 30))
    buf = io.BytesIO()
    big.save(buf, "JPEG")
    small = shrink(buf.getvalue(), (64, 32))
    assert small.size == (64, 36)  # just covers the matrix, aspect kept
    assert shrink(buf.getvalue(), (2000, 2000)).size == (1280, 720)  # never enlarged

    calls = []

    async def fake_get_bytes(url, headers=None, timeout=10, limit=0):
        calls.append(headers)
        return buf.getvalue()

    monkeypatch.setattr(mods.ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    svc = SERVICE_TYPES["camera_snapshot"](id="cam", url="http://cam.local/snap.jpg", token="abc")
    out = asyncio.run(svc.fetch())
    assert calls[-1] == {"Authorization": "Bearer abc"}
    assert out["image"] == "cam_image" and app.assets.image("cam_image").size == (64, 36)
    svc = SERVICE_TYPES["camera_snapshot"](id="cam", url="http://cam.local/snap.jpg", username="u", password="p")
    asyncio.run(svc.fetch())
    assert calls[-1] == {"Authorization": "Basic dTpw"}
    with pytest.raises(ValueError):
        SERVICE_TYPES["camera_snapshot"](id="cam", url="file:///etc/passwd")

    _, img = render([{"type": "camera", "service": "cam", "w": 32, "h": 16}], Context(assets=app.assets))
    r, g, _ = img.getpixel((10, 8))
    assert r > 150 and g < 80 and img.getpixel((40, 8)) == (0, 0, 0)


def test_templates_valid_in_both_languages(app):
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("widgets/")}
            assert set(tpls) == {"widgets/wifi-guest", "widgets/gauges"}
            for tpl in tpls.values():
                app.scenes.parse_dict(tpl)
    assert app.templates_for((64, 64), "de")["widgets/wifi-guest"]["name"] == "Gäste-WLAN"


def test_odometer_does_not_restart_its_motion_on_a_new_value(app):
    node = from_dict({"type": "odometer", "text": "{n}", "motion": [{"type": "slide_in"}]})
    scene, ctx = Scene(children=[node]), Context(data={"n": 1})
    scene.tick(0, ctx, (64, 32))
    scene.tick(5, ctx, (64, 32))
    ctx.data["n"] = 2
    scene.tick(6, ctx, (64, 32))
    scene.tick(6.1, ctx, (64, 32))
    assert node._shift[:2] == (0, 0) and node._to == "2"
