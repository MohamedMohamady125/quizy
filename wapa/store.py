"""CRUD for quizzes, questions, and the blacklist — the data the admin editor
reads and writes. Pure data access over the SQLite layer; no Flask here.

A question row is validated the same way the JSON bank was (mirrors
questions._validate) so a malformed question can never be saved and then crash
a live game.
"""
from __future__ import annotations

import json

from .db import get_db
from .models import Question

VALID_TYPES = {"classic", "truefalse", "type", "order"}


class ValidationError(ValueError):
    """Safe-to-display message for the editor."""


# -- validation -------------------------------------------------------------
def validate_question(d: dict) -> dict:
    """Normalise + validate one question dict from the editor. Returns a clean
    dict ready to persist. Raises ValidationError with a friendly message."""
    qtype = d.get("type")
    if qtype not in VALID_TYPES:
        raise ValidationError(f"Unknown question type: {qtype!r}")

    text = (d.get("text") or "").strip()
    if not text:
        raise ValidationError("Question text can't be empty.")

    try:
        timer = int(d.get("timer", 20))
        max_points = int(d.get("max_points", 1000))
    except (TypeError, ValueError):
        raise ValidationError("Timer and points must be numbers.")
    if timer <= 0:
        raise ValidationError("Timer must be a positive number of seconds.")
    if max_points <= 0:
        raise ValidationError("Points must be a positive number.")

    clean = {"type": qtype, "text": text, "timer": timer, "max_points": max_points,
             "options": None, "correct_index": None, "correct_bool": None,
             "accepted": None, "media": (d.get("media") or None)}

    if qtype == "classic":
        opts = [str(o).strip() for o in (d.get("options") or [])]
        if len(opts) != 4 or any(not o for o in opts):
            raise ValidationError("Classic questions need exactly 4 non-empty answers.")
        ci = d.get("correct_index")
        if not isinstance(ci, int) or not (0 <= ci < 4):
            raise ValidationError("Pick which of the 4 answers is correct.")
        clean["options"] = opts
        clean["correct_index"] = ci
    elif qtype == "truefalse":
        cb = d.get("correct_bool")
        if not isinstance(cb, bool):
            raise ValidationError("Choose True or False as the answer.")
        clean["correct_bool"] = cb
    elif qtype == "type":
        acc = [str(a).strip() for a in (d.get("accepted") or []) if str(a).strip()]
        if not acc:
            raise ValidationError("Add at least one accepted answer.")
        clean["accepted"] = acc
    elif qtype == "order":
        opts = [str(o).strip() for o in (d.get("options") or []) if str(o).strip()]
        if len(opts) < 2:
            raise ValidationError("Order questions need at least 2 steps, in the correct order.")
        clean["options"] = opts
    return clean


# -- quizzes ----------------------------------------------------------------
def list_quizzes(owner_id: int | None = None) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        """SELECT q.id, q.title, q.owner_id, q.updated_at,
                  (SELECT COUNT(*) FROM questions WHERE quiz_id = q.id) AS n,
                  u.display_name AS owner_name
           FROM quizzes q LEFT JOIN users u ON u.id = q.owner_id
           ORDER BY q.updated_at DESC""").fetchall()
    return [dict(r) for r in rows]


def get_quiz(quiz_id: int) -> dict | None:
    conn = get_db()
    q = conn.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if not q:
        return None
    rows = conn.execute(
        "SELECT * FROM questions WHERE quiz_id = ? ORDER BY position, id", (quiz_id,)
    ).fetchall()
    return {**dict(q), "questions": [_row_to_question_dict(r) for r in rows]}


def create_quiz(owner_id: int | None, title: str) -> int:
    title = (title or "").strip()[:60] or "Untitled quiz"
    conn = get_db()
    cur = conn.execute("INSERT INTO quizzes(owner_id, title) VALUES (?, ?)",
                       (owner_id, title))
    conn.commit()
    return cur.lastrowid


def rename_quiz(quiz_id: int, title: str) -> None:
    conn = get_db()
    conn.execute("UPDATE quizzes SET title = ?, updated_at = datetime('now') WHERE id = ?",
                 ((title or "").strip()[:60] or "Untitled quiz", quiz_id))
    conn.commit()


def delete_quiz(quiz_id: int) -> None:
    conn = get_db()
    conn.execute("DELETE FROM quizzes WHERE id = ?", (quiz_id,))
    conn.commit()


def _touch(conn, quiz_id: int) -> None:
    conn.execute("UPDATE quizzes SET updated_at = datetime('now') WHERE id = ?", (quiz_id,))


