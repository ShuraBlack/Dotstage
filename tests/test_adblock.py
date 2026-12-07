import asyncio
import json
import sys
from pathlib import Path
from urllib.error import HTTPError

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import adblock
from dotstage.mods_builtin.adblock import adguard, pihole5, pihole6
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES
from dotstage.services.base import dump_with_secrets

PIHOLE6 = {"queries": {"total": 18342, "blocked": 4127, "percent_blocked": 22.5, "unique_domains": 900},
           "clients": {"active": 9}, "gravity": {"domains_being_blocked": 150000}, "took": 0.002}
PIHOLE5 = {"domains_being_blocked": 150000, "dns_queries_today": 2000, "ads_blocked_today": 150,
           "ads_percentage_today": 7.5, "status": "enabled"}
ADGUARD = {"time_units": "hours", "num_dns_queries": 800, "num_blocked_filtering": 200,
           "num_replaced_safebrowsing": 1, "num_replaced_parental": 0, "avg_processing_time": 0.01}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["adblock"].loaded, app.mods.mods["adblock"].error
    return app


def test_parsers():
    assert pihole6(PIHOLE6, {"blocking": "enabled", "timer": None}) == {
        "queries": 18342, "blocked": 4127, "percent": 22.5, "enabled": True, "color": adblock.GREEN}
    assert pihole6(PIHOLE6, {"blocking": "disabled"})["color"] == adblock.RED
    assert pihole5(PIHOLE5) == {"queries": 2000, "blocked": 150, "percent": 7.5, "enabled": True,
                                "color": adblock.GREEN}
    assert adguard(ADGUARD, {"protection_enabled": False, "running": True}) == {
        "queries": 800, "blocked": 200, "percent": 25.0, "enabled": False, "color": adblock.RED}
    assert adguard({"num_dns_queries": 0}, None)["percent"] == 0.0
    with pytest.raises(ValueError, match="API token"):
        pihole5([])  # v5 answers [] to a wrong token
    with pytest.raises(ValueError):
        pihole6({"error": {}}, None)


def test_pihole6_session_is_reused_and_renewed(app, monkeypatch):
    logins, gets, expired = [], [], {"now": False}

    async def fake_post(url, payload, timeout=10, verify=True):
        logins.append((url, payload))
        return {"session": {"valid": True, "sid": f"sid{len(logins)}", "validity": 1800}}

    async def fake_get(url, headers=None, timeout=10, verify=True):
        gets.append((url, headers))
        if expired["now"] and headers == {"X-FTL-SID": "sid1"}:
            raise HTTPError(url, 401, "Unauthorized", None, None)
        return PIHOLE6 if url.endswith("summary") else {"blocking": "enabled"}

    monkeypatch.setattr(sys.modules["dotstage_mods.adblock"], "post_json", fake_post)  # the copy the app loaded
    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get))
    svc = SERVICE_TYPES["adblock"](id="adblock", address="http://pi.hole/", password="secret pw")
    assert asyncio.run(svc.fetch())["blocked"] == 4127
    asyncio.run(svc.fetch())
    assert logins == [("http://pi.hole/api/auth", {"password": "secret pw"})]  # one session for both
    assert gets[0] == ("http://pi.hole/api/stats/summary", {"X-FTL-SID": "sid1"})
    expired["now"] = True
    assert asyncio.run(svc.fetch())["queries"] == 18342 and len(logins) == 2 and gets[-1][1] == {"X-FTL-SID": "sid2"}
    assert "secret pw" not in svc.model_dump_json() and dump_with_secrets(svc)["password"] == "secret pw"

    nopw = SERVICE_TYPES["adblock"](id="adblock")  # Pi-hole without a password: no login
    gets.clear()
    asyncio.run(nopw.fetch())
    assert len(logins) == 2 and gets[0] == ("http://pi.hole/api/stats/summary", {})


def test_pihole5_and_adguard_fetch(app, monkeypatch):
    calls = []

    async def fake_get(url, headers=None, timeout=10, verify=True):
        calls.append((url, headers))
        if "api.php" in url:
            return PIHOLE5
        return ADGUARD if url.endswith("stats") else {"protection_enabled": True}

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get))
    v5 = SERVICE_TYPES["adblock"](id="adblock", blocker="pihole5", address="http://pi.hole", password="a&b")
    assert asyncio.run(v5.fetch())["blocked"] == 150
    assert calls[-1] == ("http://pi.hole/admin/api.php?summaryRaw&auth=a%26b", None)

    ag = SERVICE_TYPES["adblock"](id="adblock", blocker="adguard", address="http://192.168.1.2:3000",
                                  user="admin", password="pw")
    assert asyncio.run(ag.fetch())["percent"] == 25.0
    assert calls[-2] == ("http://192.168.1.2:3000/control/stats", {"Authorization": "Basic YWRtaW46cHc="})

    async def too_big(url, headers=None, timeout=10, verify=True):
        raise ValueError(f"response from {url} is larger than 2097152 bytes")

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(too_big))
    with pytest.raises(ValueError) as err:
        asyncio.run(v5.fetch())
    assert "a%26b" not in str(err.value) and "***" in str(err.value)  # the token never reaches the log


def test_rejects_non_http_address():
    with pytest.raises(ValueError):
        SERVICE_TYPES["adblock"](id="adblock", address="file:///etc/passwd")


def test_templates_render(app):
    data = json.loads((Path(adblock.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            scene = app.scenes.parse_dict(app.templates_for(size, lang)["adblock/adblock"])
            scene.tick(0, Context(data=data), size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["adblock/adblock"]["name"] == "Werbeblocker"
