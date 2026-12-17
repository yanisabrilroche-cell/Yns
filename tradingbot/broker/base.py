"""Interface commune des courtiers. Tous les courtiers doivent être des comptes DÉMO."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..instruments import asset_class, us_regular_hours


class LiveAccountRefused(RuntimeError):
    """Levée dès qu'un compte réel (non démo) est détecté."""


@dataclass
class Account:
    currency: str
    balance: float
    nav: float  # valeur liquidative (solde + P&L latent)
    open_position_count: int = 0


@dataclass
class Quote:
    instrument: str
    bid: float
    ask: float
    time: datetime

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2


@dataclass
class Candle:
    time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class Position:
    instrument: str
    units: float  # > 0 achat, < 0 vente
    avg_price: float
    unrealized_pl: float = 0.0


@dataclass
class OrderResult:
    ok: bool
    order_id: str | None = None
    fill_price: float | None = None
    message: str = ""
    raw: dict = field(default_factory=dict)


class Broker(ABC):
    """Lecture d'abord ; l'écriture (ordres) n'est utilisée que par l'exécuteur."""

    name: str = "base"

    @property
    @abstractmethod
    def is_demo(self) -> bool: ...

    def assert_demo(self) -> None:
        if not self.is_demo:
            raise LiveAccountRefused(f"Courtier {self.name}: compte réel refusé (démo uniquement).")

    # --- lecture -----------------------------------------------------------
    @abstractmethod
    def get_account(self) -> Account: ...

    @abstractmethod
    def get_quote(self, instrument: str) -> Quote: ...

    @abstractmethod
    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]: ...

    @abstractmethod
    def get_positions(self) -> list[Position]: ...

    def is_market_open(self, instrument: str, now: datetime | None = None) -> bool:
        """Le marché de l'instrument est-il ouvert ? (horloge simple par défaut)"""
        if asset_class(instrument) == "action":
            return us_regular_hours(now or datetime.now(timezone.utc))
        return True

    def get_instrument_info(self, instrument: str) -> dict:
        """Infos de liquidité utilisées par le garde-fou pour les actions.

        Par défaut : volume moyen en dollars sur les 20 dernières bougies
        journalières. Un courtier peut ajouter tradable / shortable.
        """
        days = self.get_candles(instrument, "D", 20)
        vols = [c.close * c.volume for c in days if c.volume]
        return {
            "tradable": True,
            "volume_moyen_usd": sum(vols) / len(vols) if vols else 0.0,
            "jours": len(days),
        }

    # --- écriture ----------------------------------------------------------
    @abstractmethod
    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult: ...

    @abstractmethod
    def close_position(self, instrument: str) -> OrderResult: ...

    def close_all(self) -> list[OrderResult]:
        return [self.close_position(p.instrument) for p in self.get_positions()]
