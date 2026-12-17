"""Assistant de configuration : pose les questions et écrit le fichier .env.

    python -m tradingbot.assistant                    # configuration guidée
    python -m tradingbot.assistant --activer-trading  # passe TRADING_ENABLED à true
    python -m tradingbot.assistant --lecture-seule    # repasse en lecture seule

Les secrets (mot de passe, clé API) sont saisis sans s'afficher et ne sont
écrits que dans .env, sur cette machine.
"""
from __future__ import annotations

import argparse
import getpass
import re
import shutil
import sys
from pathlib import Path
from typing import Callable

ENV = Path(".env")
EXAMPLE = Path(".env.example")


def update_env(text: str, values: dict[str, str]) -> str:
    """Remplace (ou ajoute) les lignes CLE=valeur, sans toucher au reste du fichier."""
    for key, value in values.items():
        line = f"{key}={value}"
        pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
        if pattern.search(text):
            text = pattern.sub(lambda _m: line, text, count=1)
        else:
            text = text.rstrip("\n") + f"\n{line}\n"
    return text


def read_env_value(text: str, key: str) -> str:
    m = re.search(rf"^{re.escape(key)}=(.*)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def ask_yes(question: str, default: bool, ask: Callable[[str], str] = input) -> bool:
    suffix = " (O/n) " if default else " (o/N) "
    answer = ask(question + suffix).strip().lower()
    return default if not answer else answer[0] in "oy"


def configure(ask: Callable[[str], str] = input, ask_secret: Callable[[str], str] = getpass.getpass,
              env: Path = ENV, example: Path = EXAMPLE, out: Callable[[str], None] = print) -> dict[str, str]:
    out("=" * 64)
    out(" Configuration du bot de trading (compte DÉMO uniquement)")
    out("=" * 64)
    if not env.exists():
        shutil.copy(example, env)
    text = env.read_text(encoding="utf-8")
    values: dict[str, str] = {"BROKER": "mt5", "TRADING_ENABLED": "false"}

    out("\n1) MetaTrader 5")
    out("   Le plus simple : ouvrez MT5, connectez-vous à votre compte DÉMO,")
    out("   puis cliquez sur « Trading algorithmique » pour qu'il soit vert.")
    if ask_yes("   MT5 est-il ouvert et connecté à votre compte démo ?", True, ask):
        values.update({"MT5_LOGIN": "", "MT5_PASSWORD": "", "MT5_SERVER": ""})
        out("   -> Le bot utilisera le compte ouvert dans MT5. Rien d'autre à saisir.")
    else:
        out("   Saisissez les identifiants du compte DÉMO (le mot de passe ne s'affiche pas).")
        values["MT5_LOGIN"] = ask("   Numéro de compte : ").strip()
        values["MT5_PASSWORD"] = ask_secret("   Mot de passe principal : ").strip()
        values["MT5_SERVER"] = ask("   Serveur (exactement comme dans MT5, ex. Courtier-Demo) : ").strip()

    out("\n2) Clé API Claude")
    current = read_env_value(text, "ANTHROPIC_API_KEY")
    out("   Créez-la sur https://console.anthropic.com (rubrique « API Keys »).")
    out("   Collez-la puis appuyez sur Entrée : elle ne s'affiche pas, c'est normal.")
    if current:
        out("   (Une clé est déjà enregistrée : appuyez juste sur Entrée pour la garder.)")
    key = ask_secret("   Clé API : ").strip()
    if key:
        values["ANTHROPIC_API_KEY"] = key
    elif not current:
        out("   ⚠ Pas de clé : le bot ne pourra pas décider. Relancez l'assistant pour l'ajouter.")

    out("\n3) Alertes Telegram (facultatif, recommandé pour le bouton d'arrêt d'urgence)")
    if ask_yes("   Configurer Telegram maintenant ?", False, ask):
        out("   Créez un bot avec @BotFather (commande /newbot) et copiez son jeton.")
        values["TELEGRAM_BOT_TOKEN"] = ask_secret("   Jeton du bot : ").strip()
        out("   Envoyez un message à @userinfobot pour connaître votre identifiant.")
        values["TELEGRAM_CHAT_ID"] = ask("   Votre identifiant (chiffres) : ").strip()

    env.write_text(update_env(text, values), encoding="utf-8")
    out("\n✔ Configuration enregistrée dans .env (sur cet ordinateur uniquement).")
    out("  Le bot démarre en LECTURE SEULE : il décide et note tout, sans passer d'ordre.")
    return values


def set_trading(enabled: bool, env: Path = ENV, ask: Callable[[str], str] = input,
                out: Callable[[str], None] = print) -> bool:
    if not env.exists():
        out("Aucun fichier .env : lancez d'abord l'installation.")
        return False
    if enabled:
        out("Le bot va passer des ordres sur votre compte DÉMO, dans les limites de regles.md.")
        if not ask_yes("Confirmer l'activation du trading ?", False, ask):
            out("Rien n'a changé.")
            return False
    env.write_text(update_env(env.read_text(encoding="utf-8"), {"TRADING_ENABLED": str(enabled).lower()}),
                   encoding="utf-8")
    out("Trading ACTIVÉ (compte démo). Relancez le bot pour l'appliquer." if enabled
        else "Lecture seule rétablie. Relancez le bot pour l'appliquer.")
    return True


def check_connection(out: Callable[[str], None] = print) -> bool:
    """Teste la connexion au courtier configuré et affiche le compte."""
    from .broker import LiveAccountRefused, make_broker
    from .config import load_settings

    try:
        s = load_settings(str(ENV))
        b = make_broker(s)
        a = b.get_account()
    except LiveAccountRefused as exc:
        out(f"\n⛔ {exc}\n   Connectez MT5 à un compte DÉMO puis relancez.")
        return False
    except Exception as exc:
        out(f"\n⚠ Connexion impossible : {exc}")
        return False
    out(f"\n✔ Connecté : compte DÉMO, solde {a.balance:.2f} {a.currency}, {a.open_position_count} position(s).")
    for inst in s.instruments:
        try:
            q = b.get_quote(inst)
            out(f"   {inst:8} {q.bid} / {q.ask}")
        except Exception as exc:
            out(f"   {inst:8} indisponible chez ce courtier ({str(exc)[:80]})")
    return True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--activer-trading", action="store_true")
    g.add_argument("--lecture-seule", action="store_true")
    g.add_argument("--verifier", action="store_true", help="tester la connexion seulement")
    args = p.parse_args(argv)
    if args.activer_trading:
        return 0 if set_trading(True) else 1
    if args.lecture_seule:
        return 0 if set_trading(False) else 1
    if not args.verifier:
        configure()
    return 0 if check_connection() else 1


if __name__ == "__main__":
    sys.exit(main())
