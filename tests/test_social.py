import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import social
from dotstage.mods_builtin.social import Change, parse_bluesky, parse_mastodon
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# answers of mastodon.social/api/v1/accounts/lookup?acct=Gargron and
# public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=bsky.app, shortened
MASTODON = {"id": "1", "username": "Gargron", "acct": "Gargron", "display_name": "Eugen Rochko", "locked": False,
            "bot": False, "created_at": "2016-03-16T00:00:00.000Z", "url": "https://mastodon.social/@Gargron",
            "followers_count": 382192, "following_count": 771, "statuses_count": 83114,
            "last_status_at": "2026-12-10"}
BLUESKY = {"did": "did:plc:z72i7hdynmk6r22z27h6tvur", "handle": "bsky.app", "displayName": "Bluesky",
           "avatar": "https://cdn.bsky.app/img/avatar/plain/x.jpg", "followersCount": 36120360, "followsCount": 60,
           "postsCount": 936, "createdAt": "2023-04-12T04:53:57.057Z"}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["social"].loaded, app.mods.mods["social"].error
    return app


def test_parse():
    assert parse_mastodon(MASTODON, "@Gargron@mastodon.social") == {
        "followers": 382192, "following": 771, "posts": 83114, "name": "Eugen Rochko",
        "handle": "@Gargron@mastodon.social"}
    assert parse_bluesky(BLUESKY) == {"followers": 36120360, "following": 60, "posts": 936, "name": "Bluesky",
                                      "handle": "@bsky.app"}
    assert parse_bluesky({**BLUESKY, "displayName": ""})["name"] == "@bsky.app"
    with pytest.raises(ValueError, match="account not found"):
        parse_mastodon({"error": "Record not found"}, "@x@y.z")
    with pytest.raises(ValueError, match="profile not found"):
        parse_bluesky({"error": "InvalidRequest", "message": "Profile not found"})


def test_change_since_yesterday():
    change, d1, d2 = Change(), dt.date(2026, 12, 10), dt.date(2026, 12, 11)
    assert change(100, d1) == 0  # first count of all: the base
    assert change(107, d1) == 7
    assert change(110, d2) == 3  # yesterday ended with 107
    assert change(105, d2) == -2


def test_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return MASTODON if "mastodon" in url else BLUESKY

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    out = asyncio.run(SERVICE_TYPES["mastodon"](id="m", account="@Gargron@mastodon.social").fetch())
    assert out["followers"] == 382192 and out["change"] == 0
    out = asyncio.run(SERVICE_TYPES["bluesky"](id="b", handle="@bsky.app").fetch())
    assert out["posts"] == 936 and out["handle"] == "@bsky.app"
    assert calls == ["https://mastodon.social/api/v1/accounts/lookup?acct=Gargron",
                     "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=bsky.app"]
    with pytest.raises(ValueError, match="account is needed"):
        asyncio.run(SERVICE_TYPES["mastodon"](id="m").fetch())


def test_fields_reject_urls():
    for bad in ("Gargron", "@Gargron@evil.example/../x", "@a@b.c?x=1"):
        with pytest.raises(ValidationError):
            SERVICE_TYPES["mastodon"](id="m", account=bad)
    with pytest.raises(ValidationError):
        SERVICE_TYPES["bluesky"](id="b", handle="bsky.app&actor=x")


def test_templates_render(app):
    demo = json.loads((Path(social.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("social/")}
            assert set(tpls) == {"social/mastodon", "social/bluesky"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()
