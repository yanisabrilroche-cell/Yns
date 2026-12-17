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
echo ARRET D'URGENCE : fermeture de toutes les positions et blocage du bot.
python -m tradingbot stop
echo Pour reprendre plus tard : REPRENDRE.bat
pause
