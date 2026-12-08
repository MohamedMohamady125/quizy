"""In-memory data model (spec §4). Nothing here is pickled, logged, or
written to disk — the only export is the host-triggered CSV, built in memory."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Answer:
    question_index: int
    value: object               # str | int | list[int], depends on question type
    response_ms: int
    correct: bool
    points: int


@dataclass
class Player:
    sid: str                    # socket id, server-generated
    nickname: str               # <= 12 chars, filtered
    avatar_id: int              # 0..11
    score: int = 0
    streak: int = 0
    answers: list = field(default_factory=list)
    connected: bool = True

    def lobby_view(self) -> dict:
        """Minimal broadcast payload — never the whole Player (spec §13)."""
        return {"sid": self.sid, "nickname": self.nickname, "avatar_id": self.avatar_id}


@dataclass
class Question:
    type: str                   # "classic" | "truefalse" | "type" | "order"
    text: str
    timer: int                  # seconds
    max_points: int
    options: list | None = None       # classic: 4 strings; order: CORRECT sequence
    correct_index: int | None = None  # classic
    correct_bool: bool | None = None  # truefalse
    accepted: list | None = None      # type-answer
    media: str | None = None          # optional image filename in static/img/
