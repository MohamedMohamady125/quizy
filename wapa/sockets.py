"""WebSocket endpoint and the Hub that owns I/O (spec §7).

The Hub holds the single GameRoom plus the live socket registry. The GameRoom
calls back into the Hub (broadcast / send_sid / send_host) so the state machine
never touches a socket directly, and the Hub never contains game logic.

The Hub can now swap its question bank to any *saved* quiz (host picks one on
the setup screen); the live game itself is unchanged and still in-memory.
"""
from __future__ import annotations

import json
import logging
import secrets
import threading

from flask import current_app
from flask_sock import Sock

from .game import GameRoom

log = logging.getLogger("wapa.sockets")
sock = Sock()


class Hub:
    def __init__(self, title: str, questions: list):
        self._title = title
        self._bank = questions
        self.room: GameRoom | None = None
        self._players: dict[str, object] = {}     # sid -> ws
        self._host_ws = None
        self._ws_locks: dict[int, threading.Lock] = {}
        self._lock = threading.RLock()

    @property
    def bank(self) -> list:
        return self._bank

    @property
    def title(self) -> str:
        return self._title

    def load_quiz(self, quiz_id: int) -> None:
        """Swap the active bank to a saved quiz from the database. Ignored if the
        quiz can't be loaded — the current bank stays in place."""
        try:
            from .store import quiz_as_bank
            title, questions = quiz_as_bank(int(quiz_id))
            if questions:
                with self._lock:
                    self._title = title
                    self._bank = questions
                log.info("hub loaded quiz %s (%d questions)", quiz_id, len(questions))
        except Exception as e:
            log.warning("load_quiz(%s) failed: %s", quiz_id, e)

    # -- room lifecycle ---------------------------------------------------
    def ensure_room(self, indices: list | None = None,
                    title: str | None = None) -> GameRoom:
        with self._lock:
            if self.room is None:
                # The host picks the questions on the setup screen; we build the
                # round from those indices, in the order chosen. With no pick we
                # fall back to the whole bank so a bare /host/game still plays.
                if indices:
                    round_qs = [self._bank[i] for i in indices
                                if isinstance(i, int) and 0 <= i < len(self._bank)]
                else:
                    round_qs = []
                round_qs = round_qs or self._bank
                name = (title or "").strip()[:60] or self._title
                self.room = GameRoom(name, round_qs, self)
                log.info("created room %s (%d questions)",
                         self.room.game_id, len(round_qs))
            return self.room

    def end_game(self):
        with self._lock:
            self.broadcast({"t": "ended"})
            self.room = None
            self._players.clear()

    def reset_if_finished(self):
        """A host arriving at a room that already finished (WINNERS) starts a
        fresh room with a new game_id — this is what 'Play again' relies on."""
        with self._lock:
            if self.room is not None and self.room.state in ("WINNERS", "IDLE"):
                self.room = None

    # -- socket registry --------------------------------------------------
    def attach_host(self, ws):
        self._host_ws = ws

    def detach_host(self, ws):
        if self._host_ws is ws:
            self._host_ws = None

    def attach_player(self, sid: str, ws):
        self._players[sid] = ws

    def detach_player(self, sid: str):
        self._players.pop(sid, None)

    # -- low-level send (thread-safe per connection) ----------------------
    def _send(self, ws, msg: dict):
        if ws is None:
            return
        lock = self._ws_locks.setdefault(id(ws), threading.Lock())
        payload = json.dumps(msg, separators=(",", ":"))
        try:
            with lock:
                ws.send(payload)
        except Exception:  # dead socket; drop silently
            pass

    def send_host(self, msg: dict):
        self._send(self._host_ws, msg)

    def send_sid(self, sid: str, msg: dict):
        self._send(self._players.get(sid), msg)

    def broadcast(self, msg: dict):
        self.send_host(msg)
        for ws in list(self._players.values()):
            self._send(ws, msg)

    def send_ws(self, ws, msg: dict):
        self._send(ws, msg)


ERROR_MESSAGES = {
    "blocked": "Pick a different nickname.",
    "full": "This room is full.",
    "expired": "That game ID has expired — ask the host for a new one.",
    "no_players": "Need at least one player to start.",
    "bad_id": "That game ID is not valid.",
}


def _err(ws, hub, code):
    hub.send_ws(ws, {"t": "error", "code": code,
                     "message": ERROR_MESSAGES.get(code, "Something went wrong.")})


@sock.route("/ws")
def ws_endpoint(ws):
    hub: Hub = current_app.hub
    role = None
    sid = None

    try:
        while True:
            raw = ws.receive()
            if raw is None:
                break
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            t = msg.get("t")

            if t == "host_hello":
                role = "host"
                hub.attach_host(ws)
                hub.reset_if_finished()        # "Play again" gets a fresh room
                if msg.get("quiz_id") and hub.room is None:
                    hub.load_quiz(msg["quiz_id"])   # play the chosen saved quiz
                room = hub.ensure_room(msg.get("questions"), msg.get("title"))
                room.host_sid = "HOST"
                hub.send_host({"t": "host_ready", "game_id": room.game_id,
                               "title": room.title, "state": room.state})
                room.broadcast_lobby()

            elif t == "join":
                role = "player"
                room = hub.ensure_room()
                want_id = str(msg.get("game_id", "")).strip()
                if want_id and want_id != room.game_id:
                    _err(ws, hub, "expired")
                    role = None
                    continue
                prev = msg.get("sid")
                if prev and room.players.get(prev):          # reconnection
                    sid = prev
                    hub.attach_player(sid, ws)
                    p = room.reconnect(sid)
                    hub.send_sid(sid, {"t": "joined", "player": p.lobby_view(),
                                       "sid": sid, "score": p.score,
                                       "state": room.state})
                else:
                    sid = secrets.token_hex(8)
                    try:
                        p = room.add_player(sid, msg.get("nickname", ""),
                                            msg.get("avatar_id", 0))
                    except ValueError as e:
                        _err(ws, hub, str(e))
                        continue
                    hub.attach_player(sid, ws)
                    hub.send_sid(sid, {"t": "joined", "player": p.lobby_view(),
                                       "sid": sid, "score": 0,
                                       "state": room.state})
                room.broadcast_lobby()

            elif t == "answer":
                if role == "player" and sid and hub.room:
                    hub.room.submit_answer(sid, msg.get("value"))

            elif t == "start_game":
                if role == "host" and hub.room:
                    try:
                        hub.room.start_game()
                    except ValueError:
                        _err(ws, hub, "no_players")

            elif t == "next":
                if role == "host" and hub.room:
                    hub.room.advance()

            elif t == "skip":
                if role == "host" and hub.room:
                    hub.room.skip()

            elif t == "extend":
                if role == "host" and hub.room:
                    hub.room.extend(int(msg.get("seconds", 10)))

            elif t == "end_game":
                if role == "host":
                    hub.end_game()

            elif t == "ping":
                pass
    finally:
        if role == "player" and sid and hub.room:
            hub.detach_player(sid)
            hub.room.disconnect(sid)
            hub.room.broadcast_lobby()
        elif role == "host":
            hub.detach_host(ws)
