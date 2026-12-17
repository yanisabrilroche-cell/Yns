"""Courtier « mixte » : chaque instrument part vers le courtier qui le traite.

Forex et métaux -> courtier forex (OANDA démo) ;
actions, ETF et crypto -> courtier actions (Alpaca paper).

Le compte présenté au garde-fou est la somme des deux comptes : le risque
d'un trade est donc mesuré en % de la valeur totale.
"""
from __future__ import annotations

from datetime import datetime

from ..instruments import asset_class
from .base import Account, Broker, Candle, OrderResult, Position, Quote


class RoutedBroker(Broker):
    name = "mixte"

    def __init__(self, fx: Broker, stocks: Broker):
        self.fx, self.stocks = fx, stocks

    def route(self, instrument: str) -> Broker:
        return self.stocks if asset_class(instrument) in ("action", "crypto") else self.fx

    @property
    def is_demo(self) -> bool:
        return self.fx.is_demo and self.stocks.is_demo

    def assert_demo(self) -> None:
        self.fx.assert_demo()
        self.stocks.assert_demo()

    def get_account(self) -> Account:
        a, b = self.fx.get_account(), self.stocks.get_account()
        if a.currency != b.currency:
            raise RuntimeError(f"devises de compte différentes ({a.currency} / {b.currency}) : "
                               "risque non additionnable")
        return Account(a.currency, a.balance + b.balance, a.nav + b.nav,
                       a.open_position_count + b.open_position_count)

    def get_quote(self, instrument: str) -> Quote:
        return self.route(instrument).get_quote(instrument)

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        return self.route(instrument).get_candles(instrument, granularity, count)

    def get_positions(self) -> list[Position]:
        return self.fx.get_positions() + self.stocks.get_positions()

    def is_market_open(self, instrument: str, now: datetime | None = None) -> bool:
        return self.route(instrument).is_market_open(instrument, now)

    def get_instrument_info(self, instrument: str) -> dict:
        return self.route(instrument).get_instrument_info(instrument)

    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult:
        return self.route(instrument).place_market_order(instrument, units, stop_loss, take_profit)

    def close_position(self, instrument: str) -> OrderResult:
        return self.route(instrument).close_position(instrument)
