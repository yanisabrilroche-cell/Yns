"""Connecteur Interactive Brokers, testé avec un faux IB Gateway et les vraies classes ib_async."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace as NS

import ib_async
import pytest

from tradingbot.broker import LiveAccountRefused
from tradingbot.broker.ibkr import IBKRPaperBroker, instrument_from_contract, is_paper_account

NOW = datetime.now(timezone.utc)


class FakeIB:
    def __init__(self, accounts=("DU1234567",), fill_status="Filled"):
        self.accounts = list(accounts)
        self.connected = False
        self.connects = []
        self.orders, self.cancelled, self.hist = [], [], []
        self.fill_status = fill_status
        self.portfolio_items, self.open_trades = [], []
        self.unknown = {"ZZZ", "PAXOS"}  # symboles / bourses inconnus
        self._id = 100
        self.client = NS(getReqId=self._next)
        self.market_data_type = None

    def _next(self):
        self._id += 1
        return self._id

    # connexion
    def isConnected(self):
        return self.connected

    def connect(self, host, port, clientId, timeout):
        self.connects.append((host, port, clientId))
        self.connected = True

    def disconnect(self):
        self.connected = False

    def reqMarketDataType(self, t):
        self.market_data_type = t

    def managedAccounts(self):
        return self.accounts

    def sleep(self, s):
        pass

    # contrats
    def qualifyContracts(self, c):
        if c.symbol in self.unknown or c.exchange in self.unknown:
            return [None]
        c.conId = abs(hash((c.symbol, c.secType))) % 10**6
        return [c]

    def reqContractDetails(self, c):
        if c.secType == "STK":
            return [ib_async.ContractDetails(contract=c, minTick=0.01, timeZoneId="US/Eastern",
                                             liquidHours="20261215:0930-20261215:1600;20261216:CLOSED",
                                             tradingHours="20261215:0400-20261215:2000")]
        return [ib_async.ContractDetails(contract=c, minTick=0.00005 if c.secType == "CASH" else 0.01,
                                         timeZoneId="US/Eastern",
                                         tradingHours="20261214:1715-20261215:1700;20261215:1715-20261216:1700")]

    # compte
    def accountSummary(self, acct):
        return [NS(tag="NetLiquidation", value="1000000.50", currency="EUR"),
                NS(tag="TotalCashValue", value="999000", currency="EUR"),
                NS(tag="NetLiquidation", value="1100000", currency="USD")]

    def positions(self, acct):
        return [NS(contract=p.contract, position=p.position, avgCost=p.averageCost) for p in self.portfolio_items]

    def portfolio(self, acct):
        return self.portfolio_items

    # données
    def reqTickers(self, c):
        if c.symbol == "XOM":  # données différées sans fourchette : dernier prix
            return [NS(bid=-1, ask=-1, last=112.5, close=110.0, time=None, marketPrice=lambda: 112.5)]
        return [NS(bid=1.0999, ask=1.1001, last=None, close=None, time=NOW, marketPrice=lambda: 1.1)]

    def reqHistoricalData(self, c, **kw):
        self.hist.append(kw)
        if kw["barSizeSetting"] == "1 day":
            return [NS(date=date(2026, 12, d), open=100, high=102, low=99, close=101, volume=2_000_000)
                    for d in range(1, 21)]
        start = NOW.replace(minute=0, second=0, microsecond=0) - timedelta(hours=5)
        return [NS(date=start + timedelta(hours=i), open=1.1, high=1.2, low=1.0, close=1.15, volume=-1)
                for i in range(6)]

    # ordres
    def placeOrder(self, c, order):
        if not order.orderId:
            order.orderId = self._next()
        self.orders.append((c, order))
        status = self.fill_status if not order.parentId else "PreSubmitted"
        return NS(order=order, contract=c, orderStatus=NS(status=status, avgFillPrice=1.1001),
                  log=[NS(message="Order rejected - reason: margin")] if status == "Inactive" else [])

    def openTrades(self):
        return self.open_trades

    def cancelOrder(self, order):
        self.cancelled.append(order.orderId)


def broker(fake=None, **kw):
    return IBKRPaperBroker(ib=fake or FakeIB(), lib=ib_async, retries=1, retry_wait=0, order_wait=0.05, **kw)


def test_paper_only():
    assert is_paper_account("DU1234567") and not is_paper_account("U1234567")
    fake = FakeIB()
    b = broker(fake)
    assert b.is_demo and fake.connects == [("127.0.0.1", 4002, 17)] and fake.market_data_type == 3
    with pytest.raises(LiveAccountRefused):
        broker(FakeIB(accounts=["U7654321"]))
    with pytest.raises(LiveAccountRefused):
        broker(FakeIB(accounts=["DU1", "U2"]))  # un seul compte réel suffit à refuser
    with pytest.raises(LiveAccountRefused):
        IBKRPaperBroker(port=4001, ib=FakeIB(), lib=ib_async)  # port d'une session réelle
    assert broker(realtime_data=True).ib.market_data_type == 1


def test_orders_refused_if_account_becomes_live():
    fake = FakeIB()
    b = broker(fake)
    fake.accounts = ["U7654321"]
    with pytest.raises(LiveAccountRefused):
        b.place_market_order("EUR_USD", 10_000, 1.095, 1.12)
    assert fake.orders == []


def test_reconnects_when_gateway_restarted():
    fake = FakeIB()
    b = broker(fake)
    fake.connected = False
    b.get_account()
    assert len(fake.connects) == 2


def test_contracts_mapping():
    fake = FakeIB()
    b = broker(fake)
    eur = b.contract("EUR_USD")
    assert (eur.secType, eur.symbol, eur.currency, eur.exchange) == ("CASH", "EUR", "USD", "IDEALPRO")
    gold = b.contract("XAU_USD")
    assert (gold.secType, gold.symbol) == ("CMDTY", "XAUUSD")
    btc = b.contract("BTC_USD")  # PAXOS inconnue ici : repli sur ZEROHASH
    assert (btc.secType, btc.exchange) == ("CRYPTO", "ZEROHASH")
    assert b.contract("BRK.B").symbol == "BRK B"
    with pytest.raises(KeyError):
        b.contract("ZZZ")
    for c, name in ((eur, "EUR_USD"), (gold, "XAU_USD"), (btc, "BTC_USD"), (b.contract("BRK.B"), "BRK.B")):
        assert instrument_from_contract(c) == name


def test_account_quotes_and_candles():
    fake = FakeIB()
    b = broker(fake)
    a = b.get_account()
    assert (a.currency, a.nav, a.balance) == ("EUR", 1000000.5, 999000.0)
    q = b.get_quote("EUR_USD")
    assert (q.bid, q.ask) == (1.0999, 1.1001)
    q = b.get_quote("XOM")  # données différées sans fourchette
    assert q.bid == q.ask == 112.5
    h1 = b.get_candles("EUR_USD", "H1", 10)
    assert fake.hist[-1]["whatToShow"] == "MIDPOINT" and not fake.hist[-1]["useRTH"]
    assert len(h1) == 5 and h1[-1].volume == 0  # barre en cours retirée ; pas de volume en MIDPOINT
    d = b.get_candles("XOM", "D", 20)
    assert fake.hist[-1]["whatToShow"] == "TRADES" and fake.hist[-1]["useRTH"]
    assert fake.hist[-1]["durationStr"] == "34 D" and d[-1].time == datetime(2026, 12, 20, tzinfo=timezone.utc)
    info = b.get_instrument_info("XOM")
    assert info["tradable"] and info["volume_moyen_usd"] == pytest.approx(202e6)


def test_market_hours_from_contract_details():
    b = broker()
    open_ = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)    # 10:00 New York
    pre = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)      # 08:00 New York
    assert b.is_market_open("XOM", open_) and not b.is_market_open("XOM", pre)
    assert b.is_market_open("EUR_USD", pre)
    assert not b.is_market_open("EUR_USD", datetime(2026, 12, 15, 22, 5, tzinfo=timezone.utc))  # pause 17:00-17:15 New York
    assert b.is_market_open("BTC_USD", pre)


def test_bracket_order_with_stop_and_target():
    fake = FakeIB()
    b = broker(fake)
    r = b.place_market_order("EUR_USD", -12_000, 1.105123, 1.0899)
    assert r.ok and r.fill_price == 1.1001
    (_, parent), (_, tp), (_, sl) = fake.orders
    assert (parent.orderType, parent.action, float(parent.totalQuantity)) == ("MKT", "SELL", 12_000)
    assert not parent.transmit and parent.orderRef == "claude-bot"
    assert (tp.orderType, tp.action, float(tp.lmtPrice), tp.parentId, tp.tif) == ("LMT", "BUY", 1.0899, parent.orderId, "GTC")
    assert (sl.orderType, float(sl.auxPrice), sl.parentId, sl.transmit) == ("STP", 1.1051, parent.orderId, True)


def test_order_rejection_and_pending():
    fake = FakeIB(fill_status="Inactive")
    r = broker(fake).place_market_order("XOM", 10, 95.0, 120.0)
    assert not r.ok and "margin" in r.message
    fake = FakeIB(fill_status="Submitted")  # marché fermé : en attente
    r = broker(fake).place_market_order("XOM", 10, 95.0, 120.0)
    assert r.ok and "attente" in r.message


def test_crypto_limit_ioc_without_bracket():
    fake = FakeIB()
    r = broker(fake).place_market_order("BTC_USD", 0.01, 92_000, 102_000)
    assert r.ok and "surveillés par le bot" in r.message
    assert len(fake.orders) == 1
    o = fake.orders[0][1]
    assert (o.orderType, o.tif, float(o.lmtPrice)) == ("LMT", "IOC", 1.11)  # arrondi au pas de cotation


def test_close_cancels_attached_orders_then_closes():
    fake = FakeIB()
    b = broker(fake)
    c = b.contract("XOM")
    fake.portfolio_items = [NS(contract=c, position=10, averageCost=100.0, unrealizedPNL=12.5)]
    fake.open_trades = [NS(contract=c, order=NS(orderId=7)), NS(contract=NS(conId=-1), order=NS(orderId=8))]
    pos = b.get_positions()
    assert pos[0].instrument == "XOM" and pos[0].units == 10 and pos[0].unrealized_pl == 12.5
    r = b.close_position("XOM")
    assert r.ok and fake.cancelled == [7]
    o = fake.orders[-1][1]
    assert (o.orderType, o.action, float(o.totalQuantity)) == ("MKT", "SELL", 10)
    assert not b.close_position("EUR_USD").ok
