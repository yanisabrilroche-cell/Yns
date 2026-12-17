"""Adaptateur Alpaca — compte *paper trading* (démo) uniquement.

Actions et ETF américains, et crypto (BTC_USD, ETH_USD...). L'URL de trading
est figée sur le serveur paper : aucune configuration ne permet de viser le
serveur réel (api.alpaca.markets).

Particularités :
- actions : ordre « bracket » (stop et objectif posés chez le courtier en même
  temps que l'ordre), en nombre entier d'actions, valable jusqu'à annulation ;
- crypto : Alpaca n'accepte ni bracket ni vente à découvert. Après l'achat, un
  ordre stop-limite protège la position ; l'objectif est surveillé par le bot
  à chaque cycle (voir TradingBot._managed_exits).
"""
from __future__ import annotations

import time as _time
from datetime import datetime, timedelta, timezone
from typing import Callable

import httpx

from ..instruments import asset_class
from .base import Account, Broker, Candle, OrderResult, Position, Quote

PAPER_URL = "https://paper-api.alpaca.markets"
PAPER_HOST = "paper-api.alpaca.markets"
DATA_URL = "https://data.alpaca.markets"

TIMEFRAMES = {"M5": ("5Min", timedelta(minutes=5)), "M15": ("15Min", timedelta(minutes=15)),
              "H1": ("1Hour", timedelta(hours=1)), "H4": ("4Hour", timedelta(hours=4)),
              "D": ("1Day", timedelta(days=1))}


def to_alpaca(instrument: str) -> str:
    """BTC_USD -> BTC/USD ; les actions ne changent pas."""
    return instrument.replace("_", "/")


def from_alpaca(symbol: str, asset_cls: str = "") -> str:
    """BTC/USD ou BTCUSD (positions crypto) -> BTC_USD."""
    if "/" in symbol:
        return symbol.replace("/", "_")
    if asset_cls == "crypto" and symbol.endswith("USD"):
        return f"{symbol[:-3]}_USD"
    return symbol


def _ts(s: str) -> datetime:
    s = s.replace("Z", "+00:00")
    if "." in s:  # Alpaca peut renvoyer des nanosecondes
        head, rest = s.split(".", 1)
        frac, tz = rest[:-6], rest[-6:]
        s = f"{head}.{frac[:6]}{tz}"
    return datetime.fromisoformat(s)


def _price(p: float) -> str:
    return f"{p:.2f}" if p >= 1 else f"{p:.4f}"


