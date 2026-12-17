@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
title Installation du bot de trading (compte DEMO)
echo ================================================================
echo   Installation du bot de trading - compte DEMO uniquement
echo ================================================================
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python n'est pas installe : installation automatique en cours...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo.
    echo L'installation automatique a echoue.
    echo Installez Python depuis https://www.python.org/downloads/
    echo en cochant la case "Add Python to PATH", puis relancez INSTALLER.bat.
    pause
    exit /b 1
  )
  echo.
  echo Python est installe. FERMEZ cette fenetre et relancez INSTALLER.bat.
  pause
  exit /b 0
)
if not exist .venv\Scripts\activate.bat (
  echo Preparation de l'environnement Python...
  py -3 -m venv .venv
  if errorlevel 1 (
    echo Echec de la preparation de Python.
    pause
    exit /b 1
  )
)
call .venv\Scripts\activate.bat
echo Installation des composants (1 a 3 minutes)...
python -m pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet
if errorlevel 1 (
  echo Echec de l'installation des composants. Verifiez votre connexion internet et relancez.
  pause
  exit /b 1
)
echo.
python -m tradingbot.assistant
echo.
echo ================================================================
echo   Installation terminee.
echo   Pour lancer le bot : double-cliquez sur DEMARRER.bat
echo ================================================================
pause
