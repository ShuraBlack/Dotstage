import asyncio
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import printer3d
from dotstage.mods_builtin.printer3d import moonraker, octoprint, octoprint_state, time_left
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

OCTO_JOB = {"job": {"file": {"name": "benchy.gcode", "display": "Benchy.gcode"}, "estimatedPrintTime": 5000},
            "progress": {"completion": 42.37, "printTime": 2400, "printTimeLeft": 3900}, "state": "Printing"}
OCTO_PRINTER = {"temperature": {"tool0": {"actual": 214.83, "target": 215.0}, "bed": {"actual": 60.0, "target": 60.0}},
                "state": {"text": "Printing", "flags": {"printing": True}}}
MOONRAKER = {"result": {"eventtime": 1234.5, "status": {
    "print_stats": {"filename": "cube.gcode", "state": "printing", "print_duration": 1200.0, "total_duration": 1300.0},
    "display_status": {"progress": 0.25, "message": None},
    "extruder": {"temperature": 209.96, "target": 210.0},
    "heater_bed": {"temperature": 59.9, "target": 60.0}}}}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["printer3d"].loaded, app.mods.mods["printer3d"].error
    return app


def test_time_left():
    assert (time_left(3900), time_left(600), time_left(29), time_left(None), time_left(-1)) == (
        "1h05m", "10m", "0m", "", "")


@pytest.mark.parametrize(("text", "completion", "state"), [
    ("Printing", 10, "printing"), ("Printing from SD", 10, "printing"), ("Finishing", 99, "printing"),
    ("Pausing", 50, "paused"), ("Paused", 50, "paused"), ("Operational", 100.0, "done"),
    ("Operational", None, "idle"), ("Offline", None, "idle"), ("Offline after error", None, "error"),
    ("Error: Thermal runaway", 30, "error"),
])
def test_octoprint_states(text, completion, state):
    assert octoprint_state(text, completion) == state


def test_parsers():
    assert octoprint(OCTO_JOB, OCTO_PRINTER) == {
        "state": "printing", "printing": True, "progress": 42, "file": "Benchy.gcode", "time_left": "1h05m",
        "hotend": 214.8, "bed": 60.0}
    idle = octoprint({"job": {"file": {"name": None}}, "progress": {"completion": None}, "state": "Offline"}, None)
    assert idle == {"state": "idle", "printing": False, "progress": 0, "file": "", "time_left": "",
                    "hotend": "--", "bed": "--"}
    assert moonraker(MOONRAKER) == {
        "state": "printing", "printing": True, "progress": 25, "file": "cube.gcode", "time_left": "1h00m",
        "hotend": 210.0, "bed": 59.9}
    done = {"result": {"status": {"print_stats": {"state": "complete", "filename": "cube.gcode"},
                                  "display_status": {"progress": 1.0}}}}
    assert moonraker(done)["state"] == "done" and moonraker(done)["time_left"] == ""
    with pytest.raises(ValueError):
        moonraker({"error": {"code": 404}})


def test_fetch(app, monkeypatch):
    calls = []

    async def fake_get(url, headers=None, timeout=10, verify=True):
        calls.append((url, headers))
        if url.endswith("/api/printer"):
            raise HTTPError(url, 409, "Conflict", None, None)  # printer not connected
        return MOONRAKER if "objects" in url else OCTO_JOB

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get))
    octo = SERVICE_TYPES["printer3d"](id="printer3d", address="http://octopi.local/", printer_key="k3y")
    out = asyncio.run(octo.fetch())
    assert (out["progress"], out["hotend"]) == (42, "--")
    assert ("http://octopi.local/api/job", {"X-Api-Key": "k3y"}) in calls
    assert "k3y" not in octo.model_dump_json()

    klipper = SERVICE_TYPES["printer3d"](id="printer3d", software="moonraker", address="http://voron:7125")
    assert asyncio.run(klipper.fetch())["file"] == "cube.gcode"
    assert calls[-1] == ("http://voron:7125/printer/objects/query?print_stats&display_status&extruder&heater_bed", {})


def test_rejects_non_http_address():
    with pytest.raises(ValueError):
        SERVICE_TYPES["printer3d"](id="printer3d", address="file:///etc/passwd")


def test_templates_render(app):
    data = json.loads((Path(printer3d.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            scene = app.scenes.parse_dict(app.templates_for(size, lang)["printer3d/printer3d"])
            scene.tick(0, Context(data=data), size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["printer3d/printer3d"]["name"] == "3D-Drucker"
