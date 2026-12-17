"""Orchestration d'un cycle : données -> Claude -> garde-fou -> exécution -> journal -> alerte."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from .broker import Broker
from .config import Settings
from .data import collect_snapshot
from .decision import DecisionEngine
from .executor import Executor
from .guard import GuardContext, check, load_rules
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

    # --- état journalier --------------------------------------------------
    def _day_start_nav(self, now: datetime, nav: float) -> float:
        path = self.s.state_file
        state = json.loads(path.read_text()) if path.exists() else {}
        today = now.date().isoformat()
        if state.get("day") != today:
            state = {"day": today, "start_nav": nav}
            path.write_text(json.dumps(state))
        return float(state["start_nav"])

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
        if self.kill_switch.is_active():
            entry = self.journal.write({"event": "cycle_skipped", "reason": "arrêt d'urgence actif"})
            log.warning("Cycle ignoré : arrêt d'urgence actif (%s)", self.kill_switch.reason())
            return entry

        rules_md = self.s.rules_file.read_text(encoding="utf-8")
        lessons_md = self.s.lessons_file.read_text(encoding="utf-8") if self.s.lessons_file.exists() else ""
        rules = load_rules(self.s.rules_file)

        snapshot, events = collect_snapshot(self.broker, self.s.instruments, self.s.news_feeds,
                                            self.s.calendar_url, http=self.http, now=now)
        methode_md = self.s.methode_file.read_text(encoding="utf-8") if self.s.methode_file.exists() else ""
        decision, meta = self.engine.decide(rules_md, lessons_md, snapshot.to_dict(), self.journal.tail(20),
                                            methode_md)

        account = self.broker.get_account()
        quote = None
        if decision.instrument and decision.action in ("BUY", "SELL"):
            try:
                quote = self.broker.get_quote(decision.instrument)  # prix frais au moment de l'ordre
            except Exception as exc:
                log.warning("prix %s : %s", decision.instrument, exc)
        ctx = GuardContext(
            now=now, account=account, positions=self.broker.get_positions(), quote=quote, events=events,
            trades_today=self.journal.trades_on(now.date()),
            day_start_nav=self._day_start_nav(now, account.nav),
            kill_switch=self.kill_switch.is_active(),
        )
        verdict = check(decision, rules, ctx)
        report = self.executor.execute(decision, verdict)

        entry = self.journal.write({
            "event": "decision",
            "decision": decision.model_dump(),
            "guard": {"approved": verdict.approved, "violations": verdict.violations},
            "execution": report.to_dict() if report else None,
            "account": vars(account),
            "claude": meta,
            "data_errors": snapshot.errors,
        })

        if decision.action != "HOLD":
            icon = "✅" if verdict.approved and report and report.ok else "⛔"
            self.notifier.send(
                f"{icon} {decision.action} {decision.instrument} taille={decision.taille} stop={decision.stop}\n"
                f"Raison : {decision.raison}\n"
                f"Garde-fou : {'OK' if verdict.approved else '; '.join(verdict.violations)}\n"
                f"Exécution : {report.message if report else '-'}"
            )
        return entry
