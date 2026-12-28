import asyncio
import json
from pathlib import Path

import pytest

from dotstage.app import App
from dotstage.mods import ModAPI
from dotstage.mods_builtin import markets
from dotstage.mods_builtin.markets import key_of, parse_coingecko, parse_yahoo
from dotstage.nodes import Context
from dotstage.services import SERVICE_TYPES

# trimmed real responses (December 2026)
COINGECKO = [
    {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "current_price": 84215.4,
     "price_change_24h": 1546.2, "price_change_percentage_24h": 1.87312,
     "sparkline_in_7d": {"price": [80000 + i * 10 for i in range(168)]},
     "last_updated": "2026-12-05T12:39:54.000Z"},
    {"id": "ethereum", "symbol": "eth", "name": "Ethereum", "current_price": 2731.12,
     "price_change_percentage_24h": -2.4311, "sparkline_in_7d": {"price": [2800.5, None, 2790.1]}},
    {"id": "broken", "current_price": None},
]


def _yahoo(symbol, price, prev, closes):
    return {"chart": {"result": [{
        "meta": {"currency": "USD", "symbol": symbol, "regularMarketPrice": price,
                 "chartPreviousClose": prev, "previousClose": prev, "dataGranularity": "15m"},
        "timestamp": [1796394600 + i * 900 for i in range(len(closes))],
        "indicators": {"quote": [{"open": closes, "close": closes, "high": closes, "low": closes,
                                  "volume": [0] * len(closes)}]},
    }], "error": None}}


@pytest.fixture
def app(tmp_path):
    app = App(tmp_path, backend="preview")
    assert app.mods.mods["markets"].loaded, app.mods.mods["markets"].error
    return app


def test_parse_coingecko():
    rows = parse_coingecko(COINGECKO)
    assert set(rows) == {"bitcoin", "ethereum"}
    btc, eth = rows["bitcoin"], rows["ethereum"]
    assert (btc["name"], btc["price"], btc["change_pct"], btc["color"]) == ("BTC", 84215.4, 1.87, markets.UP)
    assert len(btc["history"]) == 25 and btc["history"][-1] == {"price": 84215.4}  # ends at the current price
    assert eth["color"] == markets.DOWN and eth["history"] == [{"price": 2800.5}, {"price": 2790.1}, {"price": 2731.12}]
    assert parse_coingecko(None) == {} and parse_coingecko({"error": "x"}) == {}


def test_parse_yahoo():
    row = parse_yahoo(_yahoo("^GDAXI", 101.0, 100.0, [100.5, None, 101.0]), "^GDAXI")
    assert (row["name"], row["price"], row["change_pct"], row["color"]) == ("GDAXI", 101.0, 1.0, markets.UP)
    assert row["history"] == [{"price": 100.5}, {"price": 101.0}]
    assert parse_yahoo({"chart": {"result": None, "error": {"code": "Not Found"}}}, "X") is None
    assert key_of("^GDAXI") == "gdaxi" and key_of("SAP.DE") == "sap_de" and key_of("EURUSD=X") == "eurusd_x"


def test_service_fetch(app, monkeypatch):
    calls = []

    async def fake_get_json(url, headers=None, timeout=10):
        calls.append(url)
        if "coingecko" in url:
            return COINGECKO
        return _yahoo("AAPL", 345.87, 346.85, [348.2, 347.5, 345.87]) if "AAPL" in url else \
            _yahoo("SAP.DE", 230.0, 225.0, [226.0, 230.0])

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["markets"](id="markets", symbols="Bitcoin, ethereum,solana")
    assert (svc.source, svc.currency, svc.interval) == ("crypto", "eur", 300)
    out = asyncio.run(svc.fetch())
    assert calls[-1].startswith("https://api.coingecko.com/api/v3/coins/markets?vs_currency=eur"
                                "&ids=bitcoin,ethereum,solana&sparkline=true")
    assert out["count"] == 2 and out["s1_price"] == out["bitcoin_price"] == 84215.4  # solana: no data
    assert out["s2_name"] == "ETH" and out["ethereum_color"] == markets.DOWN and out["_s2"] == out["_ethereum"]

    svc = SERVICE_TYPES["markets"](id="stocks", source="stock", symbols="AAPL,SAP.DE")
    out = asyncio.run(svc.fetch())
    assert calls[-2:] == ["https://query1.finance.yahoo.com/v8/finance/chart/AAPL?range=1d&interval=15m",
                          "https://query1.finance.yahoo.com/v8/finance/chart/SAP.DE?range=1d&interval=15m"]
    assert (out["aapl_change_pct"], out["aapl_color"]) == (-0.28, markets.DOWN)
    assert (out["s2_name"], out["sap_de_price"], out["sap_de_color"]) == ("SAP.DE", 230.0, markets.UP)

    for bad in ("AAPL&x=1", "a/b", "", "a,,b"):  # symbols go into URLs
        with pytest.raises(ValueError):
            SERVICE_TYPES["markets"](id="m", symbols=bad)


def test_templates_render(app):
    demo = json.loads((Path(markets.__file__).parent / "demo.json").read_text(encoding="utf-8"))
    for size in ((64, 32), (64, 64)):
        for lang in ("en", "de"):
            tpls = {k: v for k, v in app.templates_for(size, lang).items() if k.startswith("markets/")}
            assert set(tpls) == {"markets/ticker"}
            for tpl in tpls.values():
                scene = app.scenes.parse_dict(tpl)
                scene.tick(0, Context(data=demo), size)
                assert scene._layer.getbbox()


def test_one_failing_stock_keeps_the_others_in_place(app, monkeypatch):
    down = {"AAPL"}

    async def fake_get_json(url, headers=None, timeout=10):
        if any(s in url for s in down):
            raise OSError("HTTP Error 404")
        return _yahoo("AAPL", 345.87, 346.85, []) if "AAPL" in url else _yahoo("SAP.DE", 230.0, 225.0, [])

    monkeypatch.setattr(ModAPI, "get_json", staticmethod(fake_get_json))
    svc = SERVICE_TYPES["markets"](id="stocks", source="stock", symbols="AAPL,SAP.DE")
    out = asyncio.run(svc.fetch())
    assert out["count"] == 1 and out["sap_de_price"] == 230.0 and out["failed"] == "AAPL"
    down.clear()
    assert "failed" not in asyncio.run(svc.fetch())
    down.add("AAPL")
    out = asyncio.run(svc.fetch())
    assert (out["s1_price"], out["s2_price"]) == (345.87, 230.0)  # the last known price, nobody moves up
    down.add("SAP")
    with pytest.raises(OSError):
        asyncio.run(svc.fetch())
    assert parse_yahoo({"chart": {"result": [{"meta": {"regularMarketPrice": None}}]}}, "X") is None
