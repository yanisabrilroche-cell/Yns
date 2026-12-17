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

from ..instruments import asset_class, quote_to_account_rate
from .base import Account, Broker, Candle, OrderResult, Position, Quote

GRANULARITY_STEP = {"M5": timedelta(minutes=5), "M15": timedelta(minutes=15), "H1": timedelta(hours=1),
                    "H4": timedelta(hours=4), "D": timedelta(days=1)}

DEFAULT_PRICES = {"EUR_USD": 1.08, "GBP_USD": 1.27, "USD_JPY": 150.0, "AUD_USD": 0.66,
                  "XAU_USD": 2650.0, "XAG_USD": 31.0, "BTC_USD": 95_000.0, "ETH_USD": 3_500.0}
DEFAULT_STOCK_PRICE = 100.0  # toute action inconnue démarre à 100 $


def random_walk_price(instrument: str, _rng: dict[str, random.Random] = {}) -> float:  # noqa: B006
    rng = _rng.setdefault(instrument, random.Random(instrument))
    base = DEFAULT_PRICES.get(instrument, DEFAULT_STOCK_PRICE if "_" not in instrument else 1.0)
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
        self.targets: dict[str, float] = {}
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
            self.targets = d.get("targets", {})
            self._next_id = d.get("next_id", 1)

    def _save(self) -> None:
        if self.state_file:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps({
                "balance": self.balance,
                "positions": {k: vars(v) for k, v in self.positions.items()},
                "stops": self.stops,
                "targets": self.targets,
                "next_id": self._next_id,
            }, indent=2))

    # --- lecture ----------------------------------------------------------
    def get_quote(self, instrument: str) -> Quote:
        mid = self.price_source(instrument)
        if asset_class(instrument) == "forex":
            half = self.spread * (100 if "JPY" in instrument else 1) / 2
        else:
            half = mid * 0.0001  # écart de 0,02 % pour l'or, la crypto et les actions
        return Quote(instrument, round(mid - half, 5), round(mid + half, 5), datetime.now(timezone.utc))

    def _pnl(self, p: Position, q: Quote) -> float:
        exit_price = q.bid if p.units > 0 else q.ask
        pnl_quote = (exit_price - p.avg_price) * p.units
        rate = quote_to_account_rate(p.instrument, self.currency, q.mid)
        return pnl_quote * (rate if rate is not None else 1.0)

    def _check_stops(self) -> None:
        for inst in list(self.positions):
            p, stop, tp = self.positions[inst], self.stops.get(inst), self.targets.get(inst)
            q = self.get_quote(inst)
            exit_price = q.bid if p.units > 0 else q.ask
            hit_stop = stop is not None and (exit_price <= stop if p.units > 0 else exit_price >= stop)
            hit_tp = tp is not None and (exit_price >= tp if p.units > 0 else exit_price <= tp)
            if hit_stop or hit_tp:
                self.close_position(inst)

    def get_account(self) -> Account:
        self._check_stops()
        upl = sum(self._pnl(p, self.get_quote(p.instrument)) for p in self.positions.values())
        return Account(self.currency, round(self.balance, 2), round(self.balance + upl, 2), len(self.positions))

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        step = GRANULARITY_STEP.get(granularity, timedelta(hours=1))
        now = datetime.now(timezone.utc)
        origin = datetime(2000, 1, 3, tzinfo=timezone.utc)
        last = origin + ((now - origin) // step) * step  # début de la bougie en cours
        out = []
        for i in range(count, 0, -1):
            o, c = self.price_source(instrument), self.price_source(instrument)
            out.append(Candle(last - i * step, o, max(o, c) * 1.0005, min(o, c) * 0.9995, c, 1_000_000.0))
        return out

    def get_positions(self) -> list[Position]:
        self._check_stops()
        out = []
        for p in self.positions.values():
            out.append(Position(p.instrument, p.units, p.avg_price, round(self._pnl(p, self.get_quote(p.instrument)), 2)))
        return out

    # --- écriture ---------------------------------------------------------
    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult:
        if units == 0:
            return OrderResult(False, message="taille nulle")
        q = self.get_quote(instrument)
        price = q.ask if units > 0 else q.bid
        if instrument in self.positions:
            return OrderResult(False, message="position déjà ouverte sur cet instrument (simulateur)")
        self.positions[instrument] = Position(instrument, units, price)
        self.stops[instrument] = stop_loss
        if take_profit:
            self.targets[instrument] = take_profit
        oid = str(self._next_id)
        self._next_id += 1
        self._save()
        return OrderResult(True, oid, price, "rempli (simulé)")

    def close_position(self, instrument: str) -> OrderResult:
        p = self.positions.pop(instrument, None)
        self.stops.pop(instrument, None)
        self.targets.pop(instrument, None)
        if p is None:
            return OrderResult(False, message="aucune position")
        q = self.get_quote(instrument)
        pnl = self._pnl(p, q)
        self.balance += pnl
        self._save()
        return OrderResult(True, fill_price=q.bid if p.units > 0 else q.ask, message=f"fermée, P&L {pnl:.2f}")
