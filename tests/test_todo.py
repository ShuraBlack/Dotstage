import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import todo
from dotstage.mods_builtin.todo import tasks
from dotstage.services import SERVICE_TYPES


def _task(content, priority=1, due=None):  # trimmed task of GET /api/v1/tasks/filter
    return {"id": "6X7rM8997g3RQmvh", "content": content, "description": "", "priority": priority,
            "project_id": "6Jf8VQXxpwv56VQ7", "checked": False,
            "due": {"date": due, "string": "today", "lang": "en", "is_recurring": False, "timezone": None}
            if due else None}


ANSWER = {"next_cursor": None, "results": [
    _task("Buy milk", due="2026-12-06"),
    _task("Call  the plumber", priority=3, due="2026-12-06T10:00:00"),
    _task("Pay bill", priority=4, due="2026-12-03"),
    _task("Someday"),
    _task("   ", due="2026-12-06"),
    _task("Broken date", due="soon"),
]}


def test_tasks():
    now = dt.datetime(2026, 12, 6, 8, 0).astimezone()
    out = tasks(ANSWER, now, "en")
    assert out == [
        {"title": "Pay bill", "due": "Thu 12/03", "priority": 1},
        {"title": "Call the plumber", "due": "Today 10:00", "priority": 2},
        {"title": "Buy milk", "due": "Today", "priority": 4},
        {"title": "Someday", "due": "", "priority": 4},
        {"title": "Broken date", "due": "", "priority": 4},
    ]
    assert tasks(ANSWER, now, "de")[2]["due"] == "Heute"
    assert tasks({"results": []}, now, "en") == tasks(None, now, "en") == []


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["todo"].loaded, app.mods.mods["todo"].error
    return app


def test_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return ANSWER if len(calls) == 1 else {"results": [], "next_cursor": None}

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["todo"](id="todo", token="tok123")
    out = asyncio.run(svc.fetch())
    assert calls[0] == ("https://api.todoist.com/api/v1/tasks/filter?query=today+%7C+overdue&limit=200",
                        {"Authorization": "Bearer tok123"})
    assert out["count"] == 5 and out["title"] == "Pay bill" and len(out["_items"]) == 5
    assert "tok123" not in svc.model_dump_json()

    empty = asyncio.run(svc.fetch())
    assert empty == {"count": 0, "title": "", "_items": []}

    with pytest.raises(ValueError, match="token"):
        asyncio.run(SERVICE_TYPES["todo"](id="todo").fetch())


def test_templates_render(app):
    data = json.loads((Path(todo.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    ctx = app.ctx
    ctx.data.update(data)
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("todo/")}
            assert set(tpls) == {"todo/tasks"}
            scene = app.scenes.parse_dict(tpls["todo/tasks"])
            scene.tick(0, ctx, size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["todo/tasks"]["name"] == "Aufgaben"
