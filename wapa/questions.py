"""Load and validate the question bank.

Two sources now exist:

  * `load_bank()` — the original hard-coded JSON file (data/questions.json). Kept
    for the first-run DB seed and for the unit tests, which must run with no DB.
  * `load_default_bank()` — the default *saved* quiz from the database, which is
    what a freshly launched host screen plays before anyone picks a quiz.

Both fail loudly on a malformed bank — a bad question must never reach a game.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .models import Question

log = logging.getLogger("wapa.questions")

BANK_PATH = Path(__file__).resolve().parent.parent / "data" / "questions.json"

VALID_TYPES = {"classic", "truefalse", "type", "order"}


class QuestionBankError(ValueError):
    pass


def _validate(raw: dict, i: int) -> Question:
    def bail(msg: str):
        raise QuestionBankError(f"question[{i}]: {msg}")

    qtype = raw.get("type")
    if qtype not in VALID_TYPES:
        bail(f"type must be one of {sorted(VALID_TYPES)}, got {qtype!r}")
    if not raw.get("text"):
        bail("missing 'text'")
    timer = raw.get("timer")
    if not isinstance(timer, int) or timer <= 0:
        bail("'timer' must be a positive int")
    max_points = raw.get("max_points")
    if not isinstance(max_points, int) or max_points <= 0:
        bail("'max_points' must be a positive int")

    if qtype == "classic":
        opts = raw.get("options")
        if not isinstance(opts, list) or len(opts) != 4:
            bail("classic needs exactly 4 'options'")
        ci = raw.get("correct_index")
        if not isinstance(ci, int) or not (0 <= ci < 4):
            bail("classic needs 'correct_index' in 0..3")
    elif qtype == "truefalse":
        if not isinstance(raw.get("correct_bool"), bool):
            bail("truefalse needs a boolean 'correct_bool'")
    elif qtype == "type":
        acc = raw.get("accepted")
        if not isinstance(acc, list) or not acc:
            bail("type needs a non-empty 'accepted' list")
    elif qtype == "order":
        opts = raw.get("options")
        if not isinstance(opts, list) or len(opts) < 2:
            bail("order needs 'options' (the correct sequence)")

    return Question(
        type=qtype,
        text=raw["text"],
        timer=timer,
        max_points=max_points,
        options=raw.get("options"),
        correct_index=raw.get("correct_index"),
        correct_bool=raw.get("correct_bool"),
        accepted=raw.get("accepted"),
        media=raw.get("media"),
    )


def load_bank(path: Path | None = None) -> tuple[str, list[Question]]:
    path = path or BANK_PATH
    data = json.loads(path.read_text(encoding="utf-8"))
    title = data.get("title", "Quizy Quiz")
    raw_qs = data.get("questions")
    if not isinstance(raw_qs, list) or not raw_qs:
        raise QuestionBankError("bank has no 'questions'")
    questions = [_validate(q, i) for i, q in enumerate(raw_qs)]
    return title, questions


def load_default_bank() -> tuple[str, list[Question]]:
    """The default saved quiz (lowest id = the first-run starter). Falls back to
    the JSON bank if the DB has no quizzes yet."""
    try:
        from .db import get_db
        from .store import quiz_as_bank
        row = get_db().execute("SELECT id FROM quizzes ORDER BY id LIMIT 1").fetchone()
        if row:
            return quiz_as_bank(row["id"])
    except Exception as e:  # pragma: no cover - defensive
        log.warning("falling back to JSON bank: %s", e)
    return load_bank()
