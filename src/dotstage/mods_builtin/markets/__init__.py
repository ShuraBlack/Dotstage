"""Prices of cryptocurrencies (CoinGecko) or stocks, ETFs and indices (Yahoo Finance), no key.

One service per source: `source` "crypto" takes CoinGecko ids ("bitcoin"), "stock" takes Yahoo
symbols ("AAPL", "SAP.DE", "^GDAXI"). Data per symbol (key = symbol lowercased, other characters
as "_", e.g. "^GDAXI" -> "gdaxi"): <key>_name, <key>_price, <key>_change_pct (24 h for crypto,
since the previous close for stocks), <key>_color (green/red) and _<key> (list of {price} for a
sparkline). The same values by position: s1_name, s1_price, ..., _s1, s2_..., so templates work
with any symbols. failed = symbols without an answer (only then; their last known values stay).
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, ClassVar, Literal
from urllib.parse import quote

from pydantic import Field, PrivateAttr

COINGECKO = "https://api.coingecko.com/api/v3/coins/markets"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"
UP, DOWN = "#3ddc97", "#ff4d4d"
SYMBOL = r"[A-Za-z0-9.^=_-]{1,32}"
SPARK = 25  # crypto: CoinGecko gives 7 days hourly; the last 24 h + the current price


def key_of(symbol: str) -> str:
    """'^GDAXI' -> 'gdaxi', 'SAP.DE' -> 'sap_de', 'usd-coin' -> 'usd_coin'."""
    return re.sub(r"[^a-z0-9]+", "_", symbol.lower()).strip("_") or "x"


def _row(name: str, price: Any, change: Any, history: list) -> dict[str, Any]:
    change = round(change, 2) if isinstance(change, int | float) else 0.0
    return {"name": name, "price": price, "change_pct": change, "color": UP if change >= 0 else DOWN,
            "history": [{"price": p} for p in history if isinstance(p, int | float)]}


def parse_coingecko(payload: Any) -> dict[str, dict]:
    """/coins/markets?sparkline=true -> {id: row}."""
    out = {}
    for c in payload if isinstance(payload, list) else []:
        if isinstance(c, dict) and c.get("id") and isinstance(c.get("current_price"), int | float):
            spark = (c.get("sparkline_in_7d") or {}).get("price") or []
            out[c["id"]] = _row(str(c.get("symbol") or c["id"]).upper(), c["current_price"],
                                c.get("price_change_percentage_24h"), [*spark[1 - SPARK:], c["current_price"]])
    return out


def parse_yahoo(payload: Any, symbol: str) -> dict[str, Any] | None:
    """/v8/finance/chart/<symbol>?range=1d -> row, None without a price."""
    try:
        res = payload["chart"]["result"][0]
        meta = res["meta"]
        price = meta["regularMarketPrice"]
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(price, int | float):
        return None
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    change = (price - prev) / prev * 100 if isinstance(prev, int | float) and prev else None
    try:
        closes = res["indicators"]["quote"][0]["close"] or []
    except (KeyError, IndexError, TypeError):
        closes = []
    return _row(symbol.lstrip("^").upper(), price, change, closes)


def publish(rows: list[tuple[str, dict]]) -> dict[str, Any]:
    """[(symbol, row)] -> data keys by position, then by symbol (a symbol named "s1" wins)."""
    out: dict[str, Any] = {"count": len(rows)}
    for i, (symbol, row) in enumerate(rows, 1):
        for k in (f"s{i}", key_of(symbol)):
            out |= {f"{k}_name": row["name"], f"{k}_price": row["price"],
                    f"{k}_change_pct": row["change_pct"], f"{k}_color": row["color"],
                    f"_{k}": row["history"]}
    return out


def setup(api) -> None:
    @api.register_service("markets")
    class MarketsService(api.Service):
        """Prices with change and a sparkline per symbol; see the module docstring for the keys."""

        help: ClassVar = {
            "en": 'Prices of cryptocurrencies from [CoinGecko](https://www.coingecko.com) or of '
              'stocks, ETFs and indices from Yahoo Finance, free and without an API key.\n\n- '
              '**Source** *crypto*: **Symbols** are CoinGecko ids, e.g. `bitcoin,ethereum,solana` '
              '(the id is in the address of the coin\'s page). Prices in **Currency**, change over '
              '24 h.\n- **Source** *stock*: Yahoo symbols, e.g. `AAPL,SAP.DE,^GDAXI,EURUSD=X` '
              '(search on [finance.yahoo.com](https://finance.yahoo.com)). Prices in the '
              'exchange\'s currency, change since the previous close.\n\nFor both, create one '
              'service each (e.g. IDs `crypto` and `stocks`). Values per symbol, written in '
              'lowercase with `_` for other characters: `{markets.bitcoin_price}`, '
              '`{markets.bitcoin_change_pct}`, `{markets.bitcoin_color}` and the list '
              '`markets._bitcoin` for a `graph` (field `price`). The same values by position: '
              '`{markets.s1_price}`, `markets._s1`, ... Give the service the ID `markets` to use '
              'the template **Ticker**.',
            "de": 'Kurse von Kryptowährungen über [CoinGecko](https://www.coingecko.com) oder von '
              'Aktien, ETFs und Indizes über Yahoo Finance, kostenlos und ohne API-Key.\n\n- '
              '**Quelle** *crypto*: **Symbole** sind CoinGecko-IDs, z. B. `bitcoin,ethereum,solana` '
              '(die ID steht in der Adresse der Coin-Seite). Preise in **Währung**, Änderung über '
              '24 h.\n- **Quelle** *stock*: Yahoo-Symbole, z. B. `AAPL,SAP.DE,^GDAXI,EURUSD=X` '
              '(Suche auf [finance.yahoo.com](https://finance.yahoo.com)). Preise in der Währung '
              'der Börse, Änderung seit dem letzten Schlusskurs.\n\nFür beides je einen Dienst '
              'anlegen (z. B. IDs `crypto` und `stocks`). Werte pro Symbol, kleingeschrieben und mit '
              '`_` für andere Zeichen: `{markets.bitcoin_price}`, `{markets.bitcoin_change_pct}`, '
              '`{markets.bitcoin_color}` und die Liste `markets._bitcoin` für einen `graph` (Feld '
              '`price`). Dieselben Werte nach Position: `{markets.s1_price}`, `markets._s1`, ... '
              'Mit der ID `markets` passt die Vorlage **Ticker**.',
        }

        source: Literal["crypto", "stock"] = Field("crypto", description="crypto: CoinGecko ids, stock: Yahoo symbols")
        symbols: str = Field("bitcoin,ethereum", pattern=rf"^\s*{SYMBOL}(\s*,\s*{SYMBOL})*\s*$",
                             description="comma-separated")
        currency: str = Field("eur", pattern=r"^[a-zA-Z]{3,5}$", description="crypto only, e.g. eur, usd")
        interval: float = Field(300, ge=60)  # CoinGecko's free API allows only a few calls a minute

        _last: dict[str, dict] = PrivateAttr(default_factory=dict)  # symbol -> its row at the last success

        async def fetch(self) -> dict[str, Any]:
            failed = {}
            symbols = [s.strip() for s in self.symbols.split(",")]
            if self.source == "crypto":
                ids = quote(",".join(s.lower() for s in symbols), safe=",")
                data = await api.get_json(f"{COINGECKO}?vs_currency={self.currency.lower()}&ids={ids}"
                                          "&sparkline=true&price_change_percentage=24h")
                found = parse_coingecko(data)
                rows = [(s, found[s.lower()]) for s in symbols if s.lower() in found]
            else:
                # Yahoo answers the plain "Dotstage/x" User-Agent of get_json; no cookie/crumb needed
                payloads = await asyncio.gather(*(
                    api.get_json(f"{YAHOO}{quote(s, safe='')}?range=1d&interval=15m") for s in symbols),
                    return_exceptions=True)
                for s, p in zip(symbols, payloads, strict=True):
                    if isinstance(p, Exception):
                        failed[s] = p
                    elif row := parse_yahoo(p, s):
                        self._last[s] = row
                if len(failed) == len(symbols):
                    raise next(iter(failed.values()))
                for s, exc in failed.items():
                    api.log.warning("%s: no prices for %s: %s", self.id, s, exc)
                # the last known row of a failed symbol keeps the others at their position
                rows = [(s, self._last[s]) for s in symbols if s in self._last]
            if not rows:
                raise ValueError(f"no prices for {self.symbols}")
            return publish(rows) | ({"failed": ", ".join(failed)} if failed else {})
