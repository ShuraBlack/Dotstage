import asyncio
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import rss
from dotstage.mods_builtin.rss import clean, parse_feed
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel>
  <title>Example &amp; News</title>
  <item><title><![CDATA[<b>Storm</b> warning   for the
     coast]]></title><pubDate>Sat, 05 Dec 2026 13:00:00 +0000</pubDate></item>
  <item><title>Old &amp;amp; news</title><pubDate>Fri, 04 Dec 2026 08:00:00 GMT</pubDate></item>
  <item><title>   </title></item>
  <item><title>Undated</title></item>
</channel>
</rss>"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title type="text">Atom Blog</title>
  <entry><title type="html">&lt;i&gt;Fresh&lt;/i&gt; release</title><updated>2026-12-05T14:30:00Z</updated></entry>
  <entry><title type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml">Über <b>Pixel</b></div></title>
    <published>2026-12-03T10:00:00+01:00</published></entry>
</feed>""".encode()


def test_clean():
    assert clean("<p>Big</p> &amp;\n  <br/>news ") == "Big & news"
    assert clean("&lt;b&gt;bold&lt;/b&gt;") == "<b>bold</b>"  # escaped once more: shown as text


def test_parse_rss_and_atom():
    items = parse_feed(RSS)
    assert [i["title"] for i in items] == ["Storm warning for the coast", "Old & news", "Undated"]
    assert {i["source"] for i in items} == {"Example & News"}
    assert items[0]["ts"] == 1796475600 and items[0]["time"] and items[2]["ts"] is None

    items = parse_feed(ATOM)
    assert [i["title"] for i in items] == ["Fresh release", "Über Pixel"]
    assert items[0]["source"] == "Atom Blog" and items[0]["ts"] > items[1]["ts"]


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["rss"].loaded, app.mods.mods["rss"].error
    return app


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_bytes(url, headers=None, timeout=10, limit=0):
        calls.append((url, limit))
        return ATOM if "atom" in url else RSS

    monkeypatch.setattr(ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    svc = SERVICE_TYPES["rss"](id="rss", feeds=[" https://example.org/rss ", "", "HTTPS://example.org/atom"],
                               max_items=4)
    assert svc.feeds == ["https://example.org/rss", "HTTPS://example.org/atom"] and svc.interval == 900
    out = asyncio.run(svc.fetch())
    assert calls[0] == ("https://example.org/rss", 2 * 1024 * 1024)
    assert [i["title"] for i in out["_items"]] == [
        "Fresh release", "Storm warning for the coast", "Old & news", "Über Pixel"]
    assert out["headlines"] == "Fresh release  +++  Storm warning for the coast  +++  Old & news  +++  Über Pixel"
    assert (out["title"], out["source"], out["count"]) == ("Fresh release", "Atom Blog", 4)

    empty = asyncio.run(SERVICE_TYPES["rss"](id="rss").fetch())
    assert (empty["headlines"], empty["count"], empty["_items"]) == ("", 0, [])


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.org/feed", "example.org/rss"])
def test_rejects_non_http_urls(url):
    with pytest.raises(ValueError):
        SERVICE_TYPES["rss"](id="rss", feeds=[url])


def test_templates_render(app):
    data = json.loads((Path(rss.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("rss/")}
            assert set(tpls) == {"rss/ticker"}
            scene = app.scenes.parse_dict(tpls["rss/ticker"])
            scene.tick(0, Context(data=data), size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["rss/ticker"]["name"] == "Nachrichtenticker"


def test_one_dead_feed_keeps_the_others(app, monkeypatch):
    dead = set()

    async def fake_get_bytes(url, headers=None, timeout=10, limit=0):
        if url in dead:
            raise OSError("HTTP Error 404")
        return ATOM if "atom" in url else RSS

    monkeypatch.setattr(ModAPI, "get_bytes", staticmethod(fake_get_bytes))
    feeds = ["https://a.example/atom?key=s3cret", "https://b.example/rss"]
    svc = SERVICE_TYPES["rss"](id="rss", feeds=feeds)
    dead.add(feeds[0])
    out = asyncio.run(svc.fetch())
    assert out["count"] == 3 and out["failed"] == "a.example"
    dead.clear()
    assert asyncio.run(svc.fetch())["count"] == 5
    dead.add(feeds[0])
    assert asyncio.run(svc.fetch())["count"] == 5  # its last known items stay
    dead.update(feeds)
    with pytest.raises(OSError):
        asyncio.run(svc.fetch())
