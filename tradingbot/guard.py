"""Garde-fou : refuse en code tout ordre qui viole regles.md.

Le garde-fou ne fait confiance à rien de ce que renvoie Claude. Il est
volontairement simple, sans état et sans réseau : il reçoit un contexte
(compte, positions, prix, calendrier, compteur du jour, risques ouverts,
liquidité de l'instrument) et renvoie un verdict.

Les règles s'appliquent selon la classe d'actifs (voir instruments.py) :
forex, metal, crypto, action.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from .broker import Account, Position, Quote
from .data import EconomicEvent
from .instruments import (CLASSES, NY, asset_class, fractional_allowed, news_currencies, quote_currency,
                          quote_to_account_rate, us_regular_hours)
from .models import Decision

__all__ = ["Rules", "RulesError", "GuardContext", "GuardVerdict", "check", "parse_rules", "load_rules",
           "quote_to_account_rate"]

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
    taille_max_unites: float                 # forex uniquement (unités de devise)
    risque_max_par_trade_pct: float          # plafond absolu, toutes classes
    stop_obligatoire: bool
    distance_stop_min_pct: dict[str, float]  # par classe d'actifs
    distance_stop_max_pct: dict[str, float]
    positions_ouvertes_max: int
    une_position_par_instrument: bool
    trades_max_par_jour: int
    perte_max_journaliere_pct: float
    heures_trading_utc: tuple[int, int]      # forex et métaux
    jours_trading: tuple[int, ...]           # forex et métaux
    blackout_news_minutes: int
    # --- règles facultatives (valeurs par défaut = désactivées) ---
    ratio_rr_min: float = 0.0
    objectif_obligatoire: bool = False
    kill_zones_ny: tuple[tuple[float, float], ...] = ()   # forex et métaux
    etoiles_min: int = 0
    risque_par_etoiles_pct: dict[int, float] = field(default_factory=dict)
    risque_max_par_theme_pct: float = 0.0
    risque_total_max_pct: float = 0.0
    # actions
    actions_autorisees: str | tuple[str, ...] = ()        # "toutes" ou une liste
    actions_interdites: tuple[str, ...] = ()
    # Volume inconnu (CFD MetaTrader) : seules ces actions très liquides sont acceptées.
    actions_liquidite_garantie: tuple[str, ...] = ()
    action_prix_min: float = 0.0
    action_volume_moyen_min_usd: float = 0.0
    actions_vente_decouvert: bool = False
    gap_actions_pct: float = 0.0
    horaires_actions_ny: tuple[float, float] | None = None
    # actions + crypto
    crypto_vente_decouvert: bool = False
    exposition_max_par_position_pct: dict[str, float] = field(default_factory=dict)
    levier_max_actions_crypto: float = 0.0
    # arrêts automatiques (appliqués par le bot, pas par check())
    arret_perte_journaliere_pct: float = 0.0
    arret_drawdown_pct: float = 0.0


def _hour(value) -> float:
    """Accepte 7, 7.5 ou "07:30"."""
    if isinstance(value, str):
        hh, _, mm = value.partition(":")
        return int(hh) + int(mm or 0) / 60
    return float(value)


def _per_class(value, key: str) -> dict[str, float]:
    """Un nombre (même valeur pour toutes les classes) ou un dict {classe: valeur, defaut: valeur}."""
    if isinstance(value, dict):
        out = {}
        for c in CLASSES:
            v = value.get(c, value.get("defaut"))
            if v is None:
                raise RulesError(f"{key} : valeur manquante pour la classe {c!r} (ou ajoutez 'defaut')")
            out[c] = float(v)
        return out
    return {c: float(value) for c in CLASSES}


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
    g = data.get
    actions = g("actions_autorisees") or ()
    if isinstance(actions, str):
        if actions != "toutes":
            raise RulesError("actions_autorisees : 'toutes' ou une liste de tickers")
    else:
        actions = tuple(str(a).upper() for a in actions)
    ha = g("horaires_actions_ny")
    expo = g("exposition_max_par_position_pct") or {}
    return Rules(
        mode=data["mode"],
        instruments_autorises=tuple(data["instruments_autorises"]),
        taille_max_unites=float(data["taille_max_unites"]),
        risque_max_par_trade_pct=float(data["risque_max_par_trade_pct"]),
        stop_obligatoire=bool(data["stop_obligatoire"]),
        distance_stop_min_pct=_per_class(data["distance_stop_min_pct"], "distance_stop_min_pct"),
        distance_stop_max_pct=_per_class(data["distance_stop_max_pct"], "distance_stop_max_pct"),
        positions_ouvertes_max=int(data["positions_ouvertes_max"]),
        une_position_par_instrument=bool(data["une_position_par_instrument"]),
        trades_max_par_jour=int(data["trades_max_par_jour"]),
        perte_max_journaliere_pct=float(data["perte_max_journaliere_pct"]),
        heures_trading_utc=(int(h[0]), int(h[1])),
        jours_trading=tuple(int(d) for d in data["jours_trading"]),
        blackout_news_minutes=int(data["blackout_news_minutes"]),
        ratio_rr_min=float(g("ratio_rr_min", 0) or 0),
        objectif_obligatoire=bool(g("objectif_obligatoire", False)),
        kill_zones_ny=tuple((_hour(a), _hour(b)) for a, b in (g("kill_zones_ny") or [])),
        etoiles_min=int(g("etoiles_min", 0) or 0),
        risque_par_etoiles_pct={int(k): float(v) for k, v in (g("risque_par_etoiles_pct") or {}).items()},
        risque_max_par_theme_pct=float(g("risque_max_par_theme_pct", 0) or 0),
        risque_total_max_pct=float(g("risque_total_max_pct", 0) or 0),
        actions_autorisees=actions,
        actions_interdites=tuple(str(a).upper() for a in (g("actions_interdites") or ())),
        actions_liquidite_garantie=tuple(str(a).upper() for a in (g("actions_liquidite_garantie") or ())),
        action_prix_min=float(g("action_prix_min", 0) or 0),
        action_volume_moyen_min_usd=float(g("action_volume_moyen_min_usd", 0) or 0),
        actions_vente_decouvert=bool(g("actions_vente_decouvert", False)),
        gap_actions_pct=float(g("gap_actions_pct", 0) or 0),
        horaires_actions_ny=(_hour(ha[0]), _hour(ha[1])) if ha else None,
        crypto_vente_decouvert=bool(g("crypto_vente_decouvert", False)),
        exposition_max_par_position_pct={str(k): float(v) for k, v in expo.items()},
        levier_max_actions_crypto=float(g("levier_max_actions_crypto", 0) or 0),
        arret_perte_journaliere_pct=float(g("arret_perte_journaliere_pct", 0) or 0),
        arret_drawdown_pct=float(g("arret_drawdown_pct", 0) or 0),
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
    # Risque enregistré à l'ouverture de chaque position : {instrument: {"risque": x, "theme": "..."}}
    open_risks: dict[str, dict] = field(default_factory=dict)
    # Liquidité de l'instrument (actions) : tradable, volume_moyen_usd, shortable
    instrument_info: dict | None = None
    # Marché ouvert ? None = le garde-fou utilise sa propre horloge (séance US)
    market_open: bool | None = None
    # Taux de conversion devise de cotation -> devise du compte, fournis par le bot quand
    # ils ne se déduisent pas de l'instrument (ex. action en USD sur un compte en EUR).
    conversion_rates: dict[str, float] = field(default_factory=dict)


@dataclass
class GuardVerdict:
    approved: bool
    violations: list[str] = field(default_factory=list)
    risque: float | None = None   # perte au stop, en devise du compte
    theme: str | None = None

    def __bool__(self) -> bool:
        return self.approved


def _rate(inst: str, price: float, ctx: "GuardContext") -> float | None:
    r = quote_to_account_rate(inst, ctx.account.currency, price)
    return r if r is not None else ctx.conversion_rates.get(quote_currency(inst))


def _allowed(inst: str, cls: str, rules: Rules) -> bool:
    if cls == "action":
        if inst in rules.actions_interdites:
            return False
        return rules.actions_autorisees == "toutes" or inst in rules.actions_autorisees
    return inst in rules.instruments_autorises


def _open_risk(p: Position, ctx: GuardContext, rules: Rules) -> tuple[float, str]:
    """Risque restant d'une position ouverte. Inconnu (position ouverte à la main) : on compte le max."""
    r = ctx.open_risks.get(p.instrument)
    if r and r.get("risque") is not None:
        return float(r["risque"]), (r.get("theme") or p.instrument.lower())
    return ctx.account.nav * rules.risque_max_par_trade_pct / 100, p.instrument.lower()


