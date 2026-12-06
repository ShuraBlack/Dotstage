import asyncio
import io

import pytest
from PIL import Image

from pyxel.assets import AssetManager
from pyxel.nodes import Context, Scene, from_dict
from pyxel.services import SERVICE_TYPES, Service, ServiceManager, pick, register_service
from pyxel.services import service_from_dict as svc

# 2-glyph BDF font: "A" is a full 3x5 block, so rendered text is easy to check
BDF = """STARTFONT 2.1
FONT -test-tiny-medium-r-normal--5-50-75-75-c-40-iso8859-1
SIZE 5 75 75
FONTBOUNDINGBOX 3 5 0 0
STARTPROPERTIES 2
FONT_ASCENT 5
FONT_DESCENT 0
ENDPROPERTIES
CHARS 2
STARTCHAR space
ENCODING 32
SWIDTH 500 0
DWIDTH 4 0
BBX 3 5 0 0
BITMAP
00
00
00
00
00
ENDCHAR
STARTCHAR A
ENCODING 65
SWIDTH 500 0
DWIDTH 4 0
BBX 3 5 0 0
BITMAP
E0
E0
E0
E0
E0
ENDCHAR
ENDFONT
"""


def png(size=(4, 4), color=(255, 0, 0, 255), fmt="PNG", frames=1):
    buf = io.BytesIO()
    # distinct frames: Pillow merges identical consecutive GIF frames
    imgs = [Image.new("RGBA", size, (color[0], i * 40, 0, 255)) for i in range(frames)]
    imgs[0].save(buf, fmt, save_all=frames > 1, append_images=imgs[1:], duration=100)
    return buf.getvalue()


def test_bdf_font_renders(tmp_path):
    assets = AssetManager(tmp_path)
    assets.save("fonts", "tiny.bdf", BDF.encode())
    ctx = Context(assets=assets)
    scene = Scene(children=[from_dict({"type": "text", "text": "A", "font": "tiny", "color": "#0f0"})])
    scene.tick(0, ctx, (8, 8))
    img = scene._layer.convert("RGB")
    assert img.getpixel((0, 0)) == (0, 255, 0)
    assert img.getpixel((2, 4)) == (0, 255, 0)
    assert img.getpixel((3, 0)) == (0, 0, 0)


def test_unknown_font_falls_back(tmp_path):
    assert AssetManager(tmp_path).font("nope:12") is not None


@pytest.mark.parametrize("name", ["../x.png", "a/b.png", ".hidden.png", "x.exe", "x.png/"])
def test_asset_names_are_validated(tmp_path, name):
    with pytest.raises(ValueError):
        AssetManager(tmp_path).save("images", name, png())


def test_fake_image_rejected(tmp_path):
    with pytest.raises(Exception):  # noqa: B017 - Pillow raises various types
        AssetManager(tmp_path).save("images", "x.png", b"not an image")


def test_images_and_gif_frames(tmp_path):
    assets = AssetManager(tmp_path)
    assets.save("images", "dot.png", png())
    assets.save("images", "anim.gif", png(fmt="GIF", frames=3))
    assert assets.files("images") == ["anim.gif", "dot.png"]
    assert len(assets.frames("anim")) == 3
    scene = Scene(children=[from_dict({"type": "image", "asset": "dot", "x": 1, "y": 1})])
    scene.tick(0, Context(assets=assets), (8, 8))
    assert scene._layer.getpixel((1, 1)) == (255, 0, 0, 255)
    assets.delete("images", "dot.png")
    assert assets.image("dot") is None  # cache was cleared


def test_pick():
    data = {"a": {"b": [{"c": 1}]}}
    assert pick(data, "a.b.0.c") == 1
    assert pick(data, "a.x") is None
    assert pick(data, "a.b.5") is None


if "fake" not in SERVICE_TYPES:

    @register_service("fake")
    class FakeService(Service):
        fail: bool = False

        async def fetch(self):
            if self.fail:
                raise RuntimeError("boom")
            return {"value": 42}


def test_service_manager(tmp_path):
    async def run():
        data = {}
        mgr = ServiceManager(tmp_path, data)
        mgr.put(svc({"type": "fake", "id": "f"}))
        mgr.put(svc({"type": "fake", "id": "bad", "fail": True}))
        await asyncio.sleep(0.05)
        assert data["f.value"] == 42 and data["f._error"] == ""
        assert data["bad._error"] == "boom"
        await mgr.pause()
        data.clear()
        mgr.put(svc({"type": "fake", "id": "g"}))
        await asyncio.sleep(0.05)
        assert not data and not mgr._tasks  # paused: nothing fetches
        mgr.resume()
        await asyncio.sleep(0.05)
        assert data["f.value"] == data["g.value"] == 42  # fresh data right away
        await mgr.stop()
        assert set(ServiceManager(tmp_path, {}).services) == {"f", "bad", "g"}  # persisted
        mgr.delete("f")
        assert "f.value" not in data

        data["g.old"] = "stale"  # e.g. a value from an option that was switched off since
        await mgr._fetch_once(mgr.services["g"])
        assert "g.old" not in data and data["g.value"] == 42 and "g._updated" in data

    asyncio.run(run())


def test_get_json_verify_switch(monkeypatch):
    from pyxel.services import base

    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(req, timeout, context=None):
        seen.append(context)
        return Resp(b'{"ok": 1}')

    monkeypatch.setattr(base.urllib.request, "urlopen", fake_urlopen)
    assert asyncio.run(base.get_json("https://pve:8006/x")) == {"ok": 1}
    asyncio.run(base.get_json("https://pve:8006/x", verify=False))
    assert seen == [None, base._UNVERIFIED]  # default context checks certificates
    assert base._UNVERIFIED.verify_mode.name == "CERT_NONE"


def test_testdata_stands_in_for_a_service(tmp_path):
    async def run():
        data = {}
        mgr = ServiceManager(tmp_path, data)
        mgr.put(svc({"type": "fake", "id": "real"}))
        await asyncio.sleep(0.05)
        data["real.other"] = "kept"
        mgr.put(svc({"type": "testdata", "id": "t", "replaces": "real",
                     "values": {"value": "-12", "on": "true", "rows": '[{"a": 1}]', "name": "Berlin"}}))
        await asyncio.sleep(0.05)
        assert data["real.value"] == -12 and data["real.on"] is True and data["real.rows"] == [{"a": 1}]
        assert data["real.name"] == "Berlin" and data["real.other"] == "kept"  # unset values stay
        assert not any(k.startswith("t.") for k in data)
        await mgr._fetch_once(mgr.services["real"])
        assert data["real.value"] == -12  # the real service pauses meanwhile
        mgr.delete("t")
        await asyncio.sleep(0.05)
        assert data["real.value"] == 42 and "real.name" not in data  # real values back right away
        await mgr.stop()

    asyncio.run(run())