class AlpacaPaperBroker(Broker):
    name = "alpaca-paper"

    def __init__(self, key_id: str, secret_key: str, client: httpx.Client | None = None,
                 data_client: httpx.Client | None = None, stock_feed: str = "iex",
                 sleep: Callable[[float], None] = _time.sleep):
        if not key_id or not secret_key:
            raise ValueError("ALPACA_PAPER_KEY_ID et ALPACA_PAPER_SECRET_KEY sont requis.")
        headers = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret_key}
        self.client = client or httpx.Client(timeout=15)
        self.client.base_url = PAPER_URL
        self.client.headers.update(headers)
        self.data = data_client or httpx.Client(timeout=15)
        self.data.base_url = DATA_URL
        self.data.headers.update(headers)
        self.feed = stock_feed  # "iex" est gratuit ; "sip" demande un abonnement
        self.sleep = sleep
        self.assert_demo()

    @property
    def is_demo(self) -> bool:
        return str(self.client.base_url.host) == PAPER_HOST

    # --- HTTP -------------------------------------------------------------
    def _get(self, client: httpx.Client, path: str, **params) -> dict | list:
        r = client.get(path, params={k: v for k, v in params.items() if v is not None} or None)
        r.raise_for_status()
        return r.json()

    def _send(self, method: str, path: str, body: dict | None = None) -> dict:
        self.assert_demo()  # double vérification avant toute écriture
        r = self.client.request(method, path, json=body)
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            msg = data.get("message", data) if isinstance(data, dict) else data
            raise httpx.HTTPStatusError(f"{r.status_code}: {msg}", request=r.request, response=r)
        return data

    # --- lecture ----------------------------------------------------------
    def get_account(self) -> Account:
        a = self._get(self.client, "/v2/account")
        if a.get("trading_blocked") or a.get("account_blocked"):
            raise RuntimeError("compte Alpaca bloqué")
        n = len(self._get(self.client, "/v2/positions"))
        return Account(a.get("currency", "USD"), float(a["cash"]), float(a["equity"]), n)

    def get_quote(self, instrument: str) -> Quote:
        sym = to_alpaca(instrument)
        if asset_class(instrument) == "crypto":
            q = self._get(self.data, "/v1beta3/crypto/us/latest/quotes", symbols=sym)["quotes"][sym]
            return Quote(instrument, float(q["bp"]), float(q["ap"]), _ts(q["t"]))
        q = self._get(self.data, f"/v2/stocks/{sym}/quotes/latest", feed=self.feed)["quote"]
        bid, ask = float(q.get("bp") or 0), float(q.get("ap") or 0)
        if bid <= 0 or ask <= 0 or ask < bid:
            # Le flux IEX gratuit n'a pas toujours de cotation : on prend le dernier échange.
            t = self._get(self.data, f"/v2/stocks/{sym}/trades/latest", feed=self.feed)["trade"]
            bid = ask = float(t["p"])
            return Quote(instrument, bid, ask, _ts(t["t"]))
        return Quote(instrument, bid, ask, _ts(q["t"]))

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        tf, step = TIMEFRAMES.get(granularity, TIMEFRAMES["H1"])
        crypto = asset_class(instrument) == "crypto"
        # Les actions ne cotent que 6,5 h par jour, 5 jours sur 7 : on remonte plus loin.
        factor = 1.1 if crypto else (1.6 if granularity == "D" else 5.0)
        start = (datetime.now(timezone.utc) - step * count * factor - timedelta(days=4 if not crypto else 0))
        params = {"timeframe": tf, "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 10000}
        sym = to_alpaca(instrument)
        if crypto:
            bars = self._get(self.data, "/v1beta3/crypto/us/bars", symbols=sym, **params)["bars"].get(sym, [])
        else:
            bars = self._get(self.data, f"/v2/stocks/{sym}/bars", feed=self.feed, adjustment="all",
                             **params).get("bars") or []
        out = [Candle(_ts(b["t"]), float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), float(b.get("v", 0)))
               for b in bars]
        return out[-count:]

    def get_positions(self) -> list[Position]:
        out = []
        for p in self._get(self.client, "/v2/positions"):
            qty = abs(float(p["qty"])) * (-1 if p.get("side") == "short" else 1)
            out.append(Position(from_alpaca(p["symbol"], p.get("asset_class", "")), qty,
                                float(p["avg_entry_price"]), float(p.get("unrealized_pl") or 0)))
        return out

    def is_market_open(self, instrument: str, now: datetime | None = None) -> bool:
        if asset_class(instrument) == "crypto":
            return True
        return bool(self._get(self.client, "/v2/clock")["is_open"])  # connaît les jours fériés

    def get_instrument_info(self, instrument: str) -> dict:
        info = super().get_instrument_info(instrument)
        a = self._get(self.client, f"/v2/assets/{to_alpaca(instrument).replace('/', '')}")
        info.update({
            "tradable": bool(a.get("tradable")) and a.get("status") == "active",
            "shortable": bool(a.get("shortable")) and bool(a.get("easy_to_borrow")),
            "fractionable": bool(a.get("fractionable")),
            "bourse": a.get("exchange"),
        })
        return info

    # --- écriture ---------------------------------------------------------
    def _wait_fill(self, order_id: str, tries: int = 10) -> dict:
        o: dict = {}
        for _ in range(tries):
            o = self._get(self.client, f"/v2/orders/{order_id}")
            if o.get("status") in ("filled", "canceled", "rejected", "expired"):
                break
            self.sleep(0.5)
        return o

    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult:
        sym, side = to_alpaca(instrument), ("buy" if units > 0 else "sell")
        crypto = asset_class(instrument) == "crypto"
        try:
            if crypto:
                if units < 0:
                    return OrderResult(False, message="vente à découvert crypto impossible chez Alpaca")
                o = self._send("POST", "/v2/orders", {
                    "symbol": sym, "qty": f"{units:.8f}".rstrip("0").rstrip("."), "side": "buy",
                    "type": "market", "time_in_force": "gtc"})
                o = self._wait_fill(o["id"])
                if o.get("status") != "filled":
                    return OrderResult(False, o.get("id"), message=f"ordre crypto non rempli ({o.get('status')})", raw=o)
                qty = o.get("filled_qty") or o.get("qty")
                # Stop protecteur : stop-limite, limite 1 % sous le stop pour éviter un remplissage absurde.
                self._send("POST", "/v2/orders", {
                    "symbol": sym, "qty": qty, "side": "sell", "type": "stop_limit", "time_in_force": "gtc",
                    "stop_price": _price(stop_loss), "limit_price": _price(stop_loss * 0.99)})
                return OrderResult(True, o["id"], float(o["filled_avg_price"]),
                                   "rempli ; stop posé, objectif surveillé par le bot", o)

            body = {"symbol": sym, "qty": str(abs(int(units))), "side": side, "type": "market",
                    "time_in_force": "gtc", "stop_loss": {"stop_price": _price(stop_loss)}}
            if take_profit:
                body["order_class"] = "bracket"
                body["take_profit"] = {"limit_price": _price(take_profit)}
            else:
                body["order_class"] = "oto"
            o = self._send("POST", "/v2/orders", body)
        except httpx.HTTPStatusError as exc:
            return OrderResult(False, message=str(exc))
        if o.get("status") in ("rejected", "canceled"):
            return OrderResult(False, o.get("id"), message=o["status"], raw=o)
        price = o.get("filled_avg_price")
        return OrderResult(True, o.get("id"), float(price) if price else None, f"envoyé ({o.get('status')})", o)

    def close_position(self, instrument: str) -> OrderResult:
        sym = to_alpaca(instrument)
        try:
            # Les ordres stop / objectif réservent la quantité : on les annule d'abord.
            for o in self._get(self.client, "/v2/orders", status="open", symbols=sym):
                self._send("DELETE", f"/v2/orders/{o['id']}")
            d = self._send("DELETE", f"/v2/positions/{sym.replace('/', '')}")
        except httpx.HTTPStatusError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                return OrderResult(False, message="aucune position")
            return OrderResult(False, message=str(exc))
        return OrderResult(True, d.get("id"), message="fermeture envoyée", raw=d)


__all__ = ["AlpacaPaperBroker", "PAPER_URL", "to_alpaca", "from_alpaca"]
