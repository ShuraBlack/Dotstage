import asyncio
import io
import json
import socket
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from pydantic import Field

from dotstage.assets import AssetManager
from dotstage.nodes import Context, Scene, from_dict
from dotstage.services import SERVICE_TYPES, Service, ServiceManager, pick, register_service
from dotstage.services import service_from_dict as svc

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


def test_missing_image_warns_only_for_files(tmp_path, caplog):
    assets = AssetManager(tmp_path)
    for name in ("", "spotify_cover", "picture_of_day_image", "logo"):
        assert assets.image(name) is None
    assert [r.getMessage() for r in caplog.records] == ["image 'logo' not found"]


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
    from dotstage.services import base

    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def opener(name):
        def open(req, timeout):
            seen.append(name)
            return Resp(b'{"ok": 1}')
        return SimpleNamespace(open=open)

    monkeypatch.setattr(base, "_OPENERS", {True: opener("checked"), False: opener("unchecked")})
    assert asyncio.run(base.get_json("https://pve:8006/x")) == {"ok": 1}
    asyncio.run(base.get_json("https://pve:8006/x", verify=False))
    assert seen == ["checked", "unchecked"]
    assert base._UNVERIFIED.verify_mode.name == "CERT_NONE"


def test_get_refuses_other_schemes_and_keeps_credentials_home():
    from dotstage.services import base

    with pytest.raises(ValueError, match="not an http"):
        asyncio.run(base.get_bytes("file:///etc/passwd"))

    def redirect(old, new):
        req = urllib.request.Request(old, headers={"Authorization": "Bearer x", "User-Agent": "D"})
        return base._KeepCredentialsHome().redirect_request(req, None, 302, "Found", {}, new).headers

    assert redirect("https://api.x/a", "https://api.x/b") == {"Authorization": "Bearer x", "User-agent": "D"}
    assert redirect("https://api.x/a", "https://cdn.y/b") == {"User-agent": "D"}  # another host
    assert redirect("https://api.x/a", "http://api.x/b") == {"User-agent": "D"}  # no longer encrypted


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


def test_time_service_values_and_windows():
    import time as _time

    from dotstage.nodes.base import Condition

    time_svc = svc({"type": "time", "id": "time", "windows": [
        {"name": "night", "start": "22:00", "end": "06:00", "days": [4]},  # Friday night
        {"name": "lunch", "start": "12:00", "end": "13:00", "days": []}]})
    fri_late = _time.strptime("2026-12-04 23:30", "%Y-%m-%d %H:%M")
    sat_early = _time.strptime("2026-12-05 05:59", "%Y-%m-%d %H:%M")
    sat_late = _time.strptime("2026-12-05 23:30", "%Y-%m-%d %H:%M")
    v = time_svc.values(fri_late)
    assert v["night"] is True and v["lunch"] is False and v["hhmm"] == 2330 and v["time"] == "23:30"
    assert v["weekday"] == 5 and v["weekday_name"] == "Freitag" and v["weekend"] is False
    assert v["date"] == "2026-12-04" and v["week"] == 49
    assert time_svc.values(sat_early)["night"] is True  # after midnight: still Friday's night
    assert time_svc.values(sat_late)["night"] is False and time_svc.values(sat_late)["weekend"] is True
    data = {f"time.{k}": x for k, x in time_svc.values(fri_late).items()}
    assert Condition(key="time.night", op="set").check(data)
    assert Condition(key="time.hhmm", op=">", value="2200").check(data)
    assert not Condition(key="time.lunch", op="set").check(data)


def test_time_service_rejects_bad_windows():
    with pytest.raises(ValueError):
        svc({"type": "time", "id": "t", "windows": [{"name": "bad name", "start": "22:00", "end": "06:00"}]})
    with pytest.raises(ValueError):
        svc({"type": "time", "id": "t", "windows": [{"name": "x", "start": "25:00", "end": "06:00"}]})


def test_bitmap_fonts_take_text_outside_latin1(tmp_path):
    from PIL import ImageDraw

    from dotstage.assets import latin1

    # ū (macron), German quotes, en dash, euro, emoji, a combining umlaut, Greek
    assert latin1("R\u016bta") == "Ruta"
    assert latin1("\u201eZitat\u201c \u2013 5 \u20ac") == '"Zitat" - 5 EUR'
    assert latin1("Bjo\u0308rk Caf\u00e9 \U0001f3b5") == "Bj\u00f6rk Caf\u00e9 ?"
    assert latin1("\u0395\u03bb") == "??"
    font = AssetManager(tmp_path).font("6x10")
    assert font.getlength("R\u016bta") == font.getlength("Ruta")
    img = Image.new("L", (120, 12))
    ImageDraw.Draw(img).text((0, 0), "R\u016bta \U0001f3b5", font=font, fill=255)  # raised UnicodeEncodeError
    assert img.getbbox()


