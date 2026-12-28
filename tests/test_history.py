import asyncio
import json
import sys
import time
from types import SimpleNamespace

import pytest

from dotstage.app import App
from dotstage.mods_builtin.history import POINTS, SLOT, WEEK, Recorder, curve
from dotstage.nodes.charts import Graph
from dotstage.services import SERVICE_TYPES


@pytest.fixture
def clock(monkeypatch):
    now = SimpleNamespace(now=1_800_000_000.0)
    monkeypatch.setattr(time, "time", lambda: now.now)
    return now


def start(tmp_path, **config):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["history"].loaded, app.mods.mods["history"].error
    return app, SERVICE_TYPES["history"](id="history", **config)


def test_curve():
    assert curve([[100, 1.0], [101, 2.0], [103, 4.0]], 104, 8) == [1, 2, 2, 4, 4]  # gaps keep the last value
    assert curve([[90, 9.0], [103, 4.0]], 104, 1) == [9, 9, 4, 4]  # starts in a gap: the value before it
    assert curve([[90, 9.0]], 104, 1) == [9] * 4 and curve([[103, 4.0]], 104, 1) == [4, 4]
    day = [[s, float(s)] for s in range(960, 1056)]
    out = curve(day, 1055, 24)
    assert len(out) == POINTS and out[0] == 961 and out[-1] == 1054  # averages of 45 minutes
    assert all(len(curve(day, 1055, h)) <= POINTS for h in range(1, 169))


def test_records_and_survives_a_restart(tmp_path, clock):
    app, svc = start(tmp_path, values={"temp": "weather.temp", "same": "{weather.temp}", "no": "weather.text"})
    assert asyncio.run(svc.fetch()) == {}  # no data yet
    app.ctx.data |= {"weather.temp": 10, "weather.text": "sunny"}
    asyncio.run(svc.fetch())
    app.ctx.data["weather.temp"] = "13"  # numeric text counts, both make one average
    assert asyncio.run(svc.fetch()) == {"_temp": [11.5], "_same": [11.5]}
    clock.now += SLOT
    app.ctx.data["weather.temp"] = 20
    asyncio.run(svc.fetch())

    clock.now += SLOT
    _, svc = start(tmp_path, values={"renamed": "weather.temp"}, hours=8)  # new process, other name, no data yet
    out = asyncio.run(svc.fetch())
    assert out == {"_renamed": [11.5, 20, 20]}
    graph = Graph(key="history._renamed")
    graph.update(0, SimpleNamespace(data={"history._renamed": out["_renamed"]}))
    assert graph._series == (11.5, 20, 20)


def test_writes_once_per_slot_and_forgets_after_a_week(tmp_path, clock, monkeypatch):
    app, svc = start(tmp_path, values={"temp": "weather.temp"})
    writes = []
    monkeypatch.setattr(sys.modules["dotstage_mods.history"], "write_atomic",
                        lambda path, data, mode: writes.append(json.loads(data)))
    app.ctx.data["weather.temp"] = 1
    for _ in range(30):  # 30 minutes
        asyncio.run(svc.fetch())
        clock.now += 60
    assert len(writes) in (2, 3)
    clock.now += (WEEK + 1) * SLOT
    app.ctx.data.clear()
    asyncio.run(svc.fetch())
    assert writes[-1] == {}


def test_clock_behind_and_broken_file(tmp_path):
    rec = Recorder(tmp_path / "none.json")
    rec.add("x", 1, 50)
    rec.add("x", 9, 40)  # before the time is synced
    assert rec.series == {"x": [[50, 1]]}
    folder = tmp_path / "mod-data" / "history"
    folder.mkdir(parents=True)
    (folder / "values.json").write_text("{oops")
    _, svc = start(tmp_path, values={"temp": "weather.temp"})
    assert asyncio.run(svc.fetch()) == {}
    assert (folder / "values.broken").exists()


@pytest.mark.parametrize("values", [{"a b": "weather.temp"}, {"temp": ""}, {"temp": "a - b"}])
def test_rejects_bad_values(tmp_path, values):
    with pytest.raises(ValueError):
        start(tmp_path, values=values)