# -- questions --------------------------------------------------------------
def _row_to_question_dict(r) -> dict:
    return {
        "id": r["id"], "position": r["position"], "type": r["type"],
        "text": r["text"], "timer": r["timer"], "max_points": r["max_points"],
        "options": json.loads(r["options_json"]) if r["options_json"] else None,
        "correct_index": r["correct_index"],
        "correct_bool": None if r["correct_bool"] is None else bool(r["correct_bool"]),
        "accepted": json.loads(r["accepted_json"]) if r["accepted_json"] else None,
        "media": r["media"],
    }


def add_question(quiz_id: int, data: dict) -> int:
    clean = validate_question(data)
    conn = get_db()
    pos = conn.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 AS p FROM questions WHERE quiz_id = ?",
        (quiz_id,)).fetchone()["p"]
    cur = conn.execute(
        """INSERT INTO questions
           (quiz_id, position, type, text, timer, max_points,
            options_json, correct_index, correct_bool, accepted_json, media)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (quiz_id, pos, clean["type"], clean["text"], clean["timer"], clean["max_points"],
         json.dumps(clean["options"]) if clean["options"] is not None else None,
         clean["correct_index"],
         None if clean["correct_bool"] is None else int(clean["correct_bool"]),
         json.dumps(clean["accepted"]) if clean["accepted"] is not None else None,
         clean["media"]))
    _touch(conn, quiz_id)
    conn.commit()
    return cur.lastrowid


def update_question(question_id: int, data: dict) -> None:
    clean = validate_question(data)
    conn = get_db()
    row = conn.execute("SELECT quiz_id FROM questions WHERE id = ?", (question_id,)).fetchone()
    if not row:
        raise ValidationError("That question no longer exists.")
    conn.execute(
        """UPDATE questions SET type=?, text=?, timer=?, max_points=?,
           options_json=?, correct_index=?, correct_bool=?, accepted_json=?, media=?
           WHERE id = ?""",
        (clean["type"], clean["text"], clean["timer"], clean["max_points"],
         json.dumps(clean["options"]) if clean["options"] is not None else None,
         clean["correct_index"],
         None if clean["correct_bool"] is None else int(clean["correct_bool"]),
         json.dumps(clean["accepted"]) if clean["accepted"] is not None else None,
         clean["media"], question_id))
    _touch(conn, row["quiz_id"])
    conn.commit()


def delete_question(question_id: int) -> None:
    conn = get_db()
    row = conn.execute("SELECT quiz_id FROM questions WHERE id = ?", (question_id,)).fetchone()
    conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    if row:
        _touch(conn, row["quiz_id"])
    conn.commit()


def reorder_questions(quiz_id: int, ordered_ids: list[int]) -> None:
    conn = get_db()
    for pos, qid in enumerate(ordered_ids):
        conn.execute("UPDATE questions SET position = ? WHERE id = ? AND quiz_id = ?",
                     (pos, int(qid), quiz_id))
    _touch(conn, quiz_id)
    conn.commit()


def quiz_as_bank(quiz_id: int) -> tuple[str, list[Question]]:
    """Build the in-memory (title, [Question]) the GameRoom plays from a saved
    quiz. Used when a host starts a saved quiz instead of the JSON bank."""
    quiz = get_quiz(quiz_id)
    if not quiz:
        raise ValidationError("Quiz not found.")
    questions = [Question(
        type=q["type"], text=q["text"], timer=q["timer"], max_points=q["max_points"],
        options=q["options"], correct_index=q["correct_index"],
        correct_bool=q["correct_bool"], accepted=q["accepted"], media=q["media"],
    ) for q in quiz["questions"]]
    return quiz["title"], questions


# -- blacklist --------------------------------------------------------------
def list_blacklist() -> list[dict]:
    rows = get_db().execute(
        "SELECT id, word FROM blacklist ORDER BY word").fetchall()
    return [dict(r) for r in rows]


def blacklist_words() -> set[str]:
    return {r["word"] for r in get_db().execute("SELECT word FROM blacklist").fetchall()}


def add_blacklist_word(word: str, added_by: int | None = None) -> None:
    word = (word or "").strip().lower()
    if not word:
        raise ValidationError("Enter a word to block.")
    if len(word) > 40:
        raise ValidationError("That word is too long.")
    conn = get_db()
    conn.execute("INSERT OR IGNORE INTO blacklist(word, added_by) VALUES (?, ?)",
                 (word, added_by))
    conn.commit()


def remove_blacklist_word(word_id: int) -> None:
    conn = get_db()
    conn.execute("DELETE FROM blacklist WHERE id = ?", (word_id,))
    conn.commit()
