"""Orchestration d'un cycle : données -> Claude -> garde-fou -> exécution -> journal -> alerte."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from .broker import Broker
from .config import Settings
from .data import analyze_symbol, collect_snapshot
from .decision import DecisionEngine
from .executor import Executor
from .guard import GuardContext, Rules, check, load_rules
from .instruments import asset_class, quote_currency, quote_to_account_rate
from .journal import Journal
from .killswitch import KillSwitch
from .notifier import Notifier

log = logging.getLogger(__name__)


class TradingBot:
    def __init__(self, settings: Settings, broker: Broker, engine: DecisionEngine,
                 notifier: Notifier, http=None):
        broker.assert_demo()
        self.s = settings
        self.broker = broker
        self.engine = engine
        self.notifier = notifier
        self.http = http
        self.journal = Journal(settings.journal_file)
        self.kill_switch = KillSwitch(settings.kill_switch_file)
        self.executor = Executor(broker, self.kill_switch, settings.trading_enabled)
        # Outil analyser_instrument : Claude peut analyser n'importe quel ticker pendant le cycle.
        if getattr(engine, "tool_handler", "absent") is None:
            engine.tool_handler = lambda inst: analyze_symbol(self.broker, inst, self._cycle_now)
        self._cycle_now: datetime | None = None

    # --- état persistant (data/state.json) ------------------------------------
    # {"day": "2026-12-17", "start_nav": 10000, "peak_nav": 10250,
    #  "ouvertes": {"XOM": {"risque": 95.0, "theme": "petrole-hausse", "stop": 108.5, "objectif": 125.0,
    #                       "sens": 1, "ouverte_le": "..."}}}
    def _load_state(self) -> dict:
        path = self.s.state_file
        return json.loads(path.read_text()) if path.exists() else {}

    def _save_state(self, state: dict) -> None:
        self.s.state_file.write_text(json.dumps(state, indent=2))

    def _day_start_nav(self, now: datetime, nav: float) -> float:
        state = self._load_state()
        today = now.date().isoformat()
        if state.get("day") != today:
            state.update({"day": today, "start_nav": nav})
        state["peak_nav"] = max(float(state.get("peak_nav") or 0), nav)
        self._save_state(state)
        return float(state["start_nav"])

    def _circuit_breaker(self, rules: Rules, nav: float, start_nav: float) -> str | None:
        """Raison d'un arrêt d'urgence automatique, ou None."""
        if rules.arret_perte_journaliere_pct and start_nav > 0:
            loss = (start_nav - nav) / start_nav * 100
            if loss >= rules.arret_perte_journaliere_pct:
                return f"perte du jour {loss:.2f} % ≥ {rules.arret_perte_journaliere_pct:g} %"
        peak = float(self._load_state().get("peak_nav") or 0)
        if rules.arret_drawdown_pct and peak > 0:
            dd = (peak - nav) / peak * 100
            if dd >= rules.arret_drawdown_pct:
                return f"baisse de {dd:.2f} % depuis le plus haut ({peak:.2f}) ≥ {rules.arret_drawdown_pct:g} %"
        return None

    def _sync_open(self, positions) -> dict:
        """Oublie les positions fermées (stop, objectif, fermeture manuelle) et renvoie les ouvertes."""
        state = self._load_state()
        held = {p.instrument for p in positions}
        ouvertes = {k: v for k, v in state.get("ouvertes", {}).items() if k in held}
        if ouvertes != state.get("ouvertes", {}):
            state["ouvertes"] = ouvertes
            self._save_state(state)
        return ouvertes

    def _record_open(self, decision, verdict, now: datetime) -> None:
        state = self._load_state()
        state.setdefault("ouvertes", {})[decision.instrument] = {
            "risque": verdict.risque, "theme": verdict.theme, "stop": decision.stop,
            "objectif": decision.objectif, "sens": 1 if decision.action == "BUY" else -1,
            "etoiles": decision.etoiles, "ouverte_le": now.isoformat(),
        }
        self._save_state(state)

    def _conversion_rates(self, account_ccy: str, instruments) -> dict[str, float]:
        """Taux devise de cotation -> devise du compte, via la paire de change du courtier.

        Exemple : compte en EUR, action XOM en USD -> 1 / prix de EUR_USD.
        Introuvable : le garde-fou refusera l'ordre (risque non calculable).
        """
        rates: dict[str, float] = {}
        for inst in instruments:
            q = quote_currency(inst)
            if q in rates or quote_to_account_rate(inst, account_ccy, 1.0) is not None:
                continue
            for pair, invert in ((f"{account_ccy}_{q}", True), (f"{q}_{account_ccy}", False)):
                try:
                    mid = self.broker.get_quote(pair).mid
                except Exception:
                    continue
                if mid > 0:
                    rates[q] = 1 / mid if invert else mid
                    break
        return rates

    def _managed_exits(self, positions, ouvertes: dict) -> list[dict]:
        """Ferme une position dont l'objectif ou le stop est atteint, si le courtier ne l'a pas fait.

        Filet de sécurité : la crypto chez Alpaca n'a pas d'ordre d'objectif, et un
        stop côté courtier peut avoir été annulé à la main.
        """
        exits = []
        if not self.s.trading_enabled:
            return exits
        for p in positions:
            o = ouvertes.get(p.instrument)
            if not o:
                continue
            try:
                q = self.broker.get_quote(p.instrument)
            except Exception as exc:
                log.warning("prix %s : %s", p.instrument, exc)
                continue
            px = q.bid if p.units > 0 else q.ask
            up = p.units > 0
            hit_tp = o.get("objectif") and (px >= o["objectif"] if up else px <= o["objectif"])
            hit_sl = o.get("stop") and (px <= o["stop"] if up else px >= o["stop"])
            if hit_tp or hit_sl:
                r = self.broker.close_position(p.instrument)
                exits.append({"instrument": p.instrument, "motif": "objectif" if hit_tp else "stop",
                              "prix": px, "ok": r.ok, "message": r.message})
        if exits:
            self.journal.write({"event": "sorties_gerees", "sorties": exits})
            self.notifier.send("🎯 Sorties gérées par le bot : " + ", ".join(
                f"{e['instrument']} ({e['motif']}, {e['message']})" for e in exits))
        return exits

    # --- arrêt d'urgence --------------------------------------------------
    def emergency_stop(self, reason: str, flatten: bool = True) -> list[str]:
        self.kill_switch.activate(reason)
        results = []
        if flatten and self.s.trading_enabled:
            for r in self.broker.close_all():
                results.append(r.message)
        self.journal.write({"event": "kill_switch", "reason": reason, "closed": results})
        self.notifier.send(f"🛑 Arrêt d'urgence activé ({reason}). Positions fermées : {results or 'aucune'}",
                           with_kill_button=False)
        return results

    def handle_commands(self) -> None:
        for cmd in self.notifier.poll_commands():
            if cmd == "kill":
                self.emergency_stop("bouton Telegram")
            elif cmd == "resume":
                self.kill_switch.reset()
                self.journal.write({"event": "kill_switch_reset", "by": "telegram"})
                self.notifier.send("▶️ Arrêt d'urgence levé : le bot reprend au prochain cycle.")
            elif cmd == "status":
                a = self.broker.get_account()
                self.notifier.send(f"Statut : NAV {a.nav} {a.currency}, positions {a.open_position_count}, "
                                   f"arrêt d'urgence {'ACTIF' if self.kill_switch.is_active() else 'inactif'}, "
                                   f"trading {'activé' if self.s.trading_enabled else 'lecture seule'}")

    # --- cycle ------------------------------------------------------------
    def run_cycle(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        self._cycle_now = now
        if self.kill_switch.is_active():
            entry = self.journal.write({"event": "cycle_skipped", "reason": "arrêt d'urgence actif"})
            log.warning("Cycle ignoré : arrêt d'urgence actif (%s)", self.kill_switch.reason())
            return entry

        rules_md = self.s.rules_file.read_text(encoding="utf-8")
        lessons_md = self.s.lessons_file.read_text(encoding="utf-8") if self.s.lessons_file.exists() else ""
        rules = load_rules(self.s.rules_file)

        # Arrêts automatiques et sorties gérées, avant de demander quoi que ce soit à Claude.
        account = self.broker.get_account()
        start_nav = self._day_start_nav(now, account.nav)
        reason = self._circuit_breaker(rules, account.nav, start_nav)
        if reason:
            self.emergency_stop(f"automatique : {reason}")
            return self.journal.write({"event": "cycle_skipped", "reason": f"arrêt automatique : {reason}"})
        positions = self.broker.get_positions()
        if self._managed_exits(positions, self._sync_open(positions)):
            positions = self.broker.get_positions()
        self._sync_open(positions)

        snapshot, events = collect_snapshot(self.broker, self.s.instruments, self.s.news_feeds,
                                            self.s.calendar_url, http=self.http, now=now)
        methode_md = self.s.methode_file.read_text(encoding="utf-8") if self.s.methode_file.exists() else ""
        decision, meta = self.engine.decide(rules_md, lessons_md, snapshot.to_dict(), self.journal.tail(20),
                                            methode_md)

        account = self.broker.get_account()
        positions = self.broker.get_positions()
        quote, info, market_open = None, None, None
        if decision.instrument and decision.action in ("BUY", "SELL"):
            inst = decision.instrument
            try:
                quote = self.broker.get_quote(inst)  # prix frais au moment de l'ordre
                market_open = self.broker.is_market_open(inst, now)
                if asset_class(inst) == "action":
                    info = self.broker.get_instrument_info(inst)
            except Exception as exc:
                log.warning("données %s : %s", inst, exc)
        ctx = GuardContext(
            now=now, account=account, positions=positions, quote=quote, events=events,
            trades_today=self.journal.trades_on(now.date()),
            day_start_nav=self._day_start_nav(now, account.nav),
            kill_switch=self.kill_switch.is_active(),
            open_risks=self._sync_open(positions),
            instrument_info=info,
            market_open=market_open,
            conversion_rates=self._conversion_rates(
                account.currency, [p.instrument for p in positions] + ([decision.instrument] if quote else [])),
        )
        verdict = check(decision, rules, ctx)
        report = self.executor.execute(decision, verdict)
        if decision.action in ("BUY", "SELL") and report and report.ok and not report.dry_run:
            self._record_open(decision, verdict, now)

        entry = self.journal.write({
            "event": "decision",
            "decision": decision.model_dump(),
            "guard": {"approved": verdict.approved, "violations": verdict.violations,
                      "risque": verdict.risque, "theme": verdict.theme},
            "execution": report.to_dict() if report else None,
            "account": vars(account),
            "claude": meta,
            "data_errors": snapshot.errors,
        })

        if decision.action != "HOLD":
            icon = "✅" if verdict.approved and report and report.ok else "⛔"
            self.notifier.send(
                f"{icon} {decision.action} {decision.instrument} {'★' * (decision.etoiles or 0)} "
                f"taille={decision.taille} stop={decision.stop} objectif={decision.objectif}"
                f"{' thème=' + decision.theme if decision.theme else ''}\n"
                f"Raison : {decision.raison}\n"
                f"Garde-fou : {'OK' if verdict.approved else '; '.join(verdict.violations)}\n"
                f"Exécution : {report.message if report else '-'}"
            )
        return entry