def test_huge_images_from_services_are_refused():
    """A small PNG can unpack to hundreds of MB (cover art, camera snapshots come from the network)."""
    import dotstage.assets  # noqa: F401 - sets Pillow's limit

    buf = io.BytesIO()
    Image.new("1", (5000, 4000)).save(buf, "PNG")  # 20 Mpx, a few KB packed
    with pytest.raises(Image.DecompressionBombError):
        Image.open(io.BytesIO(buf.getvalue()))


def test_a_trickling_server_cannot_hold_a_service_forever():
    from dotstage.services import base

    stop = threading.Event()
    srv = socket.create_server(("127.0.0.1", 0))

    def serve():
        conn, _ = srv.accept()
        conn.recv(65536)
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
        while not stop.is_set():  # one byte now and then: each read is within the timeout
            conn.sendall(b"x")
            stop.wait(0.05)
        conn.close()

    threading.Thread(target=serve, daemon=True).start()

    async def run():
        task = asyncio.create_task(base.get_bytes(f"http://127.0.0.1:{srv.getsockname()[1]}/", timeout=0.2))
        done, _ = await asyncio.wait([task], timeout=5)
        stop.set()
        return task in done and task.exception()

    try:
        assert isinstance(asyncio.run(run()), TimeoutError)
    finally:
        srv.close()


def test_turning_the_display_on_keeps_the_interval(tmp_path):
    async def run():
        data = {}
        mgr = ServiceManager(tmp_path, data)
        mgr.put(svc({"type": "fake", "id": "f", "interval": 60}))
        await asyncio.sleep(0.05)
        first = data["f._updated"]
        await mgr.pause()
        mgr.resume()
        await asyncio.sleep(0.05)
        assert data["f._updated"] == first  # fetched a moment ago: waits for the rest of its interval
        data["f._updated"] = first - 61
        await mgr.pause()
        mgr.resume()
        await asyncio.sleep(0.05)
        assert data["f._updated"] > first  # interval over: fetches right away
        await mgr.stop()

    asyncio.run(run())


def test_a_font_cache_cut_off_halfway_is_rebuilt(tmp_path, monkeypatch):
    from PIL import BdfFontFile

    from dotstage.assets import Latin1Font

    assets = AssetManager(tmp_path)
    assets.save("fonts", "tiny.bdf", BDF.encode())

    def crash(self, filename):
        Path(filename).with_suffix(".pil").write_bytes(b"PILfont\n")  # half written
        raise OSError("power cut")

    with monkeypatch.context() as m:
        m.setattr(BdfFontFile.BdfFontFile, "save", crash)
        assert not isinstance(assets.font("tiny"), Latin1Font)  # falls back for now
    assets._reset_caches()
    assert isinstance(assets.font("tiny"), Latin1Font)  # the broken cache did not stay


def test_failed_fetches_are_retried_soon_but_within_the_limits():
    from dotstage.services.base import retry_delay

    s = svc({"type": "fake", "id": "f", "interval": 3600})
    assert [retry_delay(s, n) for n in (1, 2, 3, 8, 5000)] == [30, 60, 120, 3600, 3600]
    assert retry_delay(svc({"type": "fake", "id": "f", "interval": 5}), 1) == 5  # never slower than usual

    class Limited(Service):
        interval: float = Field(3600, ge=600)

    assert [retry_delay(Limited(id="l"), n) for n in (1, 6, 9)] == [600, 960, 3600]


def test_the_loop_retries_after_a_failure(tmp_path, monkeypatch):
    from dotstage.services import base

    async def run():
        monkeypatch.setattr(base, "RETRY", 0.05)
        data = {}
        mgr = ServiceManager(tmp_path, data)
        s = svc({"type": "fake", "id": "f", "interval": 3600, "fail": True})
        mgr.put(s)
        await asyncio.sleep(0.02)
        assert data["f._error"] == "boom" and "f.value" not in data
        s.fail = False
        for _ in range(100):
            if "f.value" in data:
                break
            await asyncio.sleep(0.02)
        assert data["f.value"] == 42 and data["f._error"] == ""
        await mgr.stop()

    asyncio.run(run())


def test_values_become_stale_when_fetching_keeps_failing(tmp_path):
    async def run():
        data = {}
        mgr = ServiceManager(tmp_path, data)
        s = svc({"type": "fake", "id": "f", "interval": 60})
        mgr.services["f"] = s
        await mgr._fetch_once(s)
        assert data["f._stale"] is False
        s.fail = True
        await mgr._fetch_once(s)
        assert data["f._stale"] is False  # one hiccup: the values are still fresh enough
        data["f._updated"] -= 121
        await mgr._fetch_once(s)
        assert data["f._stale"] is True and data["f.value"] == 42  # kept, but marked
        s.fail = False
        await mgr._fetch_once(s)
        assert data["f._stale"] is False

    asyncio.run(run())


