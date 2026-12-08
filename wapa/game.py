"""GameRoom — the in-memory state machine (spec §8).

One room per app process. Everything lives in memory; nothing is written to
disk. The server owns the clock: response times are stamped here on arrival,
never trusted from the client.
"""
from __future__ import annotations

import io
import csv
import logging
import random
import secrets
import threading
import time

from . import config
from .matching import is_match
from .models import Answer, Player
from .scoring import compute_points

log = logging.getLogger("wapa.game")

# Legal state moves. Anything not listed here raises (spec §8).
TRANSITIONS = {
    "IDLE": {"LOBBY"},
    "LOBBY": {"QUESTION"},
    "QUESTION": {"REVEAL"},
    "REVEAL": {"LEADERBOARD"},
    "LEADERBOARD": {"QUESTION", "WINNERS"},
    "WINNERS": {"IDLE", "LOBBY"},
}


class IllegalTransition(RuntimeError):
    pass


class GameRoom:
    def __init__(self, title: str, questions: list, hub):
        self.title = title
        self.questions = questions          # the playable round (classic in Phase B)
        self.hub = hub                      # I/O: broadcast / send_sid / send_host
        self.game_id = f"{secrets.randbelow(900000) + 100000}"
        self.state = "LOBBY"
        self.players: dict[str, Player] = {}
        self.current_index = -1
        self.question_started_at: float | None = None
        self.host_sid: str | None = None

        self._timer: threading.Timer | None = None
        self._answered: set[str] = set()    # sids that answered the current question
        self._lock = threading.RLock()

    # -- state machine ----------------------------------------------------
    def transition(self, new_state: str):
        if new_state not in TRANSITIONS.get(self.state, set()):
            raise IllegalTransition(f"{self.state} -> {new_state} is not allowed")
        log.info("room %s: %s -> %s", self.game_id, self.state, new_state)
        self.state = new_state

    # -- players ----------------------------------------------------------
    def _unique_nickname(self, raw: str) -> str:
        from .wordlist import is_blocked

        name = " ".join(raw.split())[: config.NICKNAME_MAX].strip()
        if not name:
            name = "Player"
        if is_blocked(name):
            raise ValueError("blocked")
        existing = {p.nickname for p in self.players.values()}
        if name not in existing:
            return name
        n = 2                                # duplicates get a suffix, never fail
        while f"{name[:config.NICKNAME_MAX - 2]} {n}" in existing:
            n += 1
        return f"{name[:config.NICKNAME_MAX - 2]} {n}"

    def add_player(self, sid: str, nickname: str, avatar_id: int) -> Player:
        with self._lock:
            if len(self.players) >= config.MAX_PLAYERS and sid not in self.players:
                raise ValueError("full")
            name = self._unique_nickname(nickname)
            avatar_id = int(avatar_id) % config.AVATAR_COUNT
            player = Player(sid=sid, nickname=name, avatar_id=avatar_id)
            self.players[sid] = player
            return player

    def reconnect(self, sid: str) -> Player | None:
        """A player who kept their sid in sessionStorage keeps their score."""
        p = self.players.get(sid)
        if p:
            p.connected = True
        return p

    def disconnect(self, sid: str):
        p = self.players.get(sid)
        if p:
            p.connected = False

    def lobby_payload(self) -> dict:
        ps = [p.lobby_view() for p in self.players.values() if p.connected]
        return {"t": "lobby", "players": ps, "count": len(ps)}

    def broadcast_lobby(self):
        self.hub.broadcast(self.lobby_payload())

    # -- round flow -------------------------------------------------------
    def start_game(self):
        with self._lock:
            if not self.players:
                raise ValueError("no_players")      # host cannot start empty
            self._ask_next()

    def _ask_next(self):
        self.current_index += 1
        if self.current_index >= len(self.questions):
            self._show_winners()
            return
        self.transition("QUESTION")
        self._answered.clear()
        self.question_started_at = time.monotonic()
        q = self.questions[self.current_index]

        # Per-type display options. For "order" the options list IS the correct
        # sequence, so we scramble it once (same scramble for host + every
        # player) and ship the mapping: order_map[display_pos] = original index.
        # The player taps items into a sequence of original indices; grading
        # (game._grade) treats value[i]==i as correct.
        options = q.options
        order_map = None
        if q.type == "truefalse":
            options = ["True", "False"]
        elif q.type == "order" and q.options:
            order_map = list(range(len(q.options)))
            random.shuffle(order_map)
            options = [q.options[i] for i in order_map]

        self._start_timer(q.timer)
        self.hub.broadcast({
            "t": "question",
            "index": self.current_index,
            "total": len(self.questions),
            "type": q.type,
            "text": q.text,
            "options": options,
            "order_map": order_map,
            "timer": q.timer,
            "max_points": q.max_points,
            "server_now": time.monotonic(),
        })
        self._broadcast_locked()

    def _start_timer(self, seconds: int):
        self._cancel_timer()
        self._timer = threading.Timer(seconds, self._on_timer_expire)
        self._timer.daemon = True
        self._timer.start()

    def _cancel_timer(self):
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def _on_timer_expire(self):
        with self._lock:
            if self.state == "QUESTION":
                self._reveal()

    def skip(self):
        """Host ends the current question early."""
        with self._lock:
            if self.state == "QUESTION":
                self._reveal()

    def extend(self, seconds: int):
        """Accessibility: add time to the running timer (spec §11.7)."""
        with self._lock:
            if self.state != "QUESTION" or self.question_started_at is None:
                return
            q = self.questions[self.current_index]
            q.timer += int(seconds)
            elapsed = time.monotonic() - self.question_started_at
            remaining = max(0.0, q.timer - elapsed)
            self._start_timer(remaining)
            self.hub.broadcast({"t": "extend", "timer": q.timer,
                                "server_now": time.monotonic(),
                                "started_at_offset": elapsed})

    # -- answers ----------------------------------------------------------
    def submit_answer(self, sid: str, value):
        with self._lock:
            if self.state != "QUESTION" or self.question_started_at is None:
                return
            player = self.players.get(sid)
            if player is None or sid in self._answered:
                return

            response_ms = int((time.monotonic() - self.question_started_at) * 1000)
            q = self.questions[self.current_index]
            correct, order_correct = self._grade(q, value)
            points = compute_points(
                correct=correct, response_ms=response_ms, timer_s=q.timer,
                max_points=q.max_points, qtype=q.type,
                order_correct=order_correct,
                order_total=len(q.options) if q.options else 0,
            )
            self._answered.add(sid)
            player.answers.append(Answer(self.current_index, value,
                                         response_ms, correct, points))
            player.score += points
            player.streak = player.streak + 1 if correct else 0

            self._broadcast_locked()
            # all connected players answered -> reveal immediately
            connected = [p for p in self.players.values() if p.connected]
            if connected and all(p.sid in self._answered for p in connected):
                self._reveal()

    def _grade(self, q, value) -> tuple[bool, int]:
        """Return (correct, order_correct_count)."""
        if q.type == "classic":
            return (isinstance(value, int) and value == q.correct_index), 0
        if q.type == "truefalse":
            return (bool(value) == q.correct_bool), 0
        if q.type == "type":
            return is_match(str(value), q.accepted or []), 0
        if q.type == "order":
            # value is a list of option indices in the player's chosen order
            correct_seq = list(range(len(q.options or [])))
            placed = sum(1 for i, v in enumerate(value or []) if i < len(correct_seq) and v == correct_seq[i])
            return (placed == len(correct_seq)), placed
        return False, 0

    def _broadcast_locked(self):
        total = len([p for p in self.players.values() if p.connected])
        self.hub.send_host({"t": "locked", "answered": len(self._answered),
                            "total": total})

    # -- reveal / leaderboard / winners ----------------------------------
    def _reveal(self):
        self._cancel_timer()
        self.transition("REVEAL")
        q = self.questions[self.current_index]

        distribution = [0, 0, 0, 0]
        if q.options and q.type == "classic":
            for p in self.players.values():
                for a in p.answers:
                    if a.question_index == self.current_index and isinstance(a.value, int) \
                            and 0 <= a.value < 4:
                        distribution[a.value] += 1

        # True/False gets its own two-bar distribution on the host reveal so it
        # reads as first-class as the classic chart. [true_count, false_count].
        tf_distribution = None
        if q.type == "truefalse":
            tf_distribution = [0, 0]
            for p in self.players.values():
                for a in p.answers:
                    if a.question_index == self.current_index:
                        tf_distribution[0 if bool(a.value) else 1] += 1

        # A human-readable correct answer for every question type (spec §5).
        correct_text = None
        if q.type == "classic" and q.options is not None:
            correct_text = q.options[q.correct_index]
        elif q.type == "truefalse":
            correct_text = "True" if q.correct_bool else "False"
        elif q.type == "type":
            correct_text = (q.accepted or [None])[0]
        elif q.type == "order" and q.options:
            correct_text = "  →  ".join(q.options)

        self.hub.send_host({
            "t": "reveal",
            "qtype": q.type,
            "correct_index": q.correct_index,
            "correct_bool": q.correct_bool,
            "correct_text": correct_text,
            "distribution": distribution,
            "tf_distribution": tf_distribution,
            "answered": len(self._answered),
            "total": len([p for p in self.players.values() if p.connected]),
        })
        # per-player result
        for p in self.players.values():
            last = next((a for a in reversed(p.answers)
                         if a.question_index == self.current_index), None)
            self.hub.send_sid(p.sid, {
                "t": "reveal",
                "correct_index": q.correct_index,
                "your_points": last.points if last else 0,
                "your_correct": last.correct if last else False,
                "your_score": p.score,
            })

    def advance(self):
        """Host 'next': REVEAL -> LEADERBOARD -> (next QUESTION | WINNERS)."""
        with self._lock:
            if self.state == "REVEAL":
                self._show_leaderboard()
            elif self.state == "LEADERBOARD":
                if self.current_index + 1 >= len(self.questions):
                    self._show_winners()
                else:
                    self._ask_next()

    def _standings(self) -> list[Player]:
        """Players eligible for the board: still connected, or disconnected but
        having actually played (so a dropped phone keeps its rank on reconnect).
        Someone who bailed in the lobby without answering is dropped."""
        return [p for p in self.players.values() if p.connected or p.answers]

    def _ranked(self) -> list[Player]:
        return sorted(self._standings(), key=lambda p: (-p.score, p.nickname))

    def _show_leaderboard(self):
        self.transition("LEADERBOARD")
        ranked = self._ranked()
        top5 = [{"nickname": p.nickname, "avatar_id": p.avatar_id, "score": p.score}
                for p in ranked[:5]]
        self.hub.send_host({"t": "leaderboard", "top5": top5,
                            "is_last": self.current_index + 1 >= len(self.questions)})
        for rank, p in enumerate(ranked, start=1):
            self.hub.send_sid(p.sid, {"t": "leaderboard", "top5": top5,
                                      "your_rank": rank, "your_score": p.score})

    def _player_stats(self, p: Player) -> dict:
        ans = p.answers
        answered = len(ans)
        correct = sum(1 for a in ans if a.correct)
        accuracy = round(100 * correct / answered) if answered else 0
        fastest = min((a.response_ms for a in ans if a.correct), default=None)
        longest = best = 0
        for a in ans:
            best = best + 1 if a.correct else 0
            longest = max(longest, best)
        return {"accuracy": accuracy, "fastest_ms": fastest, "longest_streak": longest}

    def _show_winners(self):
        self.transition("WINNERS")
        self._cancel_timer()
        ranked = self._ranked()

        def row(p):
            d = {"nickname": p.nickname, "avatar_id": p.avatar_id, "score": p.score}
            d.update(self._player_stats(p))
            return d

        podium = [row(p) for p in ranked[:3]]
        runners = [row(p) for p in ranked[3:5]]
        summary = {"title": self.title, "questions": len(self.questions),
                   "players": len(ranked)}
        self.hub.broadcast({"t": "winners", "podium": podium,
                            "runners": runners, "summary": summary})

    # -- CSV export (in memory only, host-triggered) ----------------------
    def results_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["rank", "nickname", "score", "accuracy_pct",
                    "fastest_ms", "longest_streak"])
        for rank, p in enumerate(self._ranked(), start=1):
            s = self._player_stats(p)
            w.writerow([rank, p.nickname, p.score, s["accuracy"],
                        s["fastest_ms"] if s["fastest_ms"] is not None else "",
                        s["longest_streak"]])
        return buf.getvalue()
