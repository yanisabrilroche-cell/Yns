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
python -m tradingbot.assistant --verifier
python -m tradingbot status
pause
