"""Adaptateur MetaTrader 5 — comptes DÉMO uniquement, chez n'importe quel courtier MT5.

Fonctionne avec la bibliothèque officielle `MetaTrader5` (Windows uniquement),
qui pilote un terminal MT5 ouvert sur la même machine. Toutes les positions du
bot apparaissent dans le terminal et dans l'application mobile MT5 : connectez
celle-ci au même compte (le mot de passe « investisseur » donne un accès en
lecture seule).

Sécurité : le bot vérifie au démarrage et avant chaque ordre que le compte
connecté est un compte de DÉMO (account_info().trade_mode). Un compte réel ou
de concours est refusé.

Différences d'un courtier à l'autre, gérées ici :
- noms de symboles : EURUSD, EURUSD.m, EURUSDm, #XOM, XOM.US, GOLD... Le bot
  cherche le bon symbole automatiquement ; MT5_SYMBOLES force un nom
  (ex. "XAU_USD:GOLD,BTC_USD:BTCUSD.crypto") ;
- tailles en lots : le bot parle en unités (devise, onces, actions, BTC) et
  convertit avec la taille de contrat du symbole, arrondie vers le bas au pas
  de lot (le risque ne peut que diminuer) ;
- heure du serveur : MT5 donne les heures dans le fuseau du courtier
  (souvent UTC+2/+3). Le décalage est détecté sur les ticks récents, ou forcé
  par MT5_DECALAGE_SERVEUR_HEURES ;
- mode de remplissage des ordres (FOK, IOC, RETURN) : lu sur le symbole.
"""
from __future__ import annotations

import math
import re
import time as _time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from ..instruments import CRYPTO, METALS, asset_class, us_regular_hours
from .base import Account, Broker, Candle, LiveAccountRefused, OrderResult, Position, Quote

MAGIC = 20261217          # identifie les ordres du bot dans MT5
COMMENT = "claude-bot"
DEVIATION_POINTS = 20     # glissement de prix toléré à l'exécution
TICK_MAX_AGE = timedelta(minutes=10)  # au-delà, le marché est considéré fermé
DEMO_MODE = 0             # ACCOUNT_TRADE_MODE_DEMO
KNOWN_SUFFIXES = ("", "m", ".m", "-m", "_m", ".a", ".i", ".r", ".pro", ".raw", ".ecn", ".std", ".", "+",
                  ".us", ".nyse", ".nas", ".nasdaq", "-us", "_us", ".cash", ".crypto", "#")
KNOWN_PREFIXES = ("", "#", "_", ".")


def parse_symbol_overrides(text: str) -> dict[str, str]:
    """'XAU_USD:GOLD, BTC_USD:BTCUSD.crypto' -> {"XAU_USD": "GOLD", "BTC_USD": "BTCUSD.crypto"}"""
    out = {}
    for part in (text or "").split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().upper()] = v.strip()
    return out


