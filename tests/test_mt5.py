"""Connecteur MetaTrader 5, testé avec un faux terminal (la vraie bibliothèque est Windows uniquement)."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from tradingbot.broker import LiveAccountRefused
from tradingbot.broker.mt5 import MAGIC, MT5DemoBroker, guess_instrument, parse_symbol_overrides

NOW = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)  # mardi, 10:00 à New York
OFFSET = 2 * 3600  # serveur du courtier en UTC+2


class FakeMT5:
    ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
    TRADE_ACTION_DEAL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
    TRADE_RETCODE_DONE = 10009
    SYMBOL_TRADE_MODE_FULL = 4
    TIMEFRAME_M5, TIMEFRAME_M15, TIMEFRAME_H1, TIMEFRAME_H4, TIMEFRAME_D1 = 5, 15, 16385, 16388, 16408

    def __init__(self, trade_mode=0, currency="USD"):
        self.trade_mode, self.currency = trade_mode, currency
        self.requests, self.init_kwargs, self.selected = [], None, []
        self.positions = []
        self.tick_utc = NOW - timedelta(seconds=30)
        self.symbols = {
            "EURUSD.m": NS(name="EURUSD.m", visible=True, digits=5, trade_contract_size=100_000, volume_min=0.01,
                           volume_max=100, volume_step=0.01, trade_mode=4, filling_mode=2),
            "GOLD": NS(name="GOLD", visible=True, digits=2, trade_contract_size=100, volume_min=0.01,
                       volume_max=50, volume_step=0.01, trade_mode=4, filling_mode=1),
            "#XOM": NS(name="#XOM", visible=False, digits=2, trade_contract_size=1, volume_min=1,
                       volume_max=1000, volume_step=1, trade_mode=4, filling_mode=0),
            "XOMX": NS(name="XOMX", visible=True, digits=2, trade_contract_size=1, volume_min=1,
                       volume_max=1000, volume_step=1, trade_mode=4, filling_mode=0),
            "BTCUSD": NS(name="BTCUSD", visible=True, digits=2, trade_contract_size=1, volume_min=0.01,
                         volume_max=10, volume_step=0.01, trade_mode=4, filling_mode=2),
        }
        self.ticks = {"EURUSD.m": (1.0999, 1.1001), "GOLD": (2649.5, 2650.5), "#XOM": (99.99, 100.01),
                      "BTCUSD": (95_000.0, 95_010.0)}

    # connexion / compte
    def initialize(self, **kw):
        self.init_kwargs = kw
        return True

    def shutdown(self):
        self.closed = True

    def last_error(self):
        return (1, "ok")

    def account_info(self):
        return NS(login=123, server="Courtier-Demo", trade_mode=self.trade_mode, currency=self.currency,
                  balance=10_000.0, equity=10_050.0)

    # symboles et prix
    def symbol_info(self, name):
        return self.symbols.get(name)

    def symbols_get(self):
        return list(self.symbols.values())

    def symbol_select(self, name, enable):
        self.selected.append(name)
        return True

    def symbol_info_tick(self, name):
        if name not in self.ticks:
            return None
        bid, ask = self.ticks[name]
        return NS(bid=bid, ask=ask, time=int(self.tick_utc.timestamp()) + OFFSET)

    def copy_rates_from_pos(self, name, tf, start, count):
        base = int(NOW.timestamp()) + OFFSET
        step = {self.TIMEFRAME_D1: 86400, self.TIMEFRAME_H1: 3600}.get(tf, 900)
        return [{"time": base - (count - i) * step, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5,
                 "tick_volume": 5000, "real_volume": 0} for i in range(count)]

    # positions et ordres
    def positions_get(self, symbol=None):
        return [p for p in self.positions if symbol is None or p.symbol == symbol]

    def order_send(self, req):
        self.requests.append(req)
        return NS(retcode=self.TRADE_RETCODE_DONE, order=555, deal=777, price=req["price"], comment="done")


@pytest.fixture
def fake():
    return FakeMT5()


@pytest.fixture
def mt5(fake):
    return MT5DemoBroker(123, "pw", "Courtier-Demo", mt5=fake, clock=lambda: NOW.timestamp(),
                         symbol_overrides={"XAU_USD": "GOLD"})


def test_demo_only(fake):
    MT5DemoBroker("123", "pw", "Courtier-Demo", mt5=fake)
    assert fake.init_kwargs == {"login": 123, "password": "pw", "server": "Courtier-Demo"}
    with pytest.raises(LiveAccountRefused):
        MT5DemoBroker(123, "pw", "Courtier-Live", mt5=FakeMT5(trade_mode=2))  # compte réel
    with pytest.raises(LiveAccountRefused):
        MT5DemoBroker(123, "pw", "Courtier", mt5=FakeMT5(trade_mode=1))  # compte de concours
    with pytest.raises(ValueError):
        MT5DemoBroker("123", "", "", mt5=fake)  # identifiants incomplets
    MT5DemoBroker("", "", "", mt5=fake)        # aucun : compte déjà ouvert dans le terminal
    assert fake.init_kwargs == {}


def test_order_refused_if_account_becomes_live(mt5, fake):
    fake.trade_mode = 2
    with pytest.raises(LiveAccountRefused):
        mt5.place_market_order("EUR_USD", 10_000, 1.095, 1.11)
    assert fake.requests == []


def test_symbol_resolution(mt5, fake):
    assert mt5.symbol("EUR_USD") == "EURUSD.m"   # suffixe du courtier
    assert mt5.symbol("XAU_USD") == "GOLD"       # nom forcé par MT5_SYMBOLES
    assert mt5.symbol("XOM") == "#XOM"           # préfixe ; « XOMX » est une autre action
    assert mt5.symbol("BTC_USD") == "BTCUSD"
    assert "#XOM" in fake.selected
    with pytest.raises(KeyError):
        mt5.symbol("ZZZ")
    assert parse_symbol_overrides("XAU_USD:GOLD, btc_usd:BTCUSD.crypto") == {"XAU_USD": "GOLD",
                                                                           "BTC_USD": "BTCUSD.crypto"}
    assert guess_instrument("GBPJPY.m") == "GBP_JPY" and guess_instrument("#AAPL") == "AAPL"


def test_server_time_converted_to_utc(mt5):
    q = mt5.get_quote("EUR_USD")
    assert q.bid == 1.0999 and abs((q.time - NOW).total_seconds() - (-30)) < 1
    c = mt5.get_candles("XOM", "D", 5)
    assert len(c) == 5 and c[-1].time == NOW - timedelta(days=1)  # dernière bougie complète, en UTC
    assert c[-1].volume == 5000  # pas de volume réel : nombre de ticks


def test_units_to_lots_rounds_down_and_checks_minimum(mt5):
    assert mt5.units_to_lots("EUR_USD", 12_345) == (0.12, None)   # 0,12345 lot -> 0,12
    assert mt5.units_to_lots("XAU_USD", 2)[0] == 0.02
    lots, err = mt5.units_to_lots("EUR_USD", 500)
    assert lots == 0 and "trop petite" in err
    assert mt5.units_to_lots("BTC_USD", 0.019)[0] == 0.01


def test_market_order_request(mt5, fake):
    r = mt5.place_market_order("EUR_USD", -12_345, 1.10512345, 1.0899)
    assert r.ok and r.order_id == "555"
    req = fake.requests[-1]
    assert req["symbol"] == "EURUSD.m" and req["volume"] == 0.12 and req["type"] == fake.ORDER_TYPE_SELL
    assert req["price"] == 1.0999 and req["sl"] == 1.10512 and req["tp"] == 1.0899
    assert req["magic"] == MAGIC and req["type_filling"] == fake.ORDER_FILLING_IOC
    fake.order_send = lambda req: NS(retcode=10019, order=0, comment="No money", price=0)
    r = mt5.place_market_order("XAU_USD", 2, 2610, 2740)
    assert not r.ok and "No money" in r.message


def test_positions_and_close(mt5, fake):
    mt5.symbol("XAU_USD")
    fake.positions = [
        NS(ticket=1, symbol="GOLD", type=0, volume=0.02, price_open=2600.0, profit=100.0),
        NS(ticket=2, symbol="GOLD", type=0, volume=0.01, price_open=2630.0, profit=20.0),
        NS(ticket=3, symbol="GBPJPY.m", type=1, volume=0.1, price_open=190.0, profit=-5.0),
    ]
    fake.symbols["GBPJPY.m"] = NS(name="GBPJPY.m", trade_contract_size=100_000)
    pos = {p.instrument: p for p in mt5.get_positions()}
    assert pos["XAU_USD"].units == pytest.approx(3) and pos["XAU_USD"].avg_price == pytest.approx(2610)
    assert pos["XAU_USD"].unrealized_pl == 120 and pos["GBP_JPY"].units == -10_000
    r = mt5.close_position("XAU_USD")
    assert r.ok and [q["position"] for q in fake.requests] == [1, 2]
    assert all(q["type"] == fake.ORDER_TYPE_SELL for q in fake.requests)
    assert not mt5.close_position("EUR_USD").ok


def test_market_open_and_cfd_liquidity(mt5, fake):
    assert mt5.is_market_open("EUR_USD", NOW)
    assert not mt5.is_market_open("EUR_USD", NOW.replace(hour=18))  # tick vieux de 3 h
    early = NOW.replace(hour=13)  # 08:00 New York : prix frais (avant-séance) mais bourse fermée
    fake.tick_utc = early
    assert mt5.is_market_open("EUR_USD", early) and not mt5.is_market_open("XOM", early)
    fake.tick_utc = NOW
    info = mt5.get_instrument_info("XOM")
    assert info["volume_moyen_usd"] is None and info["tradable"] and info["symbole_mt5"] == "#XOM"
