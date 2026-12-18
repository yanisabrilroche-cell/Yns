"""Adaptateur Interactive Brokers — compte *paper trading* (démo) uniquement.

Le bot se connecte à IB Gateway (ou à TWS) qui tourne sur la même machine, avec
la bibliothèque `ib_async`. Fonctionne sur Mac, Linux et Windows.

Sécurité : les numéros de compte « paper » d'IBKR commencent par « D »
(DU1234567). Le bot vérifie à la connexion et avant chaque ordre que tous les
comptes vus sont des comptes paper, et refuse sinon. Les ports « réels »
d'IB Gateway (4001) et de TWS (7496) sont refusés d'office.

Instruments (noms du bot -> contrats IBKR) :
- forex  EUR_USD -> Forex EURUSD (IDEALPRO)
- métal  XAU_USD -> Commodity XAUUSD (SMART)
- crypto BTC_USD -> Crypto BTC (PAXOS par défaut, réglable)
- action XOM, BRK.B -> Stock XOM, "BRK B" (SMART, USD)

Ordres : un ordre au marché avec stop et objectif attachés (ordre « bracket »),
posés chez IBKR et valables jusqu'à annulation. Pour la crypto, IBKR n'accepte
pas ces ordres attachés : achat par ordre limite immédiat, et le stop et
l'objectif sont surveillés par le bot à chaque cycle.
"""
from __future__ import annotations

import math
import time as _time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from ..instruments import asset_class
from .base import Account, Broker, Candle, LiveAccountRefused, OrderResult, Position, Quote

PAPER_PORTS = (4002, 7497)   # IB Gateway paper, TWS paper
LIVE_PORTS = (4001, 7496)    # IB Gateway réel, TWS réel : refusés
ORDER_REF = "claude-bot"
BAR_SIZES = {"M5": ("5 mins", timedelta(minutes=5)), "M15": ("15 mins", timedelta(minutes=15)),
             "H1": ("1 hour", timedelta(hours=1)), "H4": ("4 hours", timedelta(hours=4)),
             "D": ("1 day", timedelta(days=1))}


def _num(x) -> float | None:
    """Prix IBKR -> float, ou None si vide (None, NaN, -1)."""
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if f > 0 and not math.isnan(f) else None


def is_paper_account(account_id: str) -> bool:
    return account_id.upper().startswith("D")


def instrument_from_contract(c) -> str:
    sec = getattr(c, "secType", "")
    if sec == "CASH":
        return f"{c.symbol}_{c.currency}"
    if sec == "CMDTY" and len(c.symbol) == 6:
        return f"{c.symbol[:3]}_{c.symbol[3:]}"
    if sec == "CRYPTO":
        return f"{c.symbol}_{c.currency}"
    return c.symbol.replace(" ", ".")


