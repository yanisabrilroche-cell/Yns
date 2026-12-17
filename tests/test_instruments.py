from datetime import datetime, timezone

from tradingbot.instruments import (asset_class, fractional_allowed, news_currencies, quote_currency,
                                    quote_to_account_rate, us_regular_hours)


def test_asset_classes():
    assert asset_class("EUR_USD") == "forex"
    assert asset_class("XAU_USD") == "metal"
    assert asset_class("BTC_USD") == "crypto"
    assert asset_class("XOM") == asset_class("BRK.B") == "action"


def test_currencies_and_conversion():
    assert quote_currency("XOM") == "USD" and quote_currency("USD_JPY") == "JPY"
    assert news_currencies("EUR_USD") == {"EUR", "USD"}
    assert news_currencies("XAU_USD") == news_currencies("XOM") == {"USD"}
    assert quote_to_account_rate("XOM", "USD", 100) == 1.0
    assert quote_to_account_rate("USD_JPY", "USD", 150) == 1 / 150
    assert quote_to_account_rate("XOM", "EUR", 100) is None
    assert quote_to_account_rate("BTC_USD", "BTC", 95_000) is None  # une crypto n'est pas une devise


def test_us_session_with_dst():
    assert us_regular_hours(datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc))      # 10:00 NY (hiver)
    assert not us_regular_hours(datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc))  # 09:00 NY
    assert us_regular_hours(datetime(2026, 7, 15, 14, 0, tzinfo=timezone.utc))       # 10:00 NY (été)
    assert not us_regular_hours(datetime(2026, 12, 19, 15, 0, tzinfo=timezone.utc))  # samedi


def test_fractional_only_for_crypto():
    assert fractional_allowed("BTC_USD") and not fractional_allowed("XOM") and not fractional_allowed("EUR_USD")
