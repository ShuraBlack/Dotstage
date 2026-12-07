import asyncio

from dotstage.app import App
from dotstage.nodes import Context
from dotstage.services import builtin

STAT = "cpu  {busy} 0 0 {idle} 0 0 0 0 0 0\ncpu0 1 2 3 4\n"
MEMINFO = "MemTotal:        1000000 kB\nMemFree:          100000 kB\nMemAvailable:     250000 kB\n"


def test_runs_on_this_os():
    out = asyncio.run(builtin.SystemService(id="system").fetch())
    assert out["hostname"] and 0 <= out["disk"] <= 100 and "time" in out


def test_fake_proc(tmp_path, monkeypatch):
    monkeypatch.setattr(builtin, "PROC", tmp_path)
    (tmp_path / "meminfo").write_text(MEMINFO)
    (tmp_path / "uptime").write_text("7200.5 100.0\n")
    svc = builtin.SystemService(id="system")
    (tmp_path / "stat").write_text(STAT.format(busy=100, idle=300))
    first = asyncio.run(svc.fetch())
    assert first["cpu"] == 25 and first["ram"] == 75 and first["uptime_h"] == 7200.5 / 3600
    (tmp_path / "stat").write_text(STAT.format(busy=180, idle=320))  # +80 busy, +20 idle
    second = asyncio.run(svc.fetch())
    assert second["cpu"] == 80
    assert second["_history_cpu"] == [25, 80] and second["_history_ram"] == [75, 75]
    assert second["_history_cpu"] is not first["_history_cpu"]  # new list: graphs see the change
    for i in range(builtin.HISTORY + 5):
        (tmp_path / "stat").write_text(STAT.format(busy=200 + i, idle=400 + i))
        out = asyncio.run(svc.fetch())
    assert len(out["_history_cpu"]) == builtin.HISTORY and out["_history_cpu"][-1] == 50
    assert builtin.SystemService(id="other")._history == {}  # history is per instance


def test_templates_render(tmp_path):
    app = App(tmp_path, backend="preview")
    hist = [float(v) for v in range(20, 80)]
    ctx = Context(data={"system.cpu": 42.0, "system.cpu_temp": 55.2, "system.ram": 61.0, "system.disk": 30.0,
                        "system.hostname": "pyxel", "system.ip": "10.0.0.2", "system.uptime_h": 5.0,
                        "system._history_cpu": hist, "system._history_temp": hist, "system._history_ram": hist})
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            scene = app.scenes.parse_dict(app.templates_for(size, lang)["dotstage/system"])
            for f in range(3):
                scene.tick(f / 10, ctx, size)
            colors = {c for _, c in scene._layer.convert("RGB").getcolors(4096)}
            assert (0x4D, 0xD8, 0xE8) in colors  # CPU graph line
