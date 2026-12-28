import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import solar
from dotstage.mods_builtin.solar import fronius, opendtu, shelly, shelly_gen1
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# OpenDTU /api/livedata/status (two inverters, shortened)
OPENDTU = {
    "inverters": [
        {"serial": "116181234567", "name": "HM-800", "order": 0, "data_age": 4, "poll_enabled": True,
         "reachable": True, "producing": True, "limit_relative": 100, "limit_absolute": 800,
         "events": 0},
        {"serial": "114182345678", "name": "HM-300", "order": 1, "data_age": 6, "poll_enabled": True,
         "reachable": True, "producing": True, "limit_relative": 100, "limit_absolute": 300,
         "events": 0}],
    "total": {"Power": {"v": 612.4, "u": "W", "d": 1}, "YieldDay": {"v": 3418, "u": "Wh", "d": 0},
              "YieldTotal": {"v": 1874.357, "u": "kWh", "d": 3}},
    "hints": {"time_sync": False, "radio_problem": False, "default_password": False},
}
# Fronius Symo GEN24 with a battery: GetPowerFlowRealtimeData.fcgi (no daily counter on GEN24)
FRONIUS = {
    "Body": {"Data": {
        "Inverters": {"1": {"Battery_Mode": "normal", "DT": 1, "E_Day": None, "E_Total": 6283560.0,
                            "E_Year": None, "P": 2310.5, "SOC": 84.2}},
        "Site": {"BackupMode": False, "BatteryStandby": False, "E_Day": None, "E_Total": None,
                 "E_Year": None, "Meter_Location": "grid", "Mode": "bidirectional", "P_Akku": -420.3,
                 "P_Grid": -1245.8, "P_Load": -1064.7, "P_PV": 2730.9, "rel_Autonomy": 100.0,
                 "rel_SelfConsumption": 54.4},
        "Version": "12"}},
    "Head": {"RequestArguments": {}, "Status": {"Code": 0, "Reason": "", "UserMessage": ""},
             "Timestamp": "2026-06-13T14:02:11+00:00"},
}
# Fronius Primo (older Datamanager) at night without a meter: P_PV and P_Grid empty
FRONIUS_NIGHT = {"Body": {"Data": {
    "Inverters": {"1": {"DT": 76, "E_Day": 5341, "E_Total": 12345678, "E_Year": 2345678.5, "P": 0}},
    "Site": {"E_Day": 5341, "E_Total": 12345678, "E_Year": 2345678.5, "Meter_Location": "unknown",
             "Mode": "produce-only", "P_Akku": None, "P_Grid": None, "P_Load": None, "P_PV": None},
    "Version": "12"}}}
# Shelly Plus Plug S /rpc/Shelly.GetStatus (shortened)
SHELLY = {
    "ble": {}, "cloud": {"connected": False}, "mqtt": {"connected": False},
    "switch:0": {"id": 0, "source": "init", "output": True, "apower": -583.2, "voltage": 231.4,
                 "current": 2.531, "aenergy": {"total": 1210.4, "by_minute": [9612, 9705, 9688],
                                               "minute_ts": 1781355720},
                 "ret_aenergy": {"total": 412873.9}, "temperature": {"tC": 38.1, "tF": 100.6}},
    "sys": {"mac": "A0B1C2D3E4F5", "uptime": 812345},
}
# Shelly EM Gen3 (em1 + em1data components)
SHELLY_EM1 = {"em1:0": {"id": 0, "current": 2.5, "voltage": 230.2, "act_power": 575.0, "aprt_power": 579.1, "pf": 0.99},
              "em1data:0": {"id": 0, "total_act_energy": 98765.4, "total_act_ret_energy": 12.0}}
# Shelly Plug S (Gen1) /status: total in watt-minutes
SHELLY_GEN1 = {"relays": [{"ison": True, "has_timer": False, "overpower": False}],
               "meters": [{"power": 598.43, "overpower": 0.0, "is_valid": True, "timestamp": 1781355780,
                           "counters": [601.2, 597.8, 599.1], "total": 24123456}],
               "temperature": 41.2, "overtemperature": False}
# Shelly EM (Gen1) /status: emeters in Wh
SHELLY_EM_GEN1 = {"emeters": [{"power": -560.1, "reactive": 12.3, "voltage": 229.8, "is_valid": True,
                               "total": 1534.2, "total_returned": 402311.8},
                              {"power": 0.0, "reactive": 0.0, "voltage": 229.8, "is_valid": True,
                               "total": 0.0, "total_returned": 0.0}]}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["solar"].loaded, app.mods.mods["solar"].error
    return app


def test_opendtu():
    assert opendtu(OPENDTU) == {"power": 612.4, "energy_today": 3.418, "energy_total": 1874.357}
    with pytest.raises(ValueError, match="OpenDTU"):
        opendtu({"inverters": []})


