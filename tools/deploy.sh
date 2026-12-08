#!/usr/bin/env bash
# Sync the repo to the Pi and restart the service (spec §16).
set -euo pipefail
HOST="${1:-mohamed@wapa.local}"

rsync -az --delete \
  --exclude '.venv' --exclude '__pycache__' --exclude '.git' \
  ./ "$HOST:/opt/wapa/"

ssh "$HOST" '/opt/wapa/venv/bin/pip install -q -r /opt/wapa/requirements.txt && sudo systemctl restart wapa'

sleep 2
curl -fsS "http://${HOST#*@}:8080/healthz" && echo "  ✓ wapa is up"
