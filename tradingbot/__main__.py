"""Interface en ligne de commande.

    python -m tradingbot check     # test de connexion en LECTURE SEULE
    python -m tradingbot once      # un seul cycle de décision
    python -m tradingbot run       # boucle planifiée
    python -m tradingbot stop      # ARRÊT D'URGENCE (+ fermeture des positions)
    python -m tradingbot resume    # lève l'arrêt d'urgence
    python -m tradingbot status
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from .broker import make_broker
from .config import load_settings
from .guard import load_rules


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tradingbot", description="Bot de trading — DÉMO uniquement")
    p.add_argument("command", choices=["check", "once", "run", "stop", "resume", "status"])
    p.add_argument("--no-flatten", action="store_true", help="stop : ne pas fermer les positions")
    p.add_argument("--env", default=".env")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings(args.env)
    load_rules(settings.rules_file)  # échoue tôt si regles.md est invalide
    try:
        broker = make_broker(settings)
    except (RuntimeError, ValueError, ImportError, ConnectionError, OSError) as exc:
        # Message lisible pour un utilisateur non technique, sans trace Python.
        print(f"\nConnexion au courtier impossible : {exc}\n"
              "Vérifiez que le logiciel du courtier est ouvert et connecté au compte DÉMO, "
              "puis relancez.", file=sys.stderr)
        return 2

    if args.command == "check":
        acct = broker.get_account()
        print(f"Courtier : {broker.name} (démo={broker.is_demo})")
        print(f"Compte   : {acct}")
        print(f"Positions: {broker.get_positions()}")
        for inst in settings.instruments:
            try:
                q = broker.get_quote(inst)
                print(f"{inst:8} : bid {q.bid} / ask {q.ask} ({q.time:%Y-%m-%d %H:%M} UTC), "
                      f"marché {'ouvert' if broker.is_market_open(inst) else 'fermé'}")
            except Exception as exc:
                print(f"{inst:8} : ERREUR {exc}")
        print(f"Trading  : {'ACTIVÉ' if settings.trading_enabled else 'lecture seule'}")
        return 0

    from .bot import TradingBot
    from .decision import DecisionEngine
    from .notifier import Notifier

    notifier = Notifier(settings)
    engine = DecisionEngine(model=settings.claude_model, effort=settings.claude_effort) \
        if args.command in ("once", "run") else None
    bot = TradingBot(settings, broker, engine, notifier)

    if args.command == "stop":
        bot.emergency_stop("ligne de commande", flatten=not args.no_flatten)
        print("Arrêt d'urgence activé.")
    elif args.command == "resume":
        bot.kill_switch.reset()
        bot.journal.write({"event": "kill_switch_reset", "by": "cli"})
        print("Arrêt d'urgence levé.")
    elif args.command == "status":
        print(json.dumps({
            "compte": vars(broker.get_account()),
            "positions": [vars(x) for x in broker.get_positions()],
            "arret_urgence": bot.kill_switch.reason() or None,
            "trading_active": settings.trading_enabled,
        }, indent=2, ensure_ascii=False, default=str))
    elif args.command == "once":
        print(json.dumps(bot.run_cycle(), indent=2, ensure_ascii=False, default=str))
    elif args.command == "run":
        from .scheduler import Scheduler
        notifier.send(f"▶️ Bot démarré ({broker.name}, "
                      f"{'trading activé' if settings.trading_enabled else 'lecture seule'}).")
        Scheduler(bot, settings.cycle_minutes).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