def check(decision: Decision, rules: Rules, ctx: GuardContext) -> GuardVerdict:
    v: list[str] = []

    if ctx.kill_switch:
        return GuardVerdict(False, ["arrêt d'urgence actif"])

    if decision.action == "HOLD":
        return GuardVerdict(True)

    inst = decision.instrument or ""
    cls = asset_class(inst)

    if decision.action == "CLOSE":
        # Réduire le risque est toujours permis, à condition que la position existe.
        if not any(p.instrument == inst for p in ctx.positions):
            v.append(f"aucune position ouverte sur {inst}")
        return GuardVerdict(not v, v)

    # --- BUY / SELL : ouverture de position ---------------------------------
    if not _allowed(inst, cls, rules):
        v.append(f"instrument {inst!r} non autorisé")
    if ctx.quote is None or ctx.quote.instrument != inst:
        return GuardVerdict(False, v + [f"pas de prix disponible pour {inst}"])
    price = ctx.quote.ask if decision.action == "BUY" else ctx.quote.bid
    nav = ctx.account.nav

    if decision.action == "SELL":
        if cls == "action" and not rules.actions_vente_decouvert:
            v.append("vente à découvert d'actions non autorisée")
        if cls == "crypto" and not rules.crypto_vente_decouvert:
            v.append("vente à découvert de crypto non autorisée")

    size = decision.taille
    if size is None or size <= 0:
        v.append("taille absente ou non positive")
    elif not fractional_allowed(inst) and size != int(size):
        v.append("taille doit être un nombre entier d'unités")
    elif cls == "forex" and size > rules.taille_max_unites:
        v.append(f"taille {size:g} > max {rules.taille_max_unites:g}")

    if rules.etoiles_min:
        if decision.etoiles is None:
            v.append("note (étoiles) absente")
        elif decision.etoiles < rules.etoiles_min:
            v.append(f"{decision.etoiles} étoile(s) < minimum {rules.etoiles_min}")

    theme = decision.theme or inst.lower()
    risk = None
    rate = _rate(inst, price, ctx)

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
        if dist_pct < rules.distance_stop_min_pct[cls]:
            v.append(f"stop trop proche ({dist_pct:.3f} % < {rules.distance_stop_min_pct[cls]} %)")
        if dist_pct > rules.distance_stop_max_pct[cls]:
            v.append(f"stop trop loin ({dist_pct:.3f} % > {rules.distance_stop_max_pct[cls]} %)")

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
            if rate is None:
                v.append(f"conversion {inst} -> {ctx.account.currency} inconnue : risque non calculable")
            else:
                per_unit = abs(price - stop)
                if cls == "action":
                    # Une action peut ouvrir au-delà du stop (nuit, week-end) : on ajoute un gap.
                    per_unit += price * rules.gap_actions_pct / 100
                risk = per_unit * size * rate
                max_pct = rules.risque_max_par_trade_pct
                if decision.etoiles in rules.risque_par_etoiles_pct:
                    max_pct = min(max_pct, rules.risque_par_etoiles_pct[decision.etoiles])
                max_risk = nav * max_pct / 100
                if risk > max_risk:
                    v.append(f"risque {risk:.2f} {ctx.account.currency} > max {max_risk:.2f} ({max_pct:g} %)")

                open_r = [_open_risk(p, ctx, rules) for p in ctx.positions]
                if rules.risque_max_par_theme_pct:
                    same = sum(r for r, t in open_r if t == theme)
                    cap = nav * rules.risque_max_par_theme_pct / 100
                    if same + risk > cap:
                        v.append(f"risque du thème {theme!r} {same + risk:.2f} > max {cap:.2f}")
                if rules.risque_total_max_pct:
                    total = sum(r for r, _ in open_r)
                    cap = nav * rules.risque_total_max_pct / 100
                    if total + risk > cap:
                        v.append(f"risque total {total + risk:.2f} > max {cap:.2f}")

    # --- exposition (montant engagé) ---------------------------------------
    if size and size > 0 and rate is not None:
        notional = size * price * rate
        cap_pct = rules.exposition_max_par_position_pct.get(cls)
        if cap_pct and notional > nav * cap_pct / 100:
            v.append(f"exposition {notional:.0f} > {cap_pct:g} % du compte ({nav * cap_pct / 100:.0f})")
        if cls in ("action", "crypto") and rules.levier_max_actions_crypto:
            engaged = 0.0
            for p in ctx.positions:
                if asset_class(p.instrument) in ("action", "crypto"):
                    engaged += abs(p.units) * p.avg_price * (_rate(p.instrument, p.avg_price, ctx) or 1.0)
            cap = nav * rules.levier_max_actions_crypto
            if engaged + notional > cap:
                v.append(f"actions + crypto engagées {engaged + notional:.0f} > {cap:.0f} "
                         f"(levier max {rules.levier_max_actions_crypto:g})")

    # --- liquidité des actions ------------------------------------------------
    if cls == "action":
        info = ctx.instrument_info
        if not info:
            v.append("liquidité de l'action inconnue")
        else:
            if not info.get("tradable", False):
                v.append(f"{inst} non négociable chez le courtier")
            if decision.action == "SELL" and info.get("shortable") is False:
                v.append(f"{inst} non empruntable pour une vente à découvert")
            vol = info.get("volume_moyen_usd")
            if vol is None:
                if inst not in rules.actions_liquidite_garantie:
                    v.append(f"volume réel de {inst} inconnu (CFD) et absent de actions_liquidite_garantie")
            elif float(vol) < rules.action_volume_moyen_min_usd:
                v.append(f"volume moyen {float(vol) / 1e6:.1f} M$ < min "
                         f"{rules.action_volume_moyen_min_usd / 1e6:g} M$")
        if price < rules.action_prix_min:
            v.append(f"prix {price} < minimum {rules.action_prix_min:g} (pas de penny stocks)")

    # --- portefeuille ------------------------------------------------------------
    if len(ctx.positions) >= rules.positions_ouvertes_max:
        v.append(f"{len(ctx.positions)} positions ouvertes (max {rules.positions_ouvertes_max})")
    if rules.une_position_par_instrument and any(p.instrument == inst for p in ctx.positions):
        v.append(f"position déjà ouverte sur {inst}")
    if ctx.trades_today >= rules.trades_max_par_jour:
        v.append(f"{ctx.trades_today} trades aujourd'hui (max {rules.trades_max_par_jour})")

    if ctx.day_start_nav > 0:
        loss_pct = (ctx.day_start_nav - nav) / ctx.day_start_nav * 100
        if loss_pct >= rules.perte_max_journaliere_pct:
            v.append(f"perte du jour {loss_pct:.2f} % ≥ max {rules.perte_max_journaliere_pct} %")

    # --- horaires, selon la classe -------------------------------------------
    ny = ctx.now.astimezone(NY)
    ny_h = ny.hour + ny.minute / 60
    if cls in ("forex", "metal"):
        if ctx.now.weekday() not in rules.jours_trading:
            v.append("jour non autorisé")
        start, end = rules.heures_trading_utc
        if not (start <= ctx.now.hour < end):
            v.append(f"hors heures de trading ({start}h-{end}h UTC)")
        if rules.kill_zones_ny and not any(a <= ny_h < b for a, b in rules.kill_zones_ny):
            zones = ", ".join(f"{a:g}h-{b:g}h" for a, b in rules.kill_zones_ny)
            v.append(f"hors kill zones ({zones} heure de New York ; il est {ny:%H:%M} à New York)")
    elif cls == "action":
        is_open = ctx.market_open if ctx.market_open is not None else us_regular_hours(ctx.now)
        if not is_open:
            v.append("bourse US fermée")
        if rules.horaires_actions_ny:
            a, b = rules.horaires_actions_ny
            if not (a <= ny_h < b):
                v.append(f"hors horaires actions ({a:g}h-{b:g}h New York ; il est {ny:%H:%M})")
    # crypto : 24 h/24, 7 j/7 (seul le blackout des annonces s'applique)

    window = timedelta(minutes=rules.blackout_news_minutes)
    currencies = news_currencies(inst)
    for ev in ctx.events:
        if ev.impact.lower() == "high" and ev.currency in currencies and abs(ev.time - ctx.now) <= window:
            v.append(f"blackout annonce : {ev.currency} {ev.title} à {ev.time:%H:%M} UTC")

    return GuardVerdict(not v, v, risque=round(risk, 2) if risk is not None else None, theme=theme)
