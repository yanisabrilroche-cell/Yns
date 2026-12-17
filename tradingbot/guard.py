"""Garde-fou : refuse en code tout ordre qui viole regles.md.

Le garde-fou ne fait confiance à rien de ce que renvoie Claude. Il est
volontairement simple, sans état et sans réseau : il reçoit un contexte
(compte, positions, prix, calendrier, compteur du jour) et renvoie un verdict.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .broker import Account, Position, Quote
from .data import EconomicEvent
from .models import Decision

RULES_BLOCK = re.compile(r"```yaml\s+regles\s*\n(.*?)```", re.DOTALL)

REQUIRED_KEYS = {
    "mode", "instruments_autorises", "taille_max_unites", "risque_max_par_trade_pct",
    "stop_obligatoire", "distance_stop_min_pct", "distance_stop_max_pct",
    "positions_ouvertes_max", "une_position_par_instrument", "trades_max_par_jour",
    "perte_max_journaliere_pct", "heures_trading_utc", "jours_trading", "blackout_news_minutes",
}


class RulesError(ValueError):
    pass


@dataclass(frozen=True)
class Rules:
    mode: str
    instruments_autorises: tuple[str, ...]
    taille_max_unites: float
    risque_max_par_trade_pct: float
    stop_obligatoire: bool
    distance_stop_min_pct: float
    distance_stop_max_pct: float
    positions_ouvertes_max: int
    une_position_par_instrument: bool
    trades_max_par_jour: int
    perte_max_journaliere_pct: float
    heures_trading_utc: tuple[int, int]
    jours_trading: tuple[int, ...]
    blackout_news_minutes: int
    # Règles facultatives (valeurs par défaut = désactivées).
    ratio_rr_min: float = 0.0
    objectif_obligatoire: bool = False
    kill_zones_ny: tuple[tuple[float, float], ...] = ()


NY = ZoneInfo("America/New_York")


def _hour(value) -> float:
    """Accepte 7, 7.5 ou "07:30"."""
    if isinstance(value, str):
        hh, _, mm = value.partition(":")
        return int(hh) + int(mm or 0) / 60
    return float(value)


def parse_rules(markdown: str) -> Rules:
    m = RULES_BLOCK.search(markdown)
    if not m:
        raise RulesError("Bloc ```yaml regles introuvable dans regles.md")
    data = yaml.safe_load(m.group(1)) or {}
    missing = REQUIRED_KEYS - data.keys()
    if missing:
        raise RulesError(f"Règles manquantes : {sorted(missing)}")
    if data["mode"] != "demo":
        raise RulesError("regles.md : seul mode: demo est accepté")
    h = data["heures_trading_utc"]
    return Rules(
        mode=data["mode"],
        instruments_autorises=tuple(data["instruments_autorises"]),
        taille_max_unites=float(data["taille_max_unites"]),
        risque_max_par_trade_pct=float(data["risque_max_par_trade_pct"]),
        stop_obligatoire=bool(data["stop_obligatoire"]),
        distance_stop_min_pct=float(data["distance_stop_min_pct"]),
        distance_stop_max_pct=float(data["distance_stop_max_pct"]),
        positions_ouvertes_max=int(data["positions_ouvertes_max"]),
        une_position_par_instrument=bool(data["une_position_par_instrument"]),
        trades_max_par_jour=int(data["trades_max_par_jour"]),
        perte_max_journaliere_pct=float(data["perte_max_journaliere_pct"]),
        heures_trading_utc=(int(h[0]), int(h[1])),
        jours_trading=tuple(int(d) for d in data["jours_trading"]),
        blackout_news_minutes=int(data["blackout_news_minutes"]),
        ratio_rr_min=float(data.get("ratio_rr_min", 0) or 0),
        objectif_obligatoire=bool(data.get("objectif_obligatoire", False)),
        kill_zones_ny=tuple((_hour(a), _hour(b)) for a, b in (data.get("kill_zones_ny") or [])),
    )


def load_rules(path: Path) -> Rules:
    return parse_rules(Path(path).read_text(encoding="utf-8"))


@dataclass
class GuardContext:
    now: datetime  # UTC, timezone-aware
    account: Account
    positions: list[Position]
    quote: Quote | None
    events: list[EconomicEvent]
    trades_today: int
    day_start_nav: float
    kill_switch: bool = False


@dataclass
class GuardVerdict:
    approved: bool
    violations: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.approved


def quote_to_account_rate(instrument: str, account_currency: str, price: float) -> float | None:
    """Facteur pour convertir un montant en devise de cotation vers la devise du compte."""
    base, quote = instrument.split("_")
    if account_currency == quote:
        return 1.0
    if account_currency == base:
        return 1.0 / price
    return None  # conversion inconnue : le garde-fou refusera, par prudence


def check(decision: Decision, rules: Rules, ctx: GuardContext) -> GuardVerdict:
    v: list[str] = []

    if ctx.kill_switch:
        return GuardVerdict(False, ["arrêt d'urgence actif"])

    if decision.action == "HOLD":
        return GuardVerdict(True)

    inst = decision.instrument or ""
    if inst not in rules.instruments_autorises:
        v.append(f"instrument {inst!r} non autorisé")

    if decision.action == "CLOSE":
        # Réduire le risque est toujours permis, à condition que la position existe.
        if not any(p.instrument == inst for p in ctx.positions):
            v.append(f"aucune position ouverte sur {inst}")
        return GuardVerdict(not v, v)

    # --- BUY / SELL : ouverture de position ---------------------------------
    if ctx.quote is None or ctx.quote.instrument != inst:
        return GuardVerdict(False, v + [f"pas de prix disponible pour {inst}"])
    price = ctx.quote.ask if decision.action == "BUY" else ctx.quote.bid

    size = decision.taille
    if size is None or size <= 0:
        v.append("taille absente ou non positive")
    elif size > rules.taille_max_unites:
        v.append(f"taille {size:g} > max {rules.taille_max_unites:g}")
    elif size != int(size):
        v.append("taille doit être un nombre entier d'unités")

    stop = decision.stop
    if stop is None or stop <= 0:
        if rules.stop_obligatoire:
            v.append("stop obligatoire absent")
    else:
        if decision.action == "BUY" and stop >= price:
            v.append(f"stop {stop} doit être sous le prix d'achat {price}")
        if decision.action == "SELL" and stop <= price:
            v.append(f"stop {stop} doit être au-dessus du prix de vente {price}")
        dist_pct = abs(price - stop) / price * 100
        if dist_pct < rules.distance_stop_min_pct:
            v.append(f"stop trop proche ({dist_pct:.3f} % < {rules.distance_stop_min_pct} %)")
        if dist_pct > rules.distance_stop_max_pct:
            v.append(f"stop trop loin ({dist_pct:.3f} % > {rules.distance_stop_max_pct} %)")

        target = decision.objectif
        if target is None or target <= 0:
            if rules.objectif_obligatoire:
                v.append("objectif (take profit) obligatoire absent")
        else:
            if decision.action == "BUY" and target <= price:
                v.append(f"objectif {target} doit être au-dessus du prix d'achat {price}")
            elif decision.action == "SELL" and target >= price:
                v.append(f"objectif {target} doit être sous le prix de vente {price}")
            elif rules.ratio_rr_min > 0 and abs(price - stop) > 0:
                rr = abs(target - price) / abs(price - stop)
                if rr < rules.ratio_rr_min:
                    v.append(f"R:R {rr:.2f} < minimum {rules.ratio_rr_min:g}")

        if size and size > 0:
            rate = quote_to_account_rate(inst, ctx.account.currency, price)
            if rate is None:
                v.append(f"conversion {inst} -> {ctx.account.currency} inconnue : risque non calculable")
            else:
                risk = abs(price - stop) * size * rate
                max_risk = ctx.account.nav * rules.risque_max_par_trade_pct / 100
                if risk > max_risk:
                    v.append(f"risque {risk:.2f} {ctx.account.currency} > max {max_risk:.2f}")

    if len(ctx.positions) >= rules.positions_ouvertes_max:
        v.append(f"{len(ctx.positions)} positions ouvertes (max {rules.positions_ouvertes_max})")
    if rules.une_position_par_instrument and any(p.instrument == inst for p in ctx.positions):
        v.append(f"position déjà ouverte sur {inst}")
    if ctx.trades_today >= rules.trades_max_par_jour:
        v.append(f"{ctx.trades_today} trades aujourd'hui (max {rules.trades_max_par_jour})")

    if ctx.day_start_nav > 0:
        loss_pct = (ctx.day_start_nav - ctx.account.nav) / ctx.day_start_nav * 100
        if loss_pct >= rules.perte_max_journaliere_pct:
            v.append(f"perte du jour {loss_pct:.2f} % ≥ max {rules.perte_max_journaliere_pct} %")

    if ctx.now.weekday() not in rules.jours_trading:
        v.append("jour non autorisé")
    start, end = rules.heures_trading_utc
    if not (start <= ctx.now.hour < end):
        v.append(f"hors heures de trading ({start}h-{end}h UTC)")
    if rules.kill_zones_ny:
        ny = ctx.now.astimezone(NY)
        h = ny.hour + ny.minute / 60
        if not any(a <= h < b for a, b in rules.kill_zones_ny):
            zones = ", ".join(f"{a:g}h-{b:g}h" for a, b in rules.kill_zones_ny)
            v.append(f"hors kill zones ({zones} heure de New York ; il est {ny:%H:%M} à New York)")

    window = timedelta(minutes=rules.blackout_news_minutes)
    currencies = set(inst.split("_"))
    for ev in ctx.events:
        if ev.impact.lower() == "high" and ev.currency in currencies and abs(ev.time - ctx.now) <= window:
            v.append(f"blackout annonce : {ev.currency} {ev.title} à {ev.time:%H:%M} UTC")

    return GuardVerdict(not v, v)
