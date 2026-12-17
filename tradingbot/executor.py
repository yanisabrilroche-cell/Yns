"""Exécution des ordres approuvés par le garde-fou."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .broker import Broker
from .guard import GuardVerdict
from .killswitch import KillSwitch
from .models import Decision


@dataclass
class ExecutionReport:
    ok: bool
    dry_run: bool
    message: str
    order_id: str | None = None
    fill_price: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class Executor:
    def __init__(self, broker: Broker, kill_switch: KillSwitch, trading_enabled: bool):
        self.broker = broker
        self.kill_switch = kill_switch
        self.trading_enabled = trading_enabled

    def execute(self, decision: Decision, verdict: GuardVerdict) -> ExecutionReport | None:
        if decision.action == "HOLD":
            return None
        if not verdict.approved:
            return ExecutionReport(False, True, "refusé par le garde-fou : " + "; ".join(verdict.violations))
        # Dernières vérifications, indépendantes du garde-fou.
        if self.kill_switch.is_active():
            return ExecutionReport(False, True, "arrêt d'urgence actif")
        self.broker.assert_demo()
        if not self.trading_enabled:
            return ExecutionReport(True, True, "lecture seule (TRADING_ENABLED=false) : ordre non envoyé")

        if decision.action == "CLOSE":
            r = self.broker.close_position(decision.instrument)
        else:
            units = int(decision.taille) * (1 if decision.action == "BUY" else -1)
            r = self.broker.place_market_order(decision.instrument, units, decision.stop, decision.objectif)
        return ExecutionReport(r.ok, False, r.message, r.order_id, r.fill_price)
