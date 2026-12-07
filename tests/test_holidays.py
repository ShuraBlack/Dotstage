import asyncio
import datetime as dt
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import holidays
from dotstage.mods_builtin.holidays import upcoming, values
from dotstage.services import SERVICE_TYPES


def _h(date, name, counties=None):  # trimmed entry of date.nager.at/api/v3/PublicHolidays/<year>/DE
    return {"date": date, "localName": name, "name": name, "countryCode": "DE", "fixed": False,
            "global": counties is None, "counties": counties, "launchYear": None, "types": ["Public"]}


Y2026 = [_h("2026-01-01", "Neujahr"), _h("2026-01-06", "Heilige Drei Könige", ["DE-BW", "DE-BY", "DE-ST"]),
         _h("2026-11-01", "Allerheiligen", ["DE-BW", "DE-BY", "DE-NW", "DE-RP", "DE-SL"]),
         _h("2026-11-18", "Buß- und Bettag", ["DE-SN"]),
         _h("2026-12-25", "Erster Weihnachtstag"), _h("2026-12-26", "Zweiter Weihnachtstag")]
Y2027 = [_h("2027-01-01", "Neujahr"), _h("2027-01-06", "Heilige Drei Könige", ["DE-BW", "DE-BY", "DE-ST"]),
         _h("2027-03-26", "Karfreitag")]


def test_subdivision_filter():
    today = dt.date(2026, 10, 1)
    assert [n for _, n in upcoming(Y2026, "DE", today)] == ["Erster Weihnachtstag", "Zweiter Weihnachtstag"]
    assert [n for _, n in upcoming(Y2026, "DE-BY", today)] == [
        "Allerheiligen", "Erster Weihnachtstag", "Zweiter Weihnachtstag"]
    assert upcoming(Y2026, "DE-SN", today)[0][1] == "Buß- und Bettag"
    assert upcoming([{"date": "broken"}, {"localName": "x"}], "DE", today) == []


def test_values():
    out = values(Y2026, "DE", dt.date(2026, 12, 6), "en", 5)
    assert (out["name"], out["date"], out["days"], out["is_today"]) == ("Erster Weihnachtstag", "2026-12-25", 19, False)
    assert out["countdown"] == "in 19 days" and out["when"] == "Fri 12/25" and out["count"] == 2
    assert out["_items"][1] == {"name": "Zweiter Weihnachtstag", "date": "2026-12-26", "when": "Sat 12/26",
                                "short": "12/26", "days": 20}
    assert [i["name"] for i in out["_later"]] == ["Zweiter Weihnachtstag"]

    out = values(Y2026, "DE", dt.date(2026, 12, 25), "de", 5)
    assert out["is_today"] and out["countdown"] == "Heute" and out["when"] == "Heute"
    assert values(Y2026, "DE", dt.date(2026, 12, 24), "de", 5)["countdown"] == "Morgen"
    assert values(Y2026, "DE", dt.date(2026, 12, 6), "de", 5)["_items"][0]["short"] == "25.12."

    empty = values([], "DE", dt.date(2026, 12, 6), "en", 5)
    assert (empty["name"], empty["count"], empty["is_today"], empty["countdown"]) == ("", 0, False, "")


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["holidays"].loaded, app.mods.mods["holidays"].error
    return app


def _today(monkeypatch, day):
    class FakeDate(dt.date):
        @classmethod
        def today(cls):
            return cls(*day)

    monkeypatch.setattr(holidays.dt, "date", FakeDate)


def test_fetch_year_rollover_and_cache(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        return Y2027 if url.endswith("/2027/DE") else Y2026

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["holidays"](id="holidays", region=" de-by ", max_holidays=3)
    assert svc.region == "DE-BY"

    _today(monkeypatch, (2026, 12, 27))
    out = asyncio.run(svc.fetch())
    assert calls == ["https://date.nager.at/api/v3/PublicHolidays/2026/DE",
                     "https://date.nager.at/api/v3/PublicHolidays/2027/DE"]
    assert (out["name"], out["date"], out["days"]) == ("Neujahr", "2027-01-01", 5)
    assert [i["name"] for i in out["_items"]] == ["Neujahr", "Heilige Drei Könige", "Karfreitag"]

    asyncio.run(svc.fetch())
    assert len(calls) == 2  # cached for the day

    _today(monkeypatch, (2027, 1, 2))
    out = asyncio.run(svc.fetch())
    assert calls[2:] == ["https://date.nager.at/api/v3/PublicHolidays/2027/DE",
                         "https://date.nager.at/api/v3/PublicHolidays/2028/DE"]  # 2027 alone has < 3 left
    assert out["name"] == "Heilige Drei Könige"

    _today(monkeypatch, (2026, 3, 1))
    calls.clear()
    asyncio.run(SERVICE_TYPES["holidays"](id="holidays", region="DE", max_holidays=1).fetch())
    assert calls == ["https://date.nager.at/api/v3/PublicHolidays/2026/DE"]  # enough left this year


@pytest.mark.parametrize("bad", ["Germany", "DE-", "D", "DE/../x", "DE-BY?x=1", "DE-ABCD"])
def test_region_is_validated(bad):
    with pytest.raises(ValidationError):
        SERVICE_TYPES["holidays"](id="holidays", region=bad)


def test_templates_render(app):
    data = json.loads((Path(holidays.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    ctx = app.ctx
    ctx.data.update(data)
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("holidays/")}
            assert set(tpls) == {"holidays/holiday"}
            scene = app.scenes.parse_dict(tpls["holidays/holiday"])
            scene.tick(0, ctx, size)
            assert scene._layer.getbbox()
    assert app.templates_for((64, 32), "de")["holidays/holiday"]["name"] == "Nächster Feiertag"
