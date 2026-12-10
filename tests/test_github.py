import asyncio

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin.github import ci_state
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

REPO = {"full_name": "ShuraBlack/Dotstage", "default_branch": "main", "stargazers_count": 248,
        "open_issues_count": 15}  # GitHub counts open pull requests as issues too
RUNS = {"total_count": 120, "workflow_runs": [
    {"name": "CI", "head_branch": "main", "status": "completed", "conclusion": "failure"}]}
PRS = {"total_count": 3, "incomplete_results": False, "items": [{"number": 7}]}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["github"].loaded, app.mods.mods["github"].error
    return app


def _run(status, conclusion=None):
    return {"workflow_runs": [{"name": "Build", "status": status, "conclusion": conclusion}]}


def test_ci_state():
    assert ci_state(_run("completed", "success")) == ("success", "Build")
    assert ci_state(_run("completed", "skipped"))[0] == "success"
    assert ci_state(_run("completed", "timed_out"))[0] == "failure"
    assert ci_state(_run("in_progress"))[0] == "running"
    assert ci_state(_run("queued"))[0] == "running"
    assert ci_state({"total_count": 0, "workflow_runs": []}) == ("", "")
    assert ci_state(None) == ("", "")


def test_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append((url, headers))
        return RUNS if "/actions/runs" in url else PRS if "/search/" in url else REPO

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["github"](id="github", repo="ShuraBlack/Dotstage")
    assert svc.interval == 300
    out = asyncio.run(svc.fetch())
    assert out == {"repo": "ShuraBlack/Dotstage", "ci": "failure", "ci_color": "#ff4d4d", "ci_name": "CI",
                   "open_prs": 3, "open_issues": 12, "stars": 248}
    urls = [u for u, _ in calls]
    assert urls == ["https://api.github.com/repos/ShuraBlack/Dotstage",
                    "https://api.github.com/repos/ShuraBlack/Dotstage/actions/runs?branch=main&per_page=1",
                    "https://api.github.com/search/issues?q=repo:ShuraBlack/Dotstage+type:pr+state:open&per_page=1"]
    assert "Authorization" not in calls[0][1]  # public repos work without a token

    svc = SERVICE_TYPES["github"](id="github", repo="ShuraBlack/.github", token="ghp_x")
    asyncio.run(svc.fetch())
    assert calls[-1][1]["Authorization"] == "Bearer ghp_x"
    assert "ghp_x" not in svc.model_dump_json()


@pytest.mark.parametrize("bad", ["Dotstage", "ShuraBlack/Dotstage/issues", "ShuraBlack/..", "ShuraBlack/.",
                                 "../x", "owner/na me", "owner/name?x=1", "https://github.com/a/b"])
def test_repo_is_validated(app, bad):
    with pytest.raises(ValidationError):
        SERVICE_TYPES["github"](id="github", repo=bad)
    with pytest.raises(ValidationError):
        SERVICE_TYPES["github"](id="github", interval=30)


def test_template_renders(app):
    data = {"github.repo": "ShuraBlack/Dotstage", "github.ci": "success", "github.ci_color": "#3ddc97",
            "github.ci_name": "CI", "github.open_prs": 3, "github.open_issues": 12}
    for lang in ("en", "de"):
        tpl = app.templates_for((64, 32), lang)["github/github"]
        scene = app.scenes.parse_dict(tpl)
        for f in range(3):
            scene.tick(f / 10, Context(data=data), (64, 32))
        assert scene._layer.convert("RGB").getpixel((2, 11)) == (0x3d, 0xdc, 0x97)  # green CI dot


def test_without_a_token_the_interval_stays_in_the_rate_limit(app):
    cls = SERVICE_TYPES["github"]
    assert cls(id="gh", interval=60).interval == 180  # 3 requests a fetch, 60 an hour
    assert cls(id="gh", interval=60, token="t").interval == 60
