#!/bin/bash
# Bot de trading (compte DÉMO) — fichier à double-cliquer sur Mac.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if [ ! -x .venv/bin/python ]; then
  echo "Le bot n'est pas installé : double-cliquez d'abord sur INSTALLER.command"
  read -r -p "Appuyez sur Entrée pour fermer."
  exit 1
fi
clear
echo "Bot de trading en marche (compte DÉMO). Gardez IB Gateway ouvert."
echo "Le Mac ne se mettra pas en veille tant que cette fenêtre est ouverte"
echo "(sauf si vous fermez le capot sans être branché sur secteur)."
echo "Pour l'arrêter : fermez cette fenêtre. Pour tout fermer d'urgence : ARRET_URGENCE.command"
echo
# caffeinate empêche la mise en veille pendant que le bot tourne.
caffeinate -i .venv/bin/python -m tradingbot run
echo
read -r -p "Appuyez sur Entrée pour fermer cette fenêtre."
