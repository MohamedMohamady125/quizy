#!/bin/sh
# Quizy one-step start: sets itself up on first run, then starts the game
# and opens it in your browser. Works on the Raspberry Pi, Linux and Mac.
cd "$(dirname "$0")"

if [ ! -d venv ]; then
    echo "Setting up Quizy (first run only)..."
    python3 -m venv venv
    echo "Installing the game..."
    venv/bin/pip install -q -r requirements.txt
fi

echo "Quizy is ready - starting the game."
( sleep 2
  open http://localhost:8080 2>/dev/null || xdg-open http://localhost:8080 2>/dev/null ) &
exec venv/bin/python run.py
