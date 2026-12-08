"""Professor / host accounts: sign-up, login, and password recovery.

No third-party auth library and no email server (there is no internet at game
time), so:

  * Passwords are hashed with PBKDF2-HMAC-SHA256 (stdlib `hashlib`), 200k
    iterations, a per-user random salt. The plain password is never stored.
  * Recovery works offline two ways, either is enough to reset a password:
        1. a security question + answer the professor set at sign-up, or
        2. a one-time recovery code shown once at sign-up (tell them to save it).
    Both are stored only as hashes, same scheme as the password.

Login state is a signed Flask session cookie, so `config.SECRET_KEY` must be set.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import re
import secrets

from flask import redirect, session, url_for

from .db import get_db

_ITERATIONS = 200_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# -- hashing ----------------------------------------------------------------
def _hash(value: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"),
                             bytes.fromhex(salt), _ITERATIONS)
    return dk.hex()


def _new_salt() -> str:
    return secrets.token_hex(16)


def _verify(value: str, salt: str, expected_hash: str) -> bool:
    if not salt or not expected_hash:
        return False
    return hmac.compare_digest(_hash(value, salt), expected_hash)


# -- validation -------------------------------------------------------------
class AuthError(ValueError):
    """Carries a human-readable, safe-to-display message."""


def _check_password(pw: str) -> None:
    if len(pw) < 8:
        raise AuthError("Password must be at least 8 characters.")
    if pw.lower() == pw or pw.upper() == pw or not any(c.isdigit() for c in pw):
        raise AuthError("Use upper- and lower-case letters and at least one number.")


# -- account creation -------------------------------------------------------
def create_user(email: str, display_name: str, password: str,
                security_question: str, security_answer: str) -> dict:
    """Create a professor account. Returns {'id', 'recovery_code'} — the
    recovery code is shown exactly once and never retrievable again."""
    email = (email or "").strip().lower()
    display_name = (display_name or "").strip()[:60]
    security_question = (security_question or "").strip()[:120]
    security_answer = (security_answer or "").strip()

    if not EMAIL_RE.match(email):
        raise AuthError("Enter a valid email address.")
    if not display_name:
        raise AuthError("Enter your name.")
    if not security_question or not security_answer:
        raise AuthError("Set a security question and answer for recovery.")
    _check_password(password)

    conn = get_db()
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        raise AuthError("An account with that email already exists.")

    pw_salt = _new_salt()
    ans_salt = _new_salt()
    rec_salt = _new_salt()
    recovery_code = "-".join(secrets.token_hex(2).upper() for _ in range(3))  # e.g. 1A2B-3C4D-5E6F

    # First account to ever register becomes an admin.
    is_admin = 0 if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() else 1

    cur = conn.execute(
        """INSERT INTO users
           (email, display_name, pw_hash, pw_salt, security_question,
            answer_hash, answer_salt, recovery_hash, recovery_salt, is_admin)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (email, display_name, _hash(password, pw_salt), pw_salt,
         security_question,
         _hash(security_answer.lower(), ans_salt), ans_salt,
         _hash(recovery_code, rec_salt), rec_salt, is_admin))
    conn.commit()
    return {"id": cur.lastrowid, "recovery_code": recovery_code, "is_admin": is_admin}


# -- login ------------------------------------------------------------------
def authenticate(email: str, password: str) -> dict:
    email = (email or "").strip().lower()
    row = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not row or not _verify(password, row["pw_salt"], row["pw_hash"]):
        raise AuthError("Email or password is incorrect.")
    return dict(row)


def login_session(user: dict) -> None:
    session.clear()
    session["uid"] = user["id"]
    session["name"] = user["display_name"]
    session["is_admin"] = bool(user["is_admin"])
    session.permanent = True


def logout_session() -> None:
    session.clear()


def current_user() -> dict | None:
    uid = session.get("uid")
    if uid is None:
        return None
    row = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return dict(row) if row else None


def login_required(view):
    @functools.wraps(view)
    def wrapped(*a, **kw):
        if session.get("uid") is None:
            return redirect(url_for("admin.login", next=_safe_path()))
        return view(*a, **kw)
    return wrapped


def _safe_path() -> str:
    from flask import request
    nxt = request.path
    return nxt if nxt.startswith("/") else "/admin"


# -- recovery ---------------------------------------------------------------
def get_security_question(email: str) -> str | None:
    row = get_db().execute("SELECT security_question FROM users WHERE email = ?",
                           ((email or "").strip().lower(),)).fetchone()
    return row["security_question"] if row else None


def reset_password(email: str, new_password: str, *,
                   security_answer: str | None = None,
                   recovery_code: str | None = None) -> None:
    """Reset a password after verifying EITHER the security answer OR the
    one-time recovery code."""
    email = (email or "").strip().lower()
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not row:
        raise AuthError("No account with that email.")

    ok = False
    if security_answer is not None and security_answer.strip():
        ok = _verify(security_answer.strip().lower(), row["answer_salt"], row["answer_hash"])
    if not ok and recovery_code is not None and recovery_code.strip():
        ok = _verify(recovery_code.strip().upper(), row["recovery_salt"], row["recovery_hash"])
    if not ok:
        raise AuthError("That answer or recovery code did not match.")

    _check_password(new_password)
    pw_salt = _new_salt()
    conn.execute("UPDATE users SET pw_hash = ?, pw_salt = ? WHERE id = ?",
                 (_hash(new_password, pw_salt), pw_salt, row["id"]))
    conn.commit()
