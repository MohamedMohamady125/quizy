"""SQLite persistence layer.

The original spec kept everything in memory; professor accounts, a saved
question bank, an editable blacklist and saved settings all need to survive a
restart, so they live in a single SQLite file (`data/wapa.db`). Live *game*
state (players, scores, the running round) is still in-memory only — nothing
about a player is ever written to disk, exactly as the privacy rule requires.

sqlite3 is in the Python standard library: no new dependency, no server, one
file, and it runs fine on the Pi.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from . import config

_LOCAL = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    email              TEXT UNIQUE NOT NULL,
    display_name       TEXT NOT NULL,
    pw_hash            TEXT NOT NULL,
    pw_salt            TEXT NOT NULL,
    security_question  TEXT NOT NULL DEFAULT '',
    answer_hash        TEXT NOT NULL DEFAULT '',
    answer_salt        TEXT NOT NULL DEFAULT '',
    recovery_hash      TEXT NOT NULL DEFAULT '',
    recovery_salt      TEXT NOT NULL DEFAULT '',
    is_admin           INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS quizzes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id    INTEGER,
    title       TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS questions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id        INTEGER NOT NULL,
    position       INTEGER NOT NULL DEFAULT 0,
    type           TEXT NOT NULL,
    text           TEXT NOT NULL,
    timer          INTEGER NOT NULL DEFAULT 20,
    max_points     INTEGER NOT NULL DEFAULT 1000,
    options_json   TEXT,
    correct_index  INTEGER,
    correct_bool   INTEGER,
    accepted_json  TEXT,
    media          TEXT,
    FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blacklist (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    word        TEXT UNIQUE NOT NULL,
    added_by    INTEGER,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL is preferred (better concurrency) but some filesystems can't support
    # its shared-memory file; fall back to the default rollback journal there.
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass
    return conn


def get_db() -> sqlite3.Connection:
    """One connection per thread (Flask serves each request on its own thread)."""
    conn = getattr(_LOCAL, "conn", None)
    if conn is None:
        conn = _LOCAL.conn = _connect()
    return conn


def init_db() -> None:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = get_db()
    conn.executescript(SCHEMA)
    conn.commit()
    _seed(conn)


def _seed(conn: sqlite3.Connection) -> None:
    """First-run seed: default blacklist, and a starter quiz imported from the
    hard-coded data/questions.json so the game has content on a fresh install."""
    import json

    # --- blacklist defaults (from the original wordlist.py) -----------------
    have = conn.execute("SELECT COUNT(*) AS n FROM blacklist").fetchone()["n"]
    if have == 0:
        defaults = [
            "admin", "host", "server", "null", "undefined",
            "fuck", "shit", "bitch", "cunt", "nigger", "faggot",
            "nazi", "rape", "slut", "whore", "dick", "cock", "pussy",
        ]
        conn.executemany("INSERT OR IGNORE INTO blacklist(word) VALUES (?)",
                         [(w,) for w in defaults])
        conn.commit()

    # --- starter quiz -------------------------------------------------------
    have_q = conn.execute("SELECT COUNT(*) AS n FROM quizzes").fetchone()["n"]
    if have_q == 0:
        json_path = config.DB_PATH.parent / "questions.json"
        if json_path.exists():
            try:
                data = json.loads(json_path.read_text(encoding="utf-8"))
            except Exception:
                data = {"title": "Starter Quiz", "questions": []}
            title = data.get("title", "Starter Quiz")
            cur = conn.execute("INSERT INTO quizzes(owner_id, title) VALUES (NULL, ?)",
                              (title,))
            quiz_id = cur.lastrowid
            for pos, q in enumerate(data.get("questions", [])):
                conn.execute(
                    """INSERT INTO questions
                       (quiz_id, position, type, text, timer, max_points,
                        options_json, correct_index, correct_bool, accepted_json, media)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (quiz_id, pos, q.get("type", "classic"), q.get("text", ""),
                     int(q.get("timer", 20)), int(q.get("max_points", 1000)),
                     json.dumps(q["options"]) if q.get("options") is not None else None,
                     q.get("correct_index"),
                     1 if q.get("correct_bool") else (0 if q.get("correct_bool") is False else None),
                     json.dumps(q["accepted"]) if q.get("accepted") is not None else None,
                     q.get("media")))
            conn.commit()


# -- settings helpers -------------------------------------------------------
def get_setting(key: str, default: str | None = None) -> str | None:
    row = get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    conn = get_db()
    conn.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value))
    conn.commit()
