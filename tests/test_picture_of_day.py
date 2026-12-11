import asyncio
import datetime as dt
import io
import json
from pathlib import Path

import pytest
from PIL import Image, UnidentifiedImageError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import picture_of_day
from dotstage.mods_builtin.picture_of_day import parse_apod, parse_wikimedia
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# answer of api.nasa.gov/planetary/apod (format: github.com/nasa/apod-api)
APOD = {"copyright": "\nJohn Doe\n", "date": "2026-12-10", "explanation": "What's happening...",
        "hdurl": "https://apod.nasa.gov/apod/image/2612/Nebula_hd.jpg", "media_type": "image",
        "service_version": "v1", "title": "The Cat's Eye Nebula",
        "url": "https://apod.nasa.gov/apod/image/2612/Nebula_1024.jpg"}
VIDEO = {"date": "2026-12-11", "media_type": "video", "service_version": "v1", "title": "Moon Rise",
         "url": "https://www.youtube.com/embed/abc123?rel=0"}
# "image" of api.wikimedia.org/feed/v1/wikipedia/en/featured/2026/12/10, html parts shortened
FEED = {"tfa": {}, "image": {
    "title": "File:Vegetables Tea Fields Nilgiris Nov25 A7CR 09820-4 HDR1.jpg",
    "thumbnail": {"source": "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c5/Vegetables.jpg/960px-Vegetables.jpg",
                  "width": 640, "height": 427},
    "image": {"source": "https://upload.wikimedia.org/wikipedia/commons/c/c5/Vegetables.jpg", "width": 9429,
              "height": 6286},
    "file_page": "https://commons.wikimedia.org/wiki/File:Vegetables.jpg",
    "artist": {"html": "<table>...</table>", "text": "This Photo was taken by Timothy A. Gonsalves.  Feel free to "
                                                     "use my photos.\n\n\nPlease do not upload an edited image."},
    "credit": {"html": "Own work", "text": "Own work"},
    "license": {"type": "CC BY-SA 4.0", "code": "cc-by-sa-4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0"},
    "description": {"html": "...", "text": "Tea plantations carpet the hills of Ketti Valley, Nilgiris, India",
                    "lang": "en"}}}


def jpeg(size=(800, 533)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 120, 40)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["picture_of_day"].loaded, app.mods.mods["picture_of_day"].error
    return app


def test_parse_apod():
    assert parse_apod(APOD) == {"title": "The Cat's Eye Nebula", "date": "2026-12-10", "credit": "John Doe",
                                "url": "https://apod.nasa.gov/apod/image/2612/Nebula_1024.jpg"}
    assert parse_apod(VIDEO)["url"] == ""  # no thumbnail: skipped by the service
    thumb = {**VIDEO, "thumbnail_url": "https://img.youtube.com/vi/abc123/0.jpg"}
    assert parse_apod(thumb)["url"] == "https://img.youtube.com/vi/abc123/0.jpg"
    with pytest.raises(ValueError, match="no picture"):
        parse_apod({"code": 429, "msg": "OVER_RATE_LIMIT"})


def test_parse_wikimedia():
    out = parse_wikimedia(FEED, dt.date(2026, 12, 10))
    assert out["title"] == "Tea plantations carpet the hills of Ketti Valley, Nilgiris, India"
    assert out["date"] == "2026-12-10" and out["url"].endswith("960px-Vegetables.jpg")
    assert out["credit"] == "This Photo was taken by Timothy A. Gons…, CC BY-SA 4.0"
    no_text = {"image": {**FEED["image"], "description": {}, "artist": {"text": "Diego Delso"}}}
    out = parse_wikimedia(no_text, dt.date(2026, 12, 10))
    assert out["title"] == "Vegetables Tea Fields Nilgiris Nov25 A7CR 09820-4 HDR1"
    assert out["credit"] == "Diego Delso, CC BY-SA 4.0"
    with pytest.raises(ValueError, match="no picture"):
        parse_wikimedia({"tfa": {}}, dt.date(2026, 12, 10))


def fake_net(monkeypatch, answers, body):
    calls = []

    async def get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return answers[url]

    async def get_bytes(url, headers=None, timeout=10, limit=0):
        calls.append((url, limit))
        return body

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(get_json))
    monkeypatch.setattr(ModAPI, "get_bytes", staticmethod(get_bytes))
    return calls


def test_wikimedia_fetch_downloads_once(app, monkeypatch):
    day = dt.datetime.now(dt.UTC).date()
    feed_url = f"https://api.wikimedia.org/feed/v1/wikipedia/en/featured/{day:%Y/%m/%d}"
    calls = fake_net(monkeypatch, {feed_url: FEED}, jpeg())
    svc = SERVICE_TYPES["picture_of_day"](id="potd")
    out = asyncio.run(svc.fetch())
    assert out["source"] == "Wikimedia Commons" and out["image"] == "potd_image" and out["date"] == day.isoformat()
    img = app.assets.image("potd_image")
    assert img.size == (64, 43)  # just big enough to cover the 64x32 matrix
    asyncio.run(svc.fetch())
    assert [c[0] for c in calls] == [feed_url, FEED["image"]["thumbnail"]["source"], feed_url]
    assert calls[1][1] == 8 * 1024 * 1024


def test_apod_skips_video_days(app, monkeypatch):
    base = "https://api.nasa.gov/planetary/apod?thumbs=true"
    calls = fake_net(monkeypatch, {base: VIDEO, f"{base}&date=2026-12-10": APOD}, jpeg())
    svc = SERVICE_TYPES["picture_of_day"](id="potd", source="nasa")
    out = asyncio.run(svc.fetch())
    assert out == {"title": "The Cat's Eye Nebula", "date": "2026-12-10", "credit": "John Doe",
                   "source": "NASA APOD", "image": "potd_image"}
    assert calls[0][1] == {"X-Api-Key": "DEMO_KEY"}
    asyncio.run(svc.fetch())  # same video day: the older picture is not asked for again
    assert [c[0] for c in calls].count(f"{base}&date=2026-12-10") == 1


def test_rejects_non_images(app, monkeypatch):
    base = "https://api.nasa.gov/planetary/apod?thumbs=true"
    fake_net(monkeypatch, {base: APOD}, b"<html>not a picture</html>")
    svc = SERVICE_TYPES["picture_of_day"](id="potd", source="nasa")
    with pytest.raises(UnidentifiedImageError):
        asyncio.run(svc.fetch())
    assert app.assets.memory.get("potd_image") is None and svc._url == ""


def test_templates_render(app):
    demo = json.loads((Path(picture_of_day.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    app.assets.put_memory("picture_of_day_image", Image.new("RGB", (64, 43), (200, 120, 40)))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("picture_of_day/")}
            assert set(tpls) == {"picture_of_day/picture_of_day"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo, assets=app.assets), size)
                assert scene._layer.getpixel((10, 5))[:3] == (200, 120, 40)
