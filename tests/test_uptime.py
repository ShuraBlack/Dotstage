import asyncio
import http.server
import json
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods_builtin import uptime
from dotstage.mods_builtin.uptime import check, name_of, summarize
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["uptime"].loaded, app.mods.mods["uptime"].error
    return app


@pytest.fixture
def web():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/" else 503)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_checks_against_local_server(web):
    port = closed_port()
    assert asyncio.run(check(f"http://{web}/"))[0] is True
    assert asyncio.run(check(f"http://{web}/broken"))[0] is False  # 503
    assert asyncio.run(check(web))[0] is True  # TCP connect
    assert asyncio.run(check(f"127.0.0.1:{port}"))[0] is False
    assert asyncio.run(check(f"http://127.0.0.1:{port}/"))[0] is False
    assert asyncio.run(check("10.255.255.1:80", timeout=0.2))[0] is False  # unroutable: timeout


def test_service_fetch(app, web):
    port = closed_port()
    svc = SERVICE_TYPES["uptime"](id="uptime", checks={
        f" http://{web}/ ": "Web", f"127.0.0.1:{port}": "", web: "TCP", "": ""})
    assert list(svc.checks) == [f"http://{web}/", f"127.0.0.1:{port}", web]
    out = asyncio.run(svc.fetch())
    assert (out["up"], out["down"], out["all_up"], out["status"]) == (2, 1, False, "1 DOWN")
    assert out["down_names"] == f"127.0.0.1:{port}" and out["color"] == uptime.RED
    assert [c["name"] for c in out["_checks"]] == [f"127.0.0.1:{port}", "Web", "TCP"]  # down first
    assert all(isinstance(c["ms"], int) for c in out["_checks"])


def test_summary_and_names():
    assert summarize([]) == {"up": 0, "down": 0, "all_up": True, "down_names": "", "status": "OK",
                             "color": uptime.GREEN, "_checks": []}
    assert name_of("https://nas.local:5001/status/") == "nas.local:5001/status"
    assert name_of("router.local:22") == "router.local:22"


@pytest.mark.parametrize("bad", ["file:///etc/passwd", "ftp://x.org", "router.local", "host:0", "host:70000",
                                 "a b:22", "localhost:22/x"])
def test_rejects_bad_targets(bad):
    with pytest.raises(ValidationError):
        SERVICE_TYPES["uptime"](id="uptime", checks={bad: ""})


def test_ipv6_target_is_accepted():
    assert SERVICE_TYPES["uptime"](id="uptime", checks={"[::1]:22": ""}).checks == {"[::1]:22": ""}


def test_templates_render(app):
    data = json.loads((Path(uptime.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            scene = app.scenes.parse_dict(app.templates_for(size, lang)["uptime/status"])
            scene.tick(0, Context(data=data), size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["uptime/status"]["name"] == "Serverstatus"


def test_slow_services_do_not_make_checks_look_down(web):
    async def run():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(1))
        release = threading.Event()
        busy = loop.run_in_executor(None, release.wait, 10)  # a slow service holds the shared pool
        try:
            return await check(f"http://{web}/", timeout=0.3)
        finally:
            release.set()
            await busy

    assert asyncio.run(run())[0] is True


def test_self_signed_certificates_only_on_request(monkeypatch):
    seen = []
    monkeypatch.setattr(uptime.urllib.request, "urlopen", lambda *_, context=None, **__: seen.append(context) or 1 / 0)
    for verify in (True, False):
        with pytest.raises(ZeroDivisionError):
            uptime._http_up("https://nas.local:5001", verify)
    assert seen[0] is None and seen[1].verify_mode == 0  # ssl.CERT_NONE
