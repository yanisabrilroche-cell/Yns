#!/bin/bash
# Bot de trading (compte DÉMO) — fichier à double-cliquer sur Mac.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if [ ! -x .venv/bin/python ]; then
  echo "Le bot n'est pas installé : double-cliquez d'abord sur INSTALLER.command"
  read -r -p "Appuyez sur Entrée pour fermer."
  exit 1
fi
echo "ARRÊT D'URGENCE : fermeture de toutes les positions et blocage du bot."
.venv/bin/python -m tradingbot stop
echo "Pour reprendre plus tard : REPRENDRE.command"
echo
read -r -p "Appuyez sur Entrée pour fermer cette fenêtre."
