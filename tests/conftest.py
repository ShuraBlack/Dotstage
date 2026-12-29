"""Shared fixtures. Tests that need another setup define their own `app` or `client`."""

import pytest
from fastapi.testclient import TestClient

from dotstage.app import App
from dotstage.web.api import create_api


@pytest.fixture
def app(tmp_path):
    """Dotstage on a fresh data folder without hardware; every built-in mod has to load."""
    app = App(tmp_path, backend="preview")
    assert not {name: mod.error for name, mod in app.mods.mods.items() if not mod.loaded}
    return app


@pytest.fixture
def client(app):
    """HTTP client, logged in."""
    c = TestClient(create_api(app))
    assert c.post("/api/setup", json={"password": "secret123"}).status_code == 200
    return c
