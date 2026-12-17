import json

import httpx
import pytest

from tradingbot.broker import LiveAccountRefused, make_broker
from tradingbot.broker.oanda import OandaPracticeBroker
from tradingbot.broker.paper import PaperBroker


def test_paper_order_stop_and_close(paper, prices):
    r = paper.place_market_order("EUR_USD", 1000, 1.095)
    assert r.ok and r.fill_price == pytest.approx(1.1001)
    assert paper.get_account().open_position_count == 1
    prices["EUR_USD"] = 1.11
    assert paper.get_positions()[0].unrealized_pl > 0
    prices["EUR_USD"] = 1.09  # stop touché
    assert paper.get_positions() == []
    assert paper.get_account().balance < 10_000


def test_paper_short_pnl_in_account_currency_for_usd_jpy(paper, prices):
    paper.place_market_order("USD_JPY", -1000, 152.0)
    prices["USD_JPY"] = 149.0
    pnl = paper.get_positions()[0].unrealized_pl
    assert pnl == pytest.approx(1000 * (149.99 - 149.01) / 149.0, rel=1e-3)
    assert paper.close_position("USD_JPY").ok


def test_paper_persists_state(tmp_path, prices):
    f = tmp_path / "p.json"
    b = PaperBroker(price_source=lambda i: prices[i], state_file=f)
    b.place_market_order("EUR_USD", 1000, 1.09)
    b2 = PaperBroker(price_source=lambda i: prices[i], state_file=f)
    assert [p.instrument for p in b2.get_positions()] == ["EUR_USD"]


def test_make_broker_paper(settings):
    assert make_broker(settings).is_demo


# --- OANDA (practice) avec un transport HTTP simulé ---------------------------

def oanda(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OandaPracticeBroker("tok", "101-001-1", client=client)


def test_oanda_uses_practice_host_and_parses_reads():
    seen = []

    def handler(req: httpx.Request):
        seen.append(req)
        assert req.url.host == "api-fxpractice.oanda.com"
        assert req.headers["Authorization"] == "Bearer tok"
        p = req.url.path
        if p.endswith("/summary"):
            return httpx.Response(200, json={"account": {"currency": "EUR", "balance": "1000.5",
                                                         "NAV": "1001", "openPositionCount": 1}})
        if p.endswith("/pricing"):
            return httpx.Response(200, json={"prices": [{"time": "2026-12-15T10:00:00.123456789Z",
                                                         "bids": [{"price": "1.1"}], "asks": [{"price": "1.1002"}]}]})
        if p.endswith("/candles"):
            return httpx.Response(200, json={"candles": [
                {"time": "2026-12-15T09:00:00.000000000Z", "complete": True, "mid": {"o": "1", "h": "2", "l": "0.5", "c": "1.5"}},
                {"time": "2026-12-15T10:00:00.000000000Z", "complete": False, "mid": {"o": "1", "h": "2", "l": "0.5", "c": "1.5"}},
            ]})
        if p.endswith("/openPositions"):
            return httpx.Response(200, json={"positions": [{"instrument": "EUR_USD",
                                   "long": {"units": "0"}, "short": {"units": "-500", "averagePrice": "1.2", "unrealizedPL": "3"}}]})
        return httpx.Response(404)

    b = oanda(handler)
    assert b.get_account().nav == 1001
    q = b.get_quote("EUR_USD")
    assert q.mid == pytest.approx(1.1001) and q.time.tzinfo is not None
    assert len(b.get_candles("EUR_USD")) == 1
    pos = b.get_positions()
    assert pos[0].units == -500


def test_oanda_order_body_and_fill():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(201, json={"orderFillTransaction": {"orderID": "42", "price": "150.010"}})

    r = oanda(handler).place_market_order("USD_JPY", -1000, 151.23456)
    assert r.ok and r.order_id == "42"
    o = bodies[0]["order"]
    assert o["units"] == "-1000" and o["type"] == "MARKET"
    assert o["stopLossOnFill"]["price"] == "151.235"
    assert "takeProfitOnFill" not in o

    oanda(handler).place_market_order("USD_JPY", -1000, 151.23456, 147.0)
    assert bodies[1]["order"]["takeProfitOnFill"] == {"price": "147.000", "timeInForce": "GTC"}


def test_oanda_order_rejection():
    r = oanda(lambda req: httpx.Response(201, json={"orderCancelTransaction": {"reason": "INSUFFICIENT_MARGIN"}}))\
        .place_market_order("EUR_USD", 1, 1.0)
    assert not r.ok and "MARGIN" in r.message


def test_oanda_refuses_live_host():
    b = oanda(lambda req: httpx.Response(200, json={}))
    b.client.base_url = "https://api-fxtrade.oanda.com/v3"
    assert not b.is_demo
    with pytest.raises(LiveAccountRefused):
        b.place_market_order("EUR_USD", 1, 1.0)


def test_oanda_requires_credentials():
    with pytest.raises(ValueError):
        OandaPracticeBroker("", "")


def test_paper_take_profit_closes_position(tmp_path):
    prices = {"EUR_USD": 1.1000}
    b = PaperBroker(price_source=lambda i: prices[i], state_file=tmp_path / "paper.json")
    b.place_market_order("EUR_USD", 1000, 1.0950, 1.1100)
    assert b.targets == {"EUR_USD": 1.1100}
    prices["EUR_USD"] = 1.1101
    b.get_positions()
    assert b.positions == {} and b.targets == {}
