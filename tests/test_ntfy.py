import asyncio
import json
import sys
import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods_builtin import ntfy
from dotstage.mods_builtin.ntfy import URGENT, color_of, parse
from dotstage.services import SERVICE_TYPES


def msg(mid, title="", message="", tags=None, priority=3, at=None, event="message"):
    return json.dumps({"id": mid, "time": at or int(time.time()), "event": event, "topic": "t", "title": title,
                       "message": message, "tags": tags or [], "priority": priority})


def test_parse():
    body = "\n".join([msg("a1", "Anna", "Coming?", ["WhatsApp"]), msg("k", event="keepalive"), "{broken",
                      msg("a2", message="plain text", priority=5)]).encode()
    first, second = parse(body)
    assert (first["app"], first["title"], first["text"]) == ("WhatsApp", "Anna", "Coming?")
    assert first["color"] == color_of("whatsapp ") != URGENT  # same app, same color
    assert (second["app"], second["title"], second["text"], second["color"]) == ("", "plain text", "", URGENT)


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["ntfy"].loaded, app.mods.mods["ntfy"].error
    return app


@pytest.fixture
def server(monkeypatch, app):
    """Fake ntfy: answers with whatever is queued, records the URLs and headers."""
    calls, queue = [], []

    async def get_bytes(url, headers=None, **_):
        calls.append((url, headers))
        return "\n".join(queue.pop(0) if queue else []).encode()

    monkeypatch.setattr(sys.modules[SERVICE_TYPES["ntfy"].__module__], "get_bytes", get_bytes)
    return calls, queue


def test_fetch_pops_up_only_new_messages(app, server):
    calls, queue = server
    svc = SERVICE_TYPES["ntfy"](id="ntfy", topic="dotstage-abc", token="tk_secret", popup=5)
    queue.append([msg("old1", "Mail", "Invoice", ["Gmail"])])
    assert asyncio.run(svc.fetch())["title"] == "Mail"
    assert calls[0] == ("https://ntfy.sh/dotstage-abc/json?poll=1&since=60m", {"Authorization": "Bearer tk_secret"})
    assert app.notifications.items == []  # cached ones from before the start: card only

    queue.append([msg("new1", "Anna", "Coming?", ["WhatsApp"]), msg("new2", "Ben", "Yes", ["Signal"])])
    out = asyncio.run(svc.fetch())
    assert calls[1][0].endswith("since=old1")
    assert (out["app"], out["title"], out["count"], out["more"]) == ("Signal", "Ben", 3, "+2")
    assert [n["title"] for n in app.notifications.items] == ["Signal: Ben", "WhatsApp: Anna"]
    assert app.notifications.items[0]["duration"] == 5

    out = asyncio.run(svc.fetch())  # nothing new
    assert calls[2][0].endswith("since=new2") and out["count"] == 3 and len(app.notifications.items) == 2
    assert "tk_secret" not in svc.model_dump_json()


def test_old_messages_drop_off(app, server):
    _, queue = server
    svc = SERVICE_TYPES["ntfy"](id="ntfy", topic="t", keep=10, notify=False)
    queue.append([msg("a", "old", at=int(time.time()) - 11 * 60), msg("b", "fresh")])
    out = asyncio.run(svc.fetch())
    assert (out["title"], out["count"], out["more"]) == ("fresh", 1, "")
    svc._items[0]["at"] -= 11 * 60
    out = asyncio.run(svc.fetch())
    assert (out["title"], out["count"], out["color"]) == ("", 0, ntfy.IDLE)


def test_validation(app):
    with pytest.raises(ValueError, match="no topic"):
        asyncio.run(SERVICE_TYPES["ntfy"](id="ntfy").fetch())
    for bad in ({"topic": "a/b"}, {"topic": "a?since=all"}, {"server": "ntfy.sh"}, {"server": "https://x y"},
                {"interval": 1}):
        with pytest.raises(ValidationError):
            SERVICE_TYPES["ntfy"](id="ntfy", **bad)


def test_template_and_card_render(app):
    ctx = app.ctx
    ctx.data.update(json.loads((Path(ntfy.__file__).parent / "demo.json").read_text(encoding="utf-8")))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("ntfy/")}
            assert set(tpls) == {"ntfy/phone"}
            scene = app.scenes.parse_dict(tpls["ntfy/phone"])
            scene.tick(0, ctx, size)
            img = scene._layer.convert("RGB")
            assert (0x25, 0xd3, 0x66) in {c for _, c in img.getcolors(4096)}  # app name in WhatsApp green
