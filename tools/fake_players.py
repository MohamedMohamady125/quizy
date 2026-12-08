#!/usr/bin/env python3
"""Load/soak test: open N WebSocket clients against a running Wa-Pa server
(spec §2). Pure standard library — no extra dependency, so it runs on the Pi.

Usage:
  python tools/fake_players.py --host 127.0.0.1:8080 --id 123456 --count 30
  python tools/fake_players.py --host 127.0.0.1:8080 --selftest
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import random
import socket
import struct
import threading
import time


class WSClient:
    """Minimal RFC-6455 text-frame client (no TLS, no fragmentation)."""

    def __init__(self, host: str, path: str = "/ws"):
        hostname, _, port = host.partition(":")
        self.sock = socket.create_connection((hostname, int(port or 80)), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        self._buf = b""
        self._read_until(b"\r\n\r\n")  # consume handshake response
        # The 10s timeout above guards the *connect/handshake* only. Clear it now
        # so idle reads (e.g. a bot waiting in the lobby) block instead of raising
        # TimeoutError and killing the client thread.
        self.sock.settimeout(None)
        self._lock = threading.Lock()

    def _read_until(self, marker: bytes) -> bytes:
        while marker not in self._buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed during handshake")
            self._buf += chunk
        idx = self._buf.index(marker) + len(marker)
        head, self._buf = self._buf[:idx], self._buf[idx:]
        return head

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send_json(self, obj: dict):
        data = json.dumps(obj).encode()
        n = len(data)
        frame = bytearray([0x81])
        if n < 126:
            frame.append(0x80 | n)
        elif n < 65536:
            frame.append(0x80 | 126)
            frame += struct.pack(">H", n)
        else:
            frame.append(0x80 | 127)
            frame += struct.pack(">Q", n)
        mask = os.urandom(4)
        frame += mask
        frame += bytes(c ^ mask[i % 4] for i, c in enumerate(data))
        with self._lock:
            self.sock.sendall(frame)

    def recv_json(self):
        while True:
            b0, b1 = self._recv_exact(2)
            opcode = b0 & 0x0F
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._recv_exact(8))[0]
            payload = self._recv_exact(length)
            if opcode == 0x8:          # close
                raise ConnectionError("server closed")
            if opcode in (0x9, 0xA):   # ping/pong — ignore
                continue
            try:
                return json.loads(payload.decode())
            except ValueError:
                continue

    def close(self):
        try:
            with self._lock:
                self.sock.sendall(b"\x88\x80" + os.urandom(4))
            self.sock.close()
        except OSError:
            pass


def run_player(host: str, game_id: str, idx: int, stop: threading.Event):
    c = WSClient(host)
    c.send_json({"t": "join", "game_id": game_id,
                 "nickname": f"Bot{idx}", "avatar_id": idx % 12})
    try:
        while not stop.is_set():
            m = c.recv_json()
            if m.get("t") == "question":
                time.sleep(random.uniform(0.3, 2.0))
                c.send_json({"t": "answer", "value": random.randint(0, 3)})
            elif m.get("t") == "ended":
                break
    except ConnectionError:
        pass
    finally:
        c.close()


def load_test(host: str, game_id: str, count: int):
    stop = threading.Event()
    threads = [threading.Thread(target=run_player, args=(host, game_id, i, stop),
                                daemon=True) for i in range(count)]
    for t in threads:
        t.start()
        time.sleep(0.03)  # stagger connections
    print(f"{count} fake players connected to game {game_id}. Ctrl-C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()


def selftest(host: str):
    """Drive a whole classic round end to end and assert scores arrive."""
    host_ws = WSClient(host)
    host_ws.send_json({"t": "host_hello"})
    ready = host_ws.recv_json()
    assert ready["t"] == "host_ready", ready
    gid = ready["game_id"]
    print("room created:", gid)

    players = []
    for i in range(3):
        c = WSClient(host)
        c.send_json({"t": "join", "game_id": gid,
                     "nickname": f"Bot{i}", "avatar_id": i})
        assert c.recv_json()["t"] == "joined"
        players.append(c)
    # drain lobby broadcasts on host
    host_ws.recv_json()

    host_ws.send_json({"t": "start_game"})
    rounds = 0
    while True:
        m = host_ws.recv_json()
        if m["t"] == "question":
            rounds += 1
            for c in players:
                c.send_json({"t": "answer", "value": 0})  # slot 0 is correct in bank
        elif m["t"] == "reveal":
            host_ws.send_json({"t": "next"})
        elif m["t"] == "leaderboard":
            host_ws.send_json({"t": "next"})
        elif m["t"] == "winners":
            top = m["podium"][0]
            print(f"winners: {top['nickname']} scored {top['score']} "
                  f"({m['summary']['questions']} questions, {rounds} asked)")
            assert top["score"] > 0, "expected a positive top score"
            print("SELFTEST PASS")
            break
    for c in players:
        c.close()
    host_ws.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1:8080")
    ap.add_argument("--id", default="")
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest(args.host)
    else:
        if not args.id:
            raise SystemExit("--id GAME_ID is required (or use --selftest)")
        load_test(args.host, args.id, args.count)
