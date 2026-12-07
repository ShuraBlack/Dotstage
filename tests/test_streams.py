import asyncio
import copy

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin.streams import parse_channel, parse_stream
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# documented answer formats: dev.twitch.tv/docs/api/reference/#get-streams and
# developers.google.com/youtube/v3/docs/channels/list
STREAMS = {"data": [{"id": "40952121085", "user_login": "shroud", "user_name": "shroud", "game_id": "516575",
                     "game_name": "VALORANT", "type": "live", "title": "ranked grind", "viewer_count": 23847,
                     "started_at": "2026-12-05T17:00:00Z", "language": "en"}], "pagination": {}}
CHANNELS = {"kind": "youtube#channelListResponse", "pageInfo": {"totalResults": 1, "resultsPerPage": 5},
            "items": [{"kind": "youtube#channel", "id": "UC_x5XG1OV2P6uZZ5FSM9Ttw",
                       "snippet": {"title": "Google for Developers", "description": "..."},
                       "statistics": {"viewCount": "245108520", "subscriberCount": "2490000",
                                      "hiddenSubscriberCount": False, "videoCount": "6512"}}]}
TOKEN = {"access_token": "jostpf5q0uzmxmkba9iyug38kjtgh", "expires_in": 5011271, "token_type": "bearer"}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["streams"].loaded, app.mods.mods["streams"].error
    return app


def test_parse_stream():
    assert parse_stream(STREAMS, "shroud") == {"live": True, "viewers": 23847, "title": "ranked grind",
                                               "game": "VALORANT", "name": "shroud"}
    offline = {"live": False, "viewers": 0, "title": "", "game": "", "name": "shroud"}
    assert parse_stream({"data": [], "pagination": {}}, "shroud") == offline
    assert parse_stream(None, "shroud") == offline


def test_parse_channel():
    assert parse_channel(CHANNELS) == {"subscribers": 2490000, "views": 245108520, "videos": 6512,
                                       "name": "Google for Developers"}
    hidden = copy.deepcopy(CHANNELS)
    hidden["items"][0]["statistics"] = {"viewCount": "10", "hiddenSubscriberCount": True, "videoCount": "1"}
    assert parse_channel(hidden)["subscribers"] is None
    with pytest.raises(ValueError, match="not found"):
        parse_channel({"kind": "youtube#channelListResponse", "pageInfo": {"totalResults": 0}})


def test_twitch_fetch_caches_token(app, monkeypatch):
    posts, gets = [], []

    async def fake_post_form(url, data, headers=None, timeout=10):
        posts.append((url, data))
        return TOKEN

    async def fake_get_json(url, headers=None, timeout=10):
        gets.append((url, headers))
        return STREAMS

    monkeypatch.setattr(ModAPI, "post_form", staticmethod(fake_post_form))
    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["twitch"](id="twitch", channel="shroud", client_id="cid", client_secret="s3cr3t")
    assert svc.interval == 60
    assert asyncio.run(svc.fetch())["live"] is True
    asyncio.run(svc.fetch())
    assert posts == [("https://id.twitch.tv/oauth2/token",
                      {"client_id": "cid", "client_secret": "s3cr3t", "grant_type": "client_credentials"})]
    assert gets[0] == ("https://api.twitch.tv/helix/streams?user_login=shroud",
                       {"Client-Id": "cid", "Authorization": f"Bearer {TOKEN['access_token']}"})
    assert "s3cr3t" not in svc.model_dump_json()

    async def failing_get_json(url, headers=None, timeout=10):
        raise OSError("HTTP Error 401: Unauthorized")

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(failing_get_json))
    with pytest.raises(OSError):
        asyncio.run(svc.fetch())
    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    asyncio.run(svc.fetch())
    assert len(posts) == 2  # a rejected token is fetched anew


def test_youtube_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return CHANNELS

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["youtube"](id="youtube", channel_id="UC_x5XG1OV2P6uZZ5FSM9Ttw", youtube_key="AIzaX")
    assert asyncio.run(svc.fetch())["subscribers"] == 2490000
    url = ("https://www.googleapis.com/youtube/v3/channels?part=statistics,snippet"
           "&id=UC_x5XG1OV2P6uZZ5FSM9Ttw")
    assert calls == [(url, {"X-goog-api-key": "AIzaX"})]
    with pytest.raises(ValueError, match="needed"):
        asyncio.run(SERVICE_TYPES["youtube"](id="youtube").fetch())


@pytest.mark.parametrize(("kind", "field", "bad"), [
    ("twitch", "channel", "shroud&x=1"), ("twitch", "channel", "a" * 26), ("twitch", "interval", 30),
    ("youtube", "channel_id", "@handle"), ("youtube", "channel_id", "UC_x5XG1OV2P6uZZ5FSM9Ttw&x=1"),
])
def test_settings_are_validated(app, kind, field, bad):
    with pytest.raises(ValidationError):
        SERVICE_TYPES[kind](id=kind, **{field: bad})


def test_templates_render(app):
    data = {"twitch.live": True, "twitch.viewers": 12480, "twitch.title": "Ranked", "twitch.game": "Valorant",
            "twitch.name": "PixelPilot", "youtube.subscribers": 1230000, "youtube.views": 98765432,
            "youtube.videos": 412, "youtube.name": "Pixel Lab"}
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            for name in ("streams/twitch", "streams/youtube"):
                scene = app.scenes.parse_dict(app.templates_for(size, lang)[name])
                for f in range(3):
                    scene.tick(f / 10, Context(data=data), size)
                assert scene._layer.getbbox()
