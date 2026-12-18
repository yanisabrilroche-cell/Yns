#!/bin/bash
# Bot de trading (compte DÉMO) — fichier à double-cliquer sur Mac.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if [ ! -x .venv/bin/python ]; then
  echo "Le bot n'est pas installé : double-cliquez d'abord sur INSTALLER.command"
  read -r -p "Appuyez sur Entrée pour fermer."
  exit 1
fi
.venv/bin/python -m tradingbot.assistant --verifier
.venv/bin/python -m tradingbot status
echo
read -r -p "Appuyez sur Entrée pour fermer cette fenêtre."