class IBKRPaperBroker(Broker):
    name = "ibkr-paper"

    def __init__(self, host: str = "127.0.0.1", port: int = 4002, client_id: int = 17,
                 crypto_exchange: str = "PAXOS", realtime_data: bool = False,
                 ib: Any = None, lib: Any = None, sleep: Callable[[float], None] | None = None,
                 retries: int = 3, retry_wait: float = 20.0, order_wait: float = 10.0):
        if int(port) in LIVE_PORTS:
            raise LiveAccountRefused(
                f"Port {port} = session RÉELLE d'IB Gateway/TWS. Relancez IB Gateway en « Paper Trading » "
                f"(port {PAPER_PORTS[0]}).")
        if lib is None:
            try:
                import ib_async as lib  # type: ignore[no-redef]
            except ImportError as exc:
                raise RuntimeError("Bibliothèque ib_async absente : pip install -r requirements.txt") from exc
        self.lib = lib
        self.ib = ib if ib is not None else lib.IB()
        self.host, self.port, self.client_id = host, int(port), int(client_id)
        self.crypto_exchange = crypto_exchange
        self.market_data_type = 1 if realtime_data else 3  # 3 = différé si pas d'abonnement temps réel
        self.sleep = sleep or (lambda s: self.ib.sleep(s))
        self.retries, self.retry_wait, self.order_wait = retries, retry_wait, order_wait
        self._contracts: dict[str, Any] = {}
        self._details: dict[str, tuple[float, Any]] = {}
        self._connect()

    # --- connexion et sécurité ----------------------------------------------------
    def _connect(self) -> None:
        last: Exception | None = None
        for attempt in range(max(1, self.retries)):
            try:
                if not self.ib.isConnected():
                    self.ib.connect(self.host, self.port, clientId=self.client_id, timeout=15)
                break
            except Exception as exc:  # Gateway en cours de redémarrage, par exemple
                last = exc
                if attempt + 1 < self.retries:
                    _time.sleep(self.retry_wait)
        else:
            raise RuntimeError(f"IB Gateway injoignable sur {self.host}:{self.port} ({last}). "
                               "Est-il ouvert et connecté en « Paper Trading » ?")
        self.ib.reqMarketDataType(self.market_data_type)
        self.assert_demo()

    def _ensure(self) -> None:
        if not self.ib.isConnected():
            self._connect()

    @property
    def accounts(self) -> list[str]:
        return list(self.ib.managedAccounts())

    @property
    def is_demo(self) -> bool:
        accts = self.accounts
        return bool(accts) and all(is_paper_account(a) for a in accts) and self.port not in LIVE_PORTS

    def assert_demo(self) -> None:
        if not self.is_demo:
            accts = self.accounts
            try:
                self.ib.disconnect()
            finally:
                raise LiveAccountRefused(
                    f"Compte(s) IBKR {accts or '(aucun)'} : ce n'est pas un compte PAPER (démo), "
                    "connexion refusée. Connectez IB Gateway en « Paper Trading ».")

    # --- contrats ---------------------------------------------------------------------
    def contract(self, instrument: str):
        if instrument in self._contracts:
            return self._contracts[instrument]
        lib, cls = self.lib, asset_class(instrument)
        if cls == "forex":
            cands = [lib.Forex(instrument.replace("_", ""))]
        elif cls == "metal":
            cands = [lib.Commodity(instrument.replace("_", ""), "SMART", instrument.split("_")[1])]
        elif cls == "crypto":
            base, quote = instrument.split("_")
            cands = [lib.Crypto(base, ex, quote) for ex in dict.fromkeys([self.crypto_exchange, "PAXOS", "ZEROHASH"])]
        else:
            cands = [lib.Stock(instrument.replace(".", " "), "SMART", "USD")]
        self._ensure()
        for c in cands:
            q = self.ib.qualifyContracts(c)
            if q and q[0] is not None:
                self._contracts[instrument] = q[0]
                return q[0]
        raise KeyError(f"{instrument} : contrat introuvable chez IBKR (ou non autorisé sur ce compte)")

    def details(self, instrument: str):
        """Détails du contrat (horaires, pas de cotation), gardés 6 h en cache."""
        cached = self._details.get(instrument)
        if cached and _time.time() - cached[0] < 6 * 3600:
            return cached[1]
        d = self.ib.reqContractDetails(self.contract(instrument))
        if not d:
            raise KeyError(f"{instrument} : détails du contrat indisponibles")
        self._details[instrument] = (_time.time(), d[0])
        return d[0]

    def _round(self, instrument: str, price: float) -> float:
        tick = _num(getattr(self.details(instrument), "minTick", None)) or 0.01
        decimals = max(0, -int(math.floor(math.log10(tick)))) + 1
        return round(round(price / tick) * tick, decimals)

    # --- lecture --------------------------------------------------------------------------
    def get_account(self) -> Account:
        self._ensure()
        acct = self.accounts[0]
        values = {(v.tag, v.currency): v.value for v in self.ib.accountSummary(acct)}
        nav = next(((k[1], float(val)) for k, val in values.items() if k[0] == "NetLiquidation"), None)
        if nav is None:
            raise RuntimeError("valeur du compte IBKR indisponible")
        currency, nav_value = nav
        cash = float(values.get(("TotalCashValue", currency), nav_value))
        n = sum(1 for p in self.ib.positions(acct) if p.position)
        return Account(currency, cash, nav_value, n)

    def get_quote(self, instrument: str) -> Quote:
        c = self.contract(instrument)
        t = self.ib.reqTickers(c)[0]
        bid, ask = _num(t.bid), _num(t.ask)
        if bid is None or ask is None or ask < bid:
            # Pas de fourchette (marché fermé, données différées) : dernier prix connu.
            px = _num(t.marketPrice()) or _num(t.last) or _num(t.close)
            if px is None:
                raise RuntimeError(f"pas de prix pour {instrument} (abonnement aux données ?)")
            bid = ask = px
        when = t.time if isinstance(t.time, datetime) else datetime.now(timezone.utc)
        return Quote(instrument, bid, ask, when.astimezone(timezone.utc))

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        size, step = BAR_SIZES.get(granularity, BAR_SIZES["H1"])
        cls = asset_class(instrument)
        if cls == "action":
            factor, what, rth = (1.6 if granularity == "D" else 5.5), "TRADES", True
        elif cls == "crypto":
            factor, what, rth = 1.1, "AGGTRADES", False
        else:
            factor, what, rth = 1.5, "MIDPOINT", False
        days = math.ceil(step.total_seconds() * count * factor / 86400) + 2
        duration = f"{math.ceil(days / 365)} Y" if days > 365 else f"{days} D"
        bars = self.ib.reqHistoricalData(self.contract(instrument), endDateTime="", durationStr=duration,
                                         barSizeSetting=size, whatToShow=what, useRTH=rth, formatDate=2)
        out = []
        for b in bars or []:
            d = b.date
            if isinstance(d, datetime):
                t = d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)
            elif isinstance(d, date):
                t = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            else:
                continue
            vol = _num(b.volume) or 0.0
            out.append(Candle(t, float(b.open), float(b.high), float(b.low), float(b.close), vol))
        # La dernière barre intraday est souvent en cours de formation : on la retire.
        if out and granularity != "D" and datetime.now(timezone.utc) - out[-1].time < step:
            out = out[:-1]
        return out[-count:]

    def get_positions(self) -> list[Position]:
        self._ensure()
        acct = self.accounts[0]
        items = [p for p in self.ib.portfolio(acct) if p.position]
        if items:
            return [Position(instrument_from_contract(p.contract), float(p.position),
                             float(p.averageCost or 0), float(p.unrealizedPNL or 0)) for p in items]
        return [Position(instrument_from_contract(p.contract), float(p.position), float(p.avgCost or 0), 0.0)
                for p in self.ib.positions(acct) if p.position]

    def is_market_open(self, instrument: str, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        if asset_class(instrument) == "crypto":
            return True
        try:
            d = self.details(instrument)
        except KeyError:
            return False
        # Actions : séance régulière (liquidHours) ; forex et or : heures de cotation.
        sessions = d.liquidSessions() if asset_class(instrument) == "action" else d.tradingSessions()
        return any(s.start <= now < s.end for s in sessions)

    def get_instrument_info(self, instrument: str) -> dict:
        self.contract(instrument)  # lève KeyError si IBKR ne connaît pas l'instrument
        info = super().get_instrument_info(instrument)
        info.update({"tradable": True, "conId": getattr(self.contract(instrument), "conId", None)})
        return info

    # --- écriture -------------------------------------------------------------------------
    def _wait(self, trade) -> str:
        deadline = _time.time() + self.order_wait
        while _time.time() < deadline:
            status = trade.orderStatus.status
            if status in ("Filled", "Cancelled", "ApiCancelled", "Inactive"):
                return status
            self.sleep(0.5)
        return trade.orderStatus.status

    @staticmethod
    def _why(trade) -> str:
        msgs = [e.message for e in getattr(trade, "log", []) if getattr(e, "message", "")]
        return msgs[-1] if msgs else trade.orderStatus.status

    def _new_id(self) -> int:
        return self.ib.client.getReqId()

    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult:
        self._ensure()
        self.assert_demo()  # double vérification avant toute écriture
        lib = self.lib
        try:
            c = self.contract(instrument)
        except KeyError as exc:
            return OrderResult(False, message=str(exc))
        action, reverse = ("BUY", "SELL") if units > 0 else ("SELL", "BUY")
        qty = abs(units)

        if asset_class(instrument) == "crypto":
            if units < 0:
                return OrderResult(False, message="vente à découvert crypto impossible")
            q = self.get_quote(instrument)
            order = lib.LimitOrder("BUY", qty, self._round(instrument, q.ask * 1.01), tif="IOC",
                                   orderRef=ORDER_REF)
            trade = self.ib.placeOrder(c, order)
            status = self._wait(trade)
            if status != "Filled":
                return OrderResult(False, str(order.orderId), message=f"crypto non rempli : {self._why(trade)}")
            return OrderResult(True, str(order.orderId), float(trade.orderStatus.avgFillPrice),
                               "rempli ; stop et objectif surveillés par le bot")

        parent = lib.MarketOrder(action, qty, orderId=self._new_id(), tif="DAY", transmit=False, orderRef=ORDER_REF)
        children = []
        if take_profit:
            children.append(lib.LimitOrder(reverse, qty, self._round(instrument, take_profit), orderId=self._new_id(),
                                           parentId=parent.orderId, tif="GTC", transmit=False, orderRef=ORDER_REF))
        children.append(lib.StopOrder(reverse, qty, self._round(instrument, stop_loss), orderId=self._new_id(),
                                      parentId=parent.orderId, tif="GTC", transmit=True, orderRef=ORDER_REF))
        trade = self.ib.placeOrder(c, parent)
        for o in children:
            self.ib.placeOrder(c, o)
        status = self._wait(trade)
        if status == "Filled":
            return OrderResult(True, str(parent.orderId), float(trade.orderStatus.avgFillPrice),
                               "rempli ; stop" + (" et objectif" if take_profit else "") + " posés chez IBKR",
                               {"ordres": [parent.orderId] + [o.orderId for o in children]})
        if status in ("Cancelled", "ApiCancelled", "Inactive"):
            return OrderResult(False, str(parent.orderId), message=f"refusé par IBKR : {self._why(trade)}")
        return OrderResult(True, str(parent.orderId), None, f"envoyé, en attente ({status})")

    def close_position(self, instrument: str) -> OrderResult:
        self._ensure()
        self.assert_demo()
        try:
            c = self.contract(instrument)
        except KeyError as exc:
            return OrderResult(False, message=str(exc))
        pos = [p for p in self.get_positions() if p.instrument == instrument]
        if not pos:
            return OrderResult(False, message="aucune position")
        # Le stop et l'objectif attachés seraient sinon exécutés en plus de la fermeture.
        for t in self.ib.openTrades():
            if getattr(t.contract, "conId", None) == getattr(c, "conId", None):
                self.ib.cancelOrder(t.order)
        units = pos[0].units
        action = "SELL" if units > 0 else "BUY"
        if asset_class(instrument) == "crypto":
            q = self.get_quote(instrument)
            order = self.lib.LimitOrder(action, abs(units), self._round(instrument, q.bid * 0.99), tif="IOC",
                                        orderRef=ORDER_REF)
        else:
            order = self.lib.MarketOrder(action, abs(units), tif="DAY", orderRef=ORDER_REF)
        trade = self.ib.placeOrder(c, order)
        status = self._wait(trade)
        if status == "Filled":
            return OrderResult(True, str(order.orderId), float(trade.orderStatus.avgFillPrice), "fermée")
        if status in ("Cancelled", "ApiCancelled", "Inactive"):
            return OrderResult(False, str(order.orderId), message=f"fermeture refusée : {self._why(trade)}")
        return OrderResult(True, str(order.orderId), None, f"fermeture envoyée ({status})")


__all__ = ["IBKRPaperBroker", "PAPER_PORTS", "LIVE_PORTS", "instrument_from_contract", "is_paper_account"]
