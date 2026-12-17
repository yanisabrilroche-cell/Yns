"""Classes d'actifs et conventions de nommage des instruments.

Nommage unique dans tout le bot :
- forex  : "EUR_USD", "USD_JPY"
- métal  : "XAU_USD" (or), "XAG_USD" (argent)
- crypto : "BTC_USD", "ETH_USD"
- action / ETF (US) : le ticker seul, "XOM", "SPY", "BRK.B"

Chaque courtier traduit ces noms vers les siens (Alpaca : "BTC/USD").
"""
from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

CRYPTO = {"BTC", "ETH", "SOL", "LTC", "XRP", "DOGE", "ADA", "AVAX", "LINK", "DOT", "BCH", "UNI", "AAVE"}
METALS = {"XAU", "XAG", "XPT", "XPD"}
CLASSES = ("forex", "metal", "crypto", "action")

US_OPEN, US_CLOSE = time(9, 30), time(16, 0)


def asset_class(instrument: str) -> str:
    if "_" not in instrument:
        return "action"
    base = instrument.split("_", 1)[0]
    if base in CRYPTO:
        return "crypto"
    if base in METALS:
        return "metal"
    return "forex"


def quote_currency(instrument: str) -> str:
    return "USD" if asset_class(instrument) == "action" else instrument.split("_", 1)[1]


def base_currency(instrument: str) -> str | None:
    """Devise de base, seulement pour le forex (pour une action ou une crypto, ce n'est pas une devise)."""
    return instrument.split("_", 1)[0] if asset_class(instrument) == "forex" else None


def news_currencies(instrument: str) -> set[str]:
    """Devises dont les annonces économiques à fort impact touchent l'instrument."""
    cls = asset_class(instrument)
    if cls == "forex":
        return set(instrument.split("_", 1))
    return {quote_currency(instrument)}


def quote_to_account_rate(instrument: str, account_currency: str, price: float) -> float | None:
    """Facteur pour convertir un montant en devise de cotation vers la devise du compte."""
    if account_currency == quote_currency(instrument):
        return 1.0
    if account_currency == base_currency(instrument):
        return 1.0 / price
    return None  # conversion inconnue : le garde-fou refusera, par prudence


def us_regular_hours(now: datetime) -> bool:
    """Séance régulière de la bourse US (09:30-16:00 New York, lundi-vendredi).

    Ne connaît pas les jours fériés : le courtier Alpaca utilise sa propre
    horloge de marché, qui les connaît.
    """
    ny = now.astimezone(NY)
    return ny.weekday() < 5 and US_OPEN <= ny.time() < US_CLOSE


def fractional_allowed(instrument: str) -> bool:
    return asset_class(instrument) == "crypto"
