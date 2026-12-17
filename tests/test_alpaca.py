import json

import httpx
import pytest

from tradingbot.broker import LiveAccountRefused
from tradingbot.broker.alpaca import AlpacaPaperBroker, from_alpaca, to_alpaca
from tradingbot.broker.paper import PaperBroker
from tradingbot.broker.router import RoutedBroker


class FakeAlpaca:
    """Faux serveur Alpaca : enregistre les requêtes, répond selon le chemin."""

    def __init__(self):
        self.requests = []
        self.orders = {}
        self.positions = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        self.requests.append((req.method, req.url.host, req.url.path, dict(req.url.params), body))
        p, m = req.url.path, req.method
        if p == "/v2/account":
            return httpx.Response(200, json={"currency": "USD", "cash": "9000", "equity": "10050"})
        if p == "/v2/positions" and m == "GET":
            return httpx.Response(200, json=self.positions)
        if p == "/v2/clock":
            return httpx.Response(200, json={"is_open": False})
        if p.startswith("/v2/assets/"):
            return httpx.Response(200, json={"tradable": True, "status": "active", "shortable": True,
                                             "easy_to_borrow": True, "fractionable": True, "exchange": "NYSE"})
        if p == "/v2/orders" and m == "POST":
            oid = f"o{len(self.orders) + 1}"
            o = {"id": oid, "status": "accepted", **body}
            self.orders[oid] = o
            return httpx.Response(200, json=o)
        if p.startswith("/v2/orders/") and m == "GET":
            o = self.orders[p.rsplit("/", 1)[1]]
            return httpx.Response(200, json={**o, "status": "filled", "filled_qty": o["qty"],
                                             "filled_avg_price": "95005.0"})
        if p == "/v2/orders" and m == "GET":
            return httpx.Response(200, json=[{"id": "leg1"}, {"id": "leg2"}])
        if p.startswith("/v2/orders/") and m == "DELETE":
            return httpx.Response(204)
        if p.startswith("/v2/positions/") and m == "DELETE":
            return httpx.Response(200, json={"id": "close1"})
        if p.endswith("/quotes/latest"):
            return httpx.Response(200, json={"quote": {"bp": 0, "ap": 0, "t": "2026-12-15T15:00:00.123456789Z"}})
        if p.endswith("/trades/latest"):
            return httpx.Response(200, json={"trade": {"p": 112.5, "t": "2026-12-15T15:00:00Z"}})
        if p == "/v1beta3/crypto/us/latest/quotes":
            return httpx.Response(200, json={"quotes": {"BTC/USD": {"bp": 95000, "ap": 95010,
                                                                    "t": "2026-12-15T15:00:00Z"}}})
        if p.endswith("/bars"):
            bars = [{"t": f"2026-12-{d:02d}T05:00:00Z", "o": 100, "h": 102, "l": 99, "c": 101, "v": 1_000_000}
                    for d in range(1, 31)]
            if "crypto" in p:
                return httpx.Response(200, json={"bars": {"BTC/USD": bars}})
            return httpx.Response(200, json={"bars": bars})
        return httpx.Response(404, json={"message": f"inconnu {m} {p}"})


@pytest.fixture
def fake():
    return FakeAlpaca()


@pytest.fixture
def alpaca(fake):
    t = httpx.MockTransport(fake)
    return AlpacaPaperBroker("key", "secret", client=httpx.Client(transport=t),
                             data_client=httpx.Client(transport=t), sleep=lambda s: None)


def test_symbol_mapping():
    assert to_alpaca("BTC_USD") == "BTC/USD" and to_alpaca("XOM") == "XOM"
    assert from_alpaca("BTCUSD", "crypto") == "BTC_USD" and from_alpaca("BTC/USD") == "BTC_USD"
    assert from_alpaca("XOM", "us_equity") == "XOM"


def test_paper_url_is_locked(alpaca, fake):
    assert alpaca.is_demo and str(alpaca.client.base_url).startswith("https://paper-api.alpaca.markets")
    alpaca.client.base_url = "https://api.alpaca.markets"  # compte réel
    with pytest.raises(LiveAccountRefused):
        alpaca.place_market_order("XOM", 10, 95.0, 120.0)
    assert not any(r[0] == "POST" for r in fake.requests)
    with pytest.raises(ValueError):
        AlpacaPaperBroker("", "")


