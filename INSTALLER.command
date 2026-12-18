#!/bin/bash
# Bot de trading (compte DÉMO) — fichier à double-cliquer sur Mac.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
clear
echo "================================================================"
echo "  Installation du bot de trading — compte DÉMO uniquement"
echo "================================================================"
echo
# Les fichiers téléchargés sont bloqués par macOS : on débloque ceux du bot.
xattr -dr com.apple.quarantine . 2>/dev/null
chmod +x ./*.command 2>/dev/null

if ! command -v uv >/dev/null 2>&1; then
  echo "Installation de l'outil Python (uv)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh || { echo "Échec : vérifiez votre connexion internet."; read -r -p "Entrée pour fermer."; exit 1; }
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

if [ ! -x .venv/bin/python ]; then
  echo "Préparation de Python (1 à 2 minutes la première fois)..."
  uv venv --python 3.12 .venv || { echo "Échec de la préparation de Python."; read -r -p "Entrée pour fermer."; exit 1; }
fi
echo "Installation des composants..."
uv pip install --python .venv/bin/python -r requirements.txt --quiet || { echo "Échec de l'installation des composants."; read -r -p "Entrée pour fermer."; exit 1; }

echo
.venv/bin/python -m tradingbot.assistant
echo
echo "================================================================"
echo "  Installation terminée."
echo "  Pour lancer le bot : double-cliquez sur DEMARRER.command"
echo "================================================================"
echo
read -r -p "Appuyez sur Entrée pour fermer cette fenêtre."