def test_services_of_a_mod_that_is_off_survive_saving(tmp_path):
    path = tmp_path / "services.json"
    gone = {"type": "zz_from_a_mod", "id": "ads", "password": "s3cret"}

    async def run():
        path.write_text(json.dumps([gone]))
        mgr = ServiceManager(tmp_path, {})
        mgr.put(svc({"type": "fake", "id": "f"}))
        assert gone in json.loads(path.read_text())  # comes back once the mod is on again
        with pytest.raises(ValueError):
            mgr.rename("f", "ads")
        mgr.delete("ads")
        assert [s["id"] for s in json.loads(path.read_text())] == ["f"]
        await mgr.stop()

    asyncio.run(run())


def test_animations_stay_small_and_unused_ones_are_freed(tmp_path, monkeypatch):
    import gc
    import weakref

    from dotstage import assets as assets_module

    monkeypatch.setattr(assets_module, "MAX_ANIMATION", 6 * 40 * 20 * 4)
    assets = AssetManager(tmp_path)
    assets.save("images", "big.gif", png(size=(80, 40), fmt="GIF", frames=6))
    assets.save("images", "small.gif", png(size=(20, 10), fmt="GIF", frames=6))
    frames = assets.frames("big")
    assert len(frames) == 6 and frames[0][0].size == (40, 20)
    assert assets.frames("small")[0][0].size == (20, 10)  # within the budget: untouched

    scene = Scene(children=[from_dict({"type": "gif", "asset": "big"}), from_dict({"type": "slideshow", "assets": ["big"]})])
    scene.tick(0, Context(assets=assets), (8, 8))
    assert scene._layer.getbbox()
    used = [weakref.ref(frames[0][0]), weakref.ref(assets.image("big"))]
    del frames
    assets._reset_caches()
    gc.collect()
    assert [ref() for ref in used] == [None, None]  # the elements must not keep the originals


def test_errors_do_not_show_the_url(monkeypatch):
    from dotstage.services import base

    class Opener:
        def open(self, req, timeout):
            return io.BytesIO(b"x" * 100)

    monkeypatch.setitem(base._OPENERS, True, Opener())
    with pytest.raises(ValueError, match=r"^response from api\.example is larger"):
        base._get("https://u:pw@api.example/private/s3cret?key=s3cret", {}, 1, limit=10)
    monkeypatch.undo()
    for url in ("http://api.example/a b?key=s3cret", "file:///s3cret"):
        with pytest.raises(ValueError) as err:
            base._get(url, {}, 1)
        assert "s3cret" not in str(err.value)


def test_a_service_deleted_or_off_during_a_fetch_leaves_nothing(tmp_path):
    async def run():
        data = {}
        mgr = ServiceManager(tmp_path, data)
        s = svc({"type": "fake", "id": "f", "enabled": False})
        mgr.put(s)
        await mgr.refresh("f")
        assert not data  # off
        gate = asyncio.Event()

        async def slow(self):
            await gate.wait()
            return {"value": 1}

        monkey = pytest.MonkeyPatch()
        monkey.setattr(type(s), "fetch", slow)
        try:
            on = svc({"type": "fake", "id": "f"})
            mgr.put(on)
            task = asyncio.create_task(mgr.refresh("f"))  # "Fetch now", not the service's own loop
            await asyncio.sleep(0)
            mgr.delete("f")
            gate.set()
            await task
            assert not data
        finally:
            monkey.undo()

    asyncio.run(run())


def test_damaged_images_are_refused_and_do_not_flood_the_log(tmp_path, caplog):
    assets = AssetManager(tmp_path)
    buf = io.BytesIO()
    Image.effect_noise((64, 64), 90).save(buf, "JPEG")
    cut = buf.getvalue()[:len(buf.getvalue()) // 2]
    with pytest.raises(OSError):
        assets.save("images", "cut.jpg", cut)
    assert not assets.files("images")
    (tmp_path / "images" / "cut.jpg").write_bytes(cut)  # e.g. from before this check
    for _ in range(5):
        assert assets.image("cut") is None and assets.frames("cut") == []
    assert len(caplog.records) == 2


def test_a_deleted_font_gives_the_built_in_one_back(tmp_path):
    assets = AssetManager(tmp_path)
    before = assets.font("6x10").getbbox("Ag")
    builtin = assets.path("fonts", "4x6").read_bytes()
    assets.save("fonts", "6x10.bdf", builtin)
    assert assets.font("6x10").getbbox("Ag") != before
    assets.delete("fonts", "6x10.bdf")
    assert assets.font("6x10").getbbox("Ag") == before