def test_account_quote_fallback_and_candles(alpaca, fake):
    a = alpaca.get_account()
    assert (a.currency, a.balance, a.nav) == ("USD", 9000.0, 10050.0)
    q = alpaca.get_quote("XOM")  # cotation IEX vide -> dernier échange
    assert q.bid == q.ask == 112.5
    assert alpaca.get_quote("BTC_USD").ask == 95010
    c = alpaca.get_candles("XOM", "D", 20)
    assert len(c) == 20 and c[-1].volume == 1_000_000
    req = [r for r in fake.requests if r[2].endswith("/bars")][0]
    assert req[1] == "data.alpaca.markets" and req[3]["timeframe"] == "1Day" and req[3]["feed"] == "iex"
    assert alpaca.get_candles("BTC_USD", "H1", 5)[0].close == 101


def test_positions_mapping(alpaca, fake):
    fake.positions = [
        {"symbol": "BTCUSD", "asset_class": "crypto", "qty": "0.05", "side": "long",
         "avg_entry_price": "94000", "unrealized_pl": "50"},
        {"symbol": "XOM", "asset_class": "us_equity", "qty": "-10", "side": "short",
         "avg_entry_price": "110", "unrealized_pl": "-3"},
    ]
    pos = {p.instrument: p for p in alpaca.get_positions()}
    assert pos["BTC_USD"].units == 0.05 and pos["XOM"].units == -10


def test_stock_bracket_order(alpaca, fake):
    r = alpaca.place_market_order("XOM", 16, 95.987, 115.0)
    assert r.ok and r.order_id == "o1"
    body = fake.requests[-1][4]
    assert body["order_class"] == "bracket" and body["qty"] == "16" and body["side"] == "buy"
    assert body["stop_loss"] == {"stop_price": "95.99"} and body["take_profit"] == {"limit_price": "115.00"}
    assert body["time_in_force"] == "gtc"


def test_crypto_order_then_protective_stop(alpaca, fake):
    r = alpaca.place_market_order("BTC_USD", 0.01, 92_000, 102_000)
    assert r.ok and r.fill_price == 95005.0
    posts = [b for m, _, p, _, b in fake.requests if m == "POST"]
    assert posts[0]["symbol"] == "BTC/USD" and posts[0]["qty"] == "0.01" and posts[0]["type"] == "market"
    assert posts[1]["type"] == "stop_limit" and posts[1]["stop_price"] == "92000.00"
    assert posts[1]["limit_price"] == "91080.00" and posts[1]["side"] == "sell"
    assert not alpaca.place_market_order("BTC_USD", -0.01, 98_000).ok  # pas de vente à découvert


def test_close_cancels_open_orders_first(alpaca, fake):
    assert alpaca.close_position("BTC_USD").ok
    calls = [(m, p) for m, _, p, _, _ in fake.requests]
    assert ("DELETE", "/v2/orders/leg1") in calls and ("DELETE", "/v2/orders/leg2") in calls
    assert calls[-1] == ("DELETE", "/v2/positions/BTCUSD")


def test_market_clock_and_instrument_info(alpaca):
    assert alpaca.is_market_open("XOM") is False and alpaca.is_market_open("BTC_USD") is True
    info = alpaca.get_instrument_info("XOM")
    assert info["tradable"] and info["shortable"] and info["volume_moyen_usd"] == pytest.approx(101e6)


def test_router_sends_each_class_to_its_broker(alpaca, fake):
    fx = PaperBroker(10_000, "USD", price_source=lambda i: 1.1)
    r = RoutedBroker(fx, alpaca)
    assert r.route("EUR_USD") is fx and r.route("XAU_USD") is fx
    assert r.route("XOM") is alpaca and r.route("BTC_USD") is alpaca
    a = r.get_account()
    assert a.nav == 10_000 + 10_050
    r.place_market_order("EUR_USD", 1000, 1.09)
    assert "EUR_USD" in fx.positions
    assert [p.instrument for p in r.get_positions()] == ["EUR_USD"]
