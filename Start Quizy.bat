@echo off
rem Quizy one-step start for Windows: sets itself up on the first run,
rem then starts the game and opens it in your browser.
cd /d "%~dp0"

set "PY=python"
py -3 --version >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python is not installed yet.
  echo Get it from https://www.python.org/downloads/ and during the install
  echo tick "Add python.exe to PATH". Then double-click this file again.
  pause
  exit /b 1
)

if not exist venv (
  echo Setting up Quizy - first run only...
  %PY% -m venv venv
  echo Installing the game...
  venv\Scripts\python -m pip install --quiet -r requirements.txt
)

echo Quizy is ready - starting the game.
start "" cmd /c "timeout /t 3 >nul & start "" http://localhost:8080"
venv\Scripts\python run.py
pause
