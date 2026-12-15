"""Courtier simulé en mémoire (persisté sur disque) — démo par construction.

Les prix viennent d'une source fournie (par défaut une marche aléatoire
déterministe), ce qui permet de tester tout le pipeline sans compte externe.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .base import Account, Broker, Candle, OrderResult, Position, Quote

DEFAULT_PRICES = {"EUR_USD": 1.08, "GBP_USD": 1.27, "USD_JPY": 150.0, "AUD_USD": 0.66}


def random_walk_price(instrument: str, _rng: dict[str, random.Random] = {}) -> float:  # noqa: B006
    rng = _rng.setdefault(instrument, random.Random(instrument))
    base = DEFAULT_PRICES.get(instrument, 1.0)
    return round(base * (1 + rng.gauss(0, 0.001)), 5)


class PaperBroker(Broker):
    name = "paper"

    def __init__(
        self,
        starting_balance: float = 10_000.0,
        currency: str = "USD",
        price_source: Callable[[str], float] = random_walk_price,
        spread: float = 0.0001,
        state_file: Path | None = None,
    ):
        self.currency = currency
        self.price_source = price_source
        self.spread = spread
        self.state_file = state_file
        self.balance = starting_balance
        self.positions: dict[str, Position] = {}
        self.stops: dict[str, float] = {}
        self._next_id = 1
        self._load()

    @property
    def is_demo(self) -> bool:
        return True

    # --- persistance ------------------------------------------------------
    def _load(self) -> None:
        if self.state_file and self.state_file.exists():
            d = json.loads(self.state_file.read_text())
            self.balance = d["balance"]
            self.positions = {k: Position(**v) for k, v in d["positions"].items()}
            self.stops = d.get("stops", {})
            self._next_id = d.get("next_id", 1)

    def _save(self) -> None:
        if self.state_file:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps({
                "balance": self.balance,
                "positions": {k: vars(v) for k, v in self.positions.items()},
                "stops": self.stops,
                "next_id": self._next_id,
            }, indent=2))

    # --- lecture ----------------------------------------------------------
    def get_quote(self, instrument: str) -> Quote:
        mid = self.price_source(instrument)
        half = self.spread * (100 if "JPY" in instrument else 1) / 2
        return Quote(instrument, round(mid - half, 5), round(mid + half, 5), datetime.now(timezone.utc))

    def _pnl(self, p: Position, q: Quote) -> float:
        exit_price = q.bid if p.units > 0 else q.ask
        pnl_quote = (exit_price - p.avg_price) * p.units
        return pnl_quote / q.mid if self.currency == p.instrument.split("_")[0] else pnl_quote

    def _check_stops(self) -> None:
        for inst in list(self.positions):
            p, stop = self.positions[inst], self.stops.get(inst)
            if stop is None:
                continue
            q = self.get_quote(inst)
            if (p.units > 0 and q.bid <= stop) or (p.units < 0 and q.ask >= stop):
                self.close_position(inst)

    def get_account(self) -> Account:
        self._check_stops()
        upl = sum(self._pnl(p, self.get_quote(p.instrument)) for p in self.positions.values())
        return Account(self.currency, round(self.balance, 2), round(self.balance + upl, 2), len(self.positions))

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        out = []
        for i in range(count, 0, -1):
            o, c = self.price_source(instrument), self.price_source(instrument)
            out.append(Candle(now - timedelta(hours=i), o, max(o, c) * 1.0005, min(o, c) * 0.9995, c))
        return out

    def get_positions(self) -> list[Position]:
        self._check_stops()
        out = []
        for p in self.positions.values():
            out.append(Position(p.instrument, p.units, p.avg_price, round(self._pnl(p, self.get_quote(p.instrument)), 2)))
        return out

    # --- écriture ---------------------------------------------------------
    def place_market_order(self, instrument: str, units: float, stop_loss: float) -> OrderResult:
        if units == 0:
            return OrderResult(False, message="taille nulle")
        q = self.get_quote(instrument)
        price = q.ask if units > 0 else q.bid
        if instrument in self.positions:
            return OrderResult(False, message="position déjà ouverte sur cet instrument (simulateur)")
        self.positions[instrument] = Position(instrument, units, price)
        self.stops[instrument] = stop_loss
        oid = str(self._next_id)
        self._next_id += 1
        self._save()
        return OrderResult(True, oid, price, "rempli (simulé)")

    def close_position(self, instrument: str) -> OrderResult:
        p = self.positions.pop(instrument, None)
        self.stops.pop(instrument, None)
        if p is None:
            return OrderResult(False, message="aucune position")
        q = self.get_quote(instrument)
        pnl = self._pnl(p, q)
        self.balance += pnl
        self._save()
        return OrderResult(True, fill_price=q.bid if p.units > 0 else q.ask, message=f"fermée, P&L {pnl:.2f}")
