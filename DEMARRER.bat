@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (
  echo Le bot n'est pas installe : double-cliquez d'abord sur INSTALLER.bat
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
title Bot de trading - en marche (fermez cette fenetre pour l'arreter)
echo Bot de trading en marche. Gardez MetaTrader 5 ouvert.
echo Pour l'arreter : fermez cette fenetre (les positions restent ouvertes avec leur stop).
echo Pour tout fermer d'urgence : ARRET_URGENCE.bat
echo.
python -m tradingbot run
pause