def _core(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", name.upper())


def guess_instrument(symbol: str) -> str:
    """Nom du bot pour un symbole MT5 inconnu (position ouverte à la main)."""
    base = re.split(r"[.\-_+]", symbol.lstrip("#_."))[0].upper()
    if len(base) >= 6 and base[:3].isalpha() and base[3:6].isalpha():
        a, b = base[:3], base[3:6]
        if a in CRYPTO or a in METALS or b in {"USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "NZD"}:
            return f"{a}_{b}"
    return base


class MT5DemoBroker(Broker):
    name = "mt5-demo"

    def __init__(self, login: int | str, password: str, server: str, path: str | None = None,
                 symbol_overrides: dict[str, str] | None = None, server_offset_hours: float | None = None,
                 mt5: Any = None, clock: Callable[[], float] = _time.time):
        if (login or password or server) and not (login and password and server):
            raise ValueError("MT5_LOGIN, MT5_PASSWORD et MT5_SERVER vont ensemble : remplissez les trois, "
                             "ou aucun pour utiliser le compte déjà ouvert dans le terminal MT5.")
        if mt5 is None:
            try:
                import MetaTrader5 as mt5  # type: ignore[no-redef]
            except ImportError as exc:
                raise RuntimeError("Bibliothèque MetaTrader5 absente : `pip install MetaTrader5` "
                                   "(Windows uniquement, terminal MT5 installé).") from exc
        self.mt5 = mt5
        self.clock = clock
        self.overrides = {k.upper(): v for k, v in (symbol_overrides or {}).items()}
        self.forced_offset = server_offset_hours
        self._offset: float | None = None
        self._offset_checked = 0.0
        self._sym: dict[str, str] = {}   # instrument -> symbole MT5
        self._inst: dict[str, str] = {}  # symbole MT5 -> instrument
        # Sans identifiants : le bot se raccroche au compte déjà connecté dans le terminal MT5.
        kw: dict[str, Any] = {"login": int(login), "password": password, "server": server} if login else {}
        if path:
            kw["path"] = path
        if not mt5.initialize(**kw):
            raise RuntimeError(f"Connexion MT5 impossible : {mt5.last_error()}. Le terminal MT5 est-il "
                               "installé, ouvert et connecté au compte démo ?")
        self.assert_demo()

    # --- sécurité -----------------------------------------------------------
    @property
    def is_demo(self) -> bool:
        info = self.mt5.account_info()
        return info is not None and int(info.trade_mode) == DEMO_MODE

    def assert_demo(self) -> None:
        if not self.is_demo:
            info = self.mt5.account_info()
            self.mt5.shutdown()
            raise LiveAccountRefused(
                f"Compte MT5 {getattr(info, 'login', '?')} ({getattr(info, 'server', '?')}) : "
                "ce n'est pas un compte de DÉMO, connexion refusée.")

    # --- symboles -----------------------------------------------------------
    def symbol(self, instrument: str) -> str:
        """Trouve le symbole MT5 du courtier pour un instrument du bot."""
        if instrument in self._sym:
            return self._sym[instrument]
        name = self.overrides.get(instrument)
        if not name:
            target = instrument.replace("_", "")
            if self.mt5.symbol_info(target) is not None:
                name = target
            else:
                cands = []
                for s in self.mt5.symbols_get() or ():
                    n = s.name
                    for pre in KNOWN_PREFIXES:
                        if not n.upper().startswith(pre.upper() + target):
                            continue
                        rest = n[len(pre) + len(target):]
                        if rest.lower() in KNOWN_SUFFIXES:
                            cands.append(n)
                            break
                if not cands:
                    raise KeyError(f"{instrument} : aucun symbole correspondant chez ce courtier "
                                   f"(ajoutez-le à MT5_SYMBOLES, ex. {instrument}:NOM_MT5)")
                # Préfère un symbole visible et le nom le plus court.
                cands.sort(key=lambda n: (not getattr(self.mt5.symbol_info(n), "visible", False), len(n)))
                name = cands[0]
        self.mt5.symbol_select(name, True)  # l'ajoute à la fenêtre Market Watch
        if self.mt5.symbol_info(name) is None:
            raise KeyError(f"{instrument} : symbole MT5 {name!r} introuvable")
        self._sym[instrument], self._inst[name] = name, instrument
        return name

    def instrument(self, symbol: str) -> str:
        return self._inst.get(symbol) or guess_instrument(symbol)

    # --- heure du serveur ----------------------------------------------------
    def server_offset(self) -> timedelta:
        """Décalage heure serveur - UTC (MT5 date tout dans le fuseau du courtier)."""
        if self.forced_offset is not None:
            return timedelta(hours=self.forced_offset)
        now = self.clock()
        if self._offset is None or now - self._offset_checked > 3600:
            latest = 0
            for name in list(self._sym.values())[:10] or ["EURUSD"]:
                tick = self.mt5.symbol_info_tick(name)
                if tick is not None:
                    latest = max(latest, int(tick.time))
            if latest:
                hours = round((latest - now) / 1800) / 2  # au quart d'heure près : demi-heures
                if -12 <= hours <= 14:  # un tick vieux (week-end) donnerait une valeur absurde
                    self._offset = hours
            self._offset_checked = now
        return timedelta(hours=self._offset or 0)

    def _utc(self, server_ts: float) -> datetime:
        return datetime.fromtimestamp(server_ts, timezone.utc) - self.server_offset()

    # --- lecture --------------------------------------------------------------
    def get_account(self) -> Account:
        a = self.mt5.account_info()
        n = len(self.mt5.positions_get() or ())
        return Account(a.currency, float(a.balance), float(a.equity), n)

    def get_quote(self, instrument: str) -> Quote:
        sym = self.symbol(instrument)
        t = self.mt5.symbol_info_tick(sym)
        if t is None or not t.bid or not t.ask:
            raise RuntimeError(f"pas de prix pour {sym} ({self.mt5.last_error()})")
        return Quote(instrument, float(t.bid), float(t.ask), self._utc(t.time))

    def get_candles(self, instrument: str, granularity: str = "H1", count: int = 50) -> list[Candle]:
        tf = {"M5": "TIMEFRAME_M5", "M15": "TIMEFRAME_M15", "H1": "TIMEFRAME_H1", "H4": "TIMEFRAME_H4",
              "D": "TIMEFRAME_D1"}.get(granularity, "TIMEFRAME_H1")
        # Position 0 = bougie en cours, incomplète : on part de 1.
        rates = self.mt5.copy_rates_from_pos(self.symbol(instrument), getattr(self.mt5, tf), 1, count)
        if rates is None:
            return []
        out = []
        for r in rates:
            vol = float(r["real_volume"]) if r["real_volume"] else float(r["tick_volume"])
            out.append(Candle(self._utc(int(r["time"])), float(r["open"]), float(r["high"]),
                              float(r["low"]), float(r["close"]), vol))
        out.sort(key=lambda c: c.time)
        return out

    def get_positions(self) -> list[Position]:
        out: dict[str, Position] = {}
        for p in self.mt5.positions_get() or ():
            info = self.mt5.symbol_info(p.symbol)
            contract = float(getattr(info, "trade_contract_size", 1) or 1)
            inst = self.instrument(p.symbol)
            units = float(p.volume) * contract * (1 if int(p.type) == 0 else -1)
            prev = out.get(inst)
            if prev:  # plusieurs tickets sur le même symbole (comptes « hedging ») : on agrège
                total = prev.units + units
                avg = ((prev.avg_price * prev.units + float(p.price_open) * units) / total) if total else 0.0
                out[inst] = Position(inst, total, avg, prev.unrealized_pl + float(p.profit))
            else:
                out[inst] = Position(inst, units, float(p.price_open), float(p.profit))
        return list(out.values())

    def is_market_open(self, instrument: str, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        try:
            sym = self.symbol(instrument)
        except KeyError:
            return False
        info = self.mt5.symbol_info(sym)
        if info is None or int(info.trade_mode) != getattr(self.mt5, "SYMBOL_TRADE_MODE_FULL", 4):
            return False
        t = self.mt5.symbol_info_tick(sym)
        fresh = t is not None and abs(now - self._utc(t.time)) <= TICK_MAX_AGE
        if asset_class(instrument) == "action":
            return fresh and us_regular_hours(now)
        return fresh

    def get_instrument_info(self, instrument: str) -> dict:
        sym = self.symbol(instrument)
        info = self.mt5.symbol_info(sym)
        rates = self.mt5.copy_rates_from_pos(sym, self.mt5.TIMEFRAME_D1, 1, 20)
        # Sur un CFD, MT5 ne donne souvent que le nombre de ticks (tick_volume) : le volume
        # réel en actions est alors inconnu (None), et le garde-fou applique sa liste blanche.
        real = [float(r["close"]) * float(r["real_volume"]) for r in (rates if rates is not None else [])
                if r["real_volume"]]
        return {
            "tradable": int(info.trade_mode) == getattr(self.mt5, "SYMBOL_TRADE_MODE_FULL", 4),
            "volume_moyen_usd": sum(real) / len(real) if real else None,
            "symbole_mt5": sym,
            "taille_contrat": float(info.trade_contract_size),
            "lot_min": float(info.volume_min),
            "pas_de_lot": float(info.volume_step),
        }

    # --- écriture ---------------------------------------------------------------
    def _filling(self, info) -> int:
        m = int(getattr(info, "filling_mode", 0) or 0)
        if m & 1:
            return self.mt5.ORDER_FILLING_FOK
        if m & 2:
            return self.mt5.ORDER_FILLING_IOC
        return self.mt5.ORDER_FILLING_RETURN

    def units_to_lots(self, instrument: str, units: float) -> tuple[float, str | None]:
        """Unités du bot -> lots MT5, arrondis vers le bas au pas de lot. Renvoie (lots, erreur)."""
        info = self.mt5.symbol_info(self.symbol(instrument))
        contract = float(info.trade_contract_size or 1)
        step = float(info.volume_step or 0.01)
        lots = math.floor(abs(units) / contract / step + 1e-9) * step
        decimals = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
        lots = round(lots, decimals)
        if lots < float(info.volume_min):
            return 0.0, (f"taille trop petite pour ce courtier : {abs(units):g} unités = {abs(units) / contract:g} "
                         f"lot, minimum {info.volume_min} lot ({float(info.volume_min) * contract:g} unités)")
        if lots > float(info.volume_max):
            return 0.0, f"taille {lots} lots > maximum du courtier {info.volume_max}"
        return lots, None

    def _send(self, request: dict) -> Any:
        self.assert_demo()  # double vérification avant toute écriture
        return self.mt5.order_send(request)

    def place_market_order(self, instrument: str, units: float, stop_loss: float,
                           take_profit: float | None = None) -> OrderResult:
        try:
            sym = self.symbol(instrument)
        except KeyError as exc:
            return OrderResult(False, message=str(exc))
        info = self.mt5.symbol_info(sym)
        lots, err = self.units_to_lots(instrument, units)
        if err:
            return OrderResult(False, message=err)
        tick = self.mt5.symbol_info_tick(sym)
        buy = units > 0
        digits = int(info.digits)
        req = {
            "action": self.mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": lots,
            "type": self.mt5.ORDER_TYPE_BUY if buy else self.mt5.ORDER_TYPE_SELL,
            "price": float(tick.ask if buy else tick.bid),
            "sl": round(float(stop_loss), digits),
            "tp": round(float(take_profit), digits) if take_profit else 0.0,
            "deviation": DEVIATION_POINTS,
            "magic": MAGIC,
            "comment": COMMENT,
            "type_time": self.mt5.ORDER_TIME_GTC,
            "type_filling": self._filling(info),
        }
        r = self._send(req)
        if r is None:
            return OrderResult(False, message=f"order_send a échoué : {self.mt5.last_error()}")
        if int(r.retcode) != self.mt5.TRADE_RETCODE_DONE:
            return OrderResult(False, str(getattr(r, "order", "")) or None,
                               message=f"refusé par le courtier ({r.retcode}) : {r.comment}")
        return OrderResult(True, str(r.order), float(r.price), f"rempli ({lots} lot)",
                           {"lots": lots, "symbole": sym, "deal": getattr(r, "deal", None)})

    def close_position(self, instrument: str) -> OrderResult:
        try:
            sym = self.symbol(instrument)
        except KeyError as exc:
            return OrderResult(False, message=str(exc))
        tickets = [p for p in (self.mt5.positions_get(symbol=sym) or ())]
        if not tickets:
            return OrderResult(False, message="aucune position")
        info = self.mt5.symbol_info(sym)
        msgs, ok = [], True
        for p in tickets:
            tick = self.mt5.symbol_info_tick(sym)
            long_ = int(p.type) == 0
            r = self._send({
                "action": self.mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": float(p.volume),
                "type": self.mt5.ORDER_TYPE_SELL if long_ else self.mt5.ORDER_TYPE_BUY,
                "position": p.ticket, "price": float(tick.bid if long_ else tick.ask),
                "deviation": DEVIATION_POINTS, "magic": MAGIC, "comment": COMMENT,
                "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self._filling(info),
            })
            done = r is not None and int(r.retcode) == self.mt5.TRADE_RETCODE_DONE
            ok &= done
            msgs.append(f"ticket {p.ticket} {'fermé' if done else 'NON fermé : ' + str(getattr(r, 'comment', ''))}")
        return OrderResult(ok, message="; ".join(msgs))


__all__ = ["MT5DemoBroker", "parse_symbol_overrides", "guess_instrument", "MAGIC"]
