from datetime import datetime, timezone
from pathlib import Path

import pytest

from tradingbot.broker.paper import PaperBroker
from tradingbot.config import Settings

ROOT = Path(__file__).resolve().parent.parent
# Mardi 10:00 UTC : dans les heures de trading par défaut.
# 13:00 UTC = 08:00 à New York (hiver) : dans les heures de trading et la kill zone New York
NOW = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)


@pytest.fixture
def settings(tmp_path):
    s = Settings(
        data_dir=tmp_path,
        rules_file=ROOT / "regles.md",
        lessons_file=ROOT / "lecons.md",
        instruments=["EUR_USD", "USD_JPY"],
        trading_enabled=True,
    )
    return s


@pytest.fixture
def prices():
    return {"EUR_USD": 1.10000, "GBP_USD": 1.27, "USD_JPY": 150.0}


@pytest.fixture
def paper(prices):
    return PaperBroker(10_000, "USD", price_source=lambda i: prices[i], spread=0.0002)
