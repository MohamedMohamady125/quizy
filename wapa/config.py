"""Runtime configuration.

Live player data is still never persisted. What *is* persisted now lives in one
SQLite file: professor accounts, the saved question bank, the blacklist and
host settings (see db.py). The session-signing secret is generated once and
kept in data/secret.key so logins survive a restart.
"""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

HOST = "0.0.0.0"          # bind on all interfaces so phones on the LAN reach it
PORT = 8080

MAX_PLAYERS = 30          # classroom size (spec §1)
DEFAULT_TIMER = 20        # fallback seconds if a question omits its timer
NICKNAME_MAX = 12         # characters
AVATAR_COUNT = 12         # avatars 0..11 offered to players
PING_INTERVAL = 20        # seconds; client keep-alive

# In a packaged app (PyInstaller) __file__ lives in a throw-away unpack dir,
# so persistent data goes next to the executable instead.
if getattr(sys, "frozen", False):
    DATA_DIR = Path(sys.executable).resolve().parent / "data"
else:
    DATA_DIR = Path(__file__).resolve().parent.parent / "data"
# WAPA_DB_PATH lets a deployment (or a test) put the SQLite file somewhere other
# than data/wapa.db — useful when data/ sits on a filesystem that can't host a
# SQLite database (e.g. certain network mounts).
DB_PATH = Path(os.environ.get("WAPA_DB_PATH", str(DATA_DIR / "wapa.db")))
_SECRET_FILE = DATA_DIR / "secret.key"


def _load_secret() -> str:
    """Stable per-install secret for signing session cookies. Honour an env
    override (WAPA_SECRET_KEY) for deployments; otherwise generate once."""
    env = os.environ.get("WAPA_SECRET_KEY")
    if env:
        return env
    try:
        if _SECRET_FILE.exists():
            return _SECRET_FILE.read_text(encoding="utf-8").strip()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        _SECRET_FILE.write_text(key, encoding="utf-8")
        try:
            os.chmod(_SECRET_FILE, 0o600)
        except OSError:
            pass
        return key
    except OSError:
        # Read-only filesystem: fall back to an ephemeral key (sessions reset on
        # restart, but the app still runs).
        return secrets.token_hex(32)


SECRET_KEY = _load_secret()
