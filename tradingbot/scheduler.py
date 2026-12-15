"""Planificateur : un cycle de décision toutes les N minutes, écoute Telegram en continu."""
from __future__ import annotations

import logging
import time
import traceback
from typing import Callable

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, bot, cycle_minutes: int, poll_seconds: float = 5.0,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
                 max_consecutive_errors: int = 3):
        self.bot = bot
        self.interval = cycle_minutes * 60
        self.poll_seconds = poll_seconds
        self.clock = clock
        self.sleep = sleep
        self.max_errors = max_consecutive_errors
        self.errors = 0
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def tick(self, next_run: float) -> float:
        """Une itération ; renvoie l'heure du prochain cycle."""
        self.bot.handle_commands()
        if self.clock() < next_run:
            return next_run
        try:
            self.bot.run_cycle()
            self.errors = 0
        except Exception as exc:
            self.errors += 1
            log.error("Erreur de cycle : %s\n%s", exc, traceback.format_exc())
            self.bot.journal.write({"event": "error", "error": repr(exc)})
            self.bot.notifier.send(f"⚠️ Erreur de cycle ({self.errors}/{self.max_errors}) : {exc}")
            if self.errors >= self.max_errors:
                self.bot.emergency_stop(f"{self.errors} erreurs consécutives", flatten=False)
        return self.clock() + self.interval

    def run(self, max_ticks: int | None = None) -> None:
        next_run = self.clock()
        ticks = 0
        while not self._stop and (max_ticks is None or ticks < max_ticks):
            next_run = self.tick(next_run)
            ticks += 1
            self.sleep(self.poll_seconds)
