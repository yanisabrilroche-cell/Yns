"""Adaptateur OANDA v20 — environnement *practice* (démo) uniquement.

L'URL de l'API est figée sur le serveur de démo : il n'existe aucun moyen de
configuration pour viser le serveur réel (api-fxtrade).
"""
from __future__ import annotations

from datetime import datetime

import httpx

from .base import Account, Broker, Candle, LiveAccountRefused, OrderResult, Position, Quote

PRACTICE_URL = "https://api-fxpractice.oanda.com/v3"
LIVE_HOST_MARKER = "fxtrade"


def _ts(s: str) -> datetime:
    # OANDA renvoie des nanosecondes : "2024-01-02T03:04:05.123456789Z"
    s = s.rstrip("Z")
    if "." in s:
        head, frac = s.split(".")
        s = f"{head}.{frac[:6]}"
    return datetime.fromisoformat(s + "+00:00")


def _fmt_price(instrument: str, price: float) -> str:
    return f"{price:.3f}" if "JPY" in instrument else f"{price:.5f}"


class OandaPracticeBroker(Broker):
    name = "oanda-practice"

    def __init__(self, token: str, account_id: str, client: httpx.Client | None = None):
        if not token or not account_id:
            raise ValueError("OANDA_PRACTICE_TOKEN et OANDA_PRACTICE_ACCOUNT_ID sont requis.")
        self.account_id = account_id
        self.client = client or httpx.Client(timeout=15)
        self.client.base_url = PRACTICE_URL
        self.client.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        self.assert_demo()

    @property
    def is_demo(self) -> bool:
        host = str(self.client.base_url.host)
        return host == "api-fxpractice.oanda.com" and LIVE_HOST_MARKER not in host

    def _get(self, path: str, **params) -> dict:
        r = self.client.get(path, params=params or None)
        r.raise_for_status()
        return r.json()

    def _send(self, method: str, path: str, body: dict) -> dict:
        self.assert_demo()  # double vérification avant toute écriture
        r = self.client.request(method, path, json=body)
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            raise httpx.HTTPStatusError(f"{r.status_code}: {data}", request=r.request, response=r)
        return data

    # --- lecture ----------------------------------------------------------
    def get_account(self) -> Account:
        a = self._get(f"/accounts/{self.account_id}/summary")["account"]
        return Account(a["currency"], float(a["balance"]), float(a["NAV"]), int(a.get("openPositionCount", 0)))

    def get_quote(self, instrument: str) -> Quote:
        p = self._get(f"/accounts/{self.account_id}/pricing", instruments=instrument)["prices"][0]
        return Quote(instrument, float(p["bids"][0]["price"]), float(p["asks"][0]["price"]), _ts(p["time"]))

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        d = self._get(f"/instruments/{instrument}/candles", granularity=granularity, count=count, price="M")
        return [
            Candle(_ts(c["time"]), float(c["mid"]["o"]), float(c["mid"]["h"]), float(c["mid"]["l"]), float(c["mid"]["c"]),
                   float(c.get("volume", 0)))
            for c in d["candles"] if c.get("complete", True)
        ]

    def get_positions(self) -> list[Position]:
        out = []
        for p in self._get(f"/accounts/{self.account_id}/openPositions")["positions"]:
            for side in ("long", "short"):
                units = float(p[side]["units"])
                if units:
                    out.append(Position(p["instrument"], units, float(p[side].get("averagePrice", 0)),
                                        float(p[side].get("unrealizedPL", 0))))
        return out

    # --- écriture ---------------------------------------------------------
    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult:
        body = {"order": {
            "type": "MARKET", "instrument": instrument, "units": str(int(units)),
            "timeInForce": "FOK", "positionFill": "DEFAULT",
            "stopLossOnFill": {"price": _fmt_price(instrument, stop_loss), "timeInForce": "GTC"},
        }}
        if take_profit:
            body["order"]["takeProfitOnFill"] = {"price": _fmt_price(instrument, take_profit), "timeInForce": "GTC"}
        try:
            d = self._send("POST", f"/accounts/{self.account_id}/orders", body)
        except httpx.HTTPStatusError as exc:
            return OrderResult(False, message=str(exc))
        fill = d.get("orderFillTransaction")
        if not fill:
            reason = (d.get("orderCancelTransaction") or {}).get("reason", "non rempli")
            return OrderResult(False, message=reason, raw=d)
        return OrderResult(True, fill.get("orderID"), float(fill["price"]), "rempli", d)

    def close_position(self, instrument: str) -> OrderResult:
        pos = [p for p in self.get_positions() if p.instrument == instrument]
        if not pos:
            return OrderResult(False, message="aucune position")
        body = {"longUnits": "ALL"} if pos[0].units > 0 else {"shortUnits": "ALL"}
        try:
            d = self._send("PUT", f"/accounts/{self.account_id}/positions/{instrument}/close", body)
        except httpx.HTTPStatusError as exc:
            return OrderResult(False, message=str(exc))
        return OrderResult(True, message="fermée", raw=d)


__all__ = ["OandaPracticeBroker", "LiveAccountRefused", "PRACTICE_URL"]