def test_fronius():
    out = fronius(FRONIUS)
    assert out == {"power": 2730.9, "energy_today": None, "energy_total": 6283.56, "grid": -1245.8,
                   "load": 1064.7, "battery": 84.2}
    assert fronius(FRONIUS_NIGHT) == {"power": 0.0, "energy_today": 5.341, "energy_total": 12345.678,
                                      "grid": None, "load": None, "battery": None}
    with pytest.raises(ValueError, match="Fronius"):
        fronius({"Head": {"Status": {"Code": 8}}})


def test_shelly():
    assert shelly(SHELLY) == {"power": 583.2, "energy_total": pytest.approx(412.8739)}
    assert shelly(SHELLY_EM1) == {"power": 575.0, "energy_total": pytest.approx(98.7654)}
    assert shelly_gen1(SHELLY_GEN1) == {"power": 598.43, "energy_total": pytest.approx(402.0576)}
    assert shelly_gen1(SHELLY_EM_GEN1) == {"power": 560.1, "energy_total": pytest.approx(402.3118)}
    with pytest.raises(ValueError, match="no power meter"):
        shelly({"switch:0": {"id": 0, "output": True}})  # a Shelly 1 without metering
    with pytest.raises(ValueError, match="no power meter"):
        shelly_gen1({"relays": [{"ison": True}]})


def test_service_fetch(app, monkeypatch):
    calls, answers = [], {"opendtu": OPENDTU, "fronius": FRONIUS, "shelly": SHELLY}

    async def fake_get_json(url, headers=None, timeout=10, verify=True):
        calls.append((url, headers))
        return answers[source]

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    source = "opendtu"
    svc = SERVICE_TYPES["solar"](id="solar", address="http://192.168.1.60/", user="admin", password="secret")
    out = asyncio.run(svc.fetch())
    assert calls == [("http://192.168.1.60/api/livedata/status", {"Authorization": "Basic YWRtaW46c2VjcmV0"})]
    assert out == {"power": 612, "producing": True, "percent": 76, "energy_today": 3.42, "energy_total": 1874.36,
                   "_history": [612]}

    source = "fronius"  # GEN24: today counts from the first reading, grid/load/battery whole numbers
    svc = SERVICE_TYPES["solar"](id="solar", source="fronius", peak=5000)
    out = asyncio.run(svc.fetch())
    assert calls[-1] == ("http://192.168.1.50/solar_api/v1/GetPowerFlowRealtimeData.fcgi", {})
    assert out["energy_today"] == 0 and (out["grid"], out["load"], out["battery"], out["percent"]) == (-1246, 1065, 84, 55)
    FRONIUS["Body"]["Data"]["Inverters"]["1"]["E_Total"] += 1500
    try:
        assert asyncio.run(svc.fetch())["energy_today"] == 1.5
    finally:
        FRONIUS["Body"]["Data"]["Inverters"]["1"]["E_Total"] -= 1500

    source = "shelly"  # missing values are left out
    out = asyncio.run(SERVICE_TYPES["solar"](id="solar", source="shelly").fetch())
    assert calls[-1][0] == "http://192.168.1.50/rpc/Shelly.GetStatus" and "grid" not in out and out["power"] == 583


def test_history(app, monkeypatch):
    now = [36000.0]
    # the loaded mod is its own module (see ModManager._load)
    monkeypatch.setattr(sys.modules["dotstage_mods.solar"], "time", SimpleNamespace(time=lambda: now[0]))
    power = [100.0]

    async def fake_get_json(url, headers=None, timeout=10, verify=True):
        return {"total": {"Power": {"v": power[0], "u": "W"}}}

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["solar"](id="solar")
    for t, p in ((36000, 100), (36300, 150), (36600, 200), (37200, 0)):  # the 2nd replaces the 1st
        now[0], power[0] = t, p
        out = asyncio.run(svc.fetch())
    assert out["_history"] == [150, 200, 0] and not out["producing"] and "energy_today" not in out


def test_templates_render(app):
    demo = json.loads((Path(solar.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("solar/")}
            assert set(tpls) == {"solar/solar", "solar/solar-now"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()


def test_today_counts_from_the_last_reading_of_yesterday(app, monkeypatch):
    from datetime import date

    day, total = [date(2026, 6, 1)], [100.0]

    class FakeDate(date):
        @classmethod
        def today(cls):
            return day[0]

    monkeypatch.setattr(sys.modules["dotstage_mods.solar"], "date", FakeDate)

    async def fake_get_json(url, headers=None, timeout=10, verify=True):
        return {"switch:0": {"apower": 5, "aenergy": {"total": total[0] * 1000}}}

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["solar"](id="solar", source="shelly")

    def today(d: int, kwh: float) -> float:
        day[0], total[0] = date(2026, 6, d), kwh
        return asyncio.run(svc.fetch())["energy_today"]

    assert today(1, 100) == 0 and today(1, 103) == 3
    assert today(2, 103.9) == 0.9  # the display was off until 10:00
    assert today(5, 115) == 0  # off for days: only what is certain
