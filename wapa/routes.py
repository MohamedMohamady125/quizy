"""HTTP routes (spec §6). Everything the socket layer does not."""
from __future__ import annotations

import io
from pathlib import Path

import qrcode
import qrcode.image.svg
from flask import (Blueprint, Response, current_app, jsonify, render_template,
                   request, stream_with_context)

from . import config
from .avatars import avatar_svg

bp = Blueprint("wapa", __name__)

AUDIO_DIR = Path(__file__).resolve().parent / "static" / "audio"
MUSIC_DIR = AUDIO_DIR / "music"


@bp.get("/")
def start():
    return render_template("start.html")


def _question_meta(i: int, q: dict) -> dict:
    """Flatten a saved question (dict from the store) into the metadata the
    picker UI needs — including a plain-text correct answer for an at-a-glance
    review."""
    qtype = q.get("type")
    opts = q.get("options")
    if qtype == "classic":
        ci = q.get("correct_index")
        answer = opts[ci] if opts and ci is not None and 0 <= ci < len(opts) else ""
    elif qtype == "truefalse":
        answer = "True" if q.get("correct_bool") else "False"
    elif qtype == "type":
        answer = (q.get("accepted") or [""])[0]
    elif qtype == "order":
        answer = "  →  ".join(opts or [])
    else:
        answer = ""
    return {"i": i, "type": qtype, "text": q.get("text", ""),
            "timer": q.get("timer", 20), "points": q.get("max_points", 1000),
            "answer": answer, "options": opts if qtype == "classic" else None}


def music_tracks() -> list[dict]:
    """Selectable background-music beds: the built-in lobby loop plus any mp3
    the professor drops into static/audio/music/."""
    tracks = [{"id": "lobby", "label": "Lobby Loop (default)",
               "url": "/static/audio/lobby.mp3"}]
    if MUSIC_DIR.is_dir():
        for p in sorted(MUSIC_DIR.glob("*.mp3")):
            tracks.append({"id": p.stem,
                           "label": p.stem.replace("_", " ").replace("-", " ").title(),
                           "url": f"/static/audio/music/{p.name}"})
    return tracks


@bp.get("/host")
def host_setup():
    from . import store
    quizzes = store.list_quizzes()
    quiz_id = request.args.get("quiz", type=int)
    if quiz_id is None and quizzes:
        quiz_id = quizzes[0]["id"]            # most recently updated
    quiz = store.get_quiz(quiz_id) if quiz_id else None

    bank = []
    default_title = current_app.hub.title
    if quiz:
        default_title = quiz["title"]
        bank = [_question_meta(i, q) for i, q in enumerate(quiz["questions"])]

    return render_template("host_setup.html", bank=bank, default_title=default_title,
                           quizzes=quizzes, quiz_id=quiz_id,
                           music_tracks=music_tracks())


@bp.get("/host/game")
def host_game():
    return render_template("host_game.html", music_tracks=music_tracks())


@bp.get("/play")
def play():
    prefill = request.args.get("id", "")
    prefill = "".join(ch for ch in prefill if ch.isdigit())[:6]
    return render_template("player_join.html", prefill_id=prefill)


@bp.get("/api/music")
def api_music():
    return jsonify({"tracks": music_tracks()})


@bp.get("/qr.svg")
def qr_svg():
    """Server-rendered join QR (spec §6)."""
    hub = current_app.hub
    game_id = request.args.get("id") or (hub.room.game_id if hub.room else "")
    scheme = request.headers.get("X-Forwarded-Proto", request.scheme)
    url = f"{scheme}://{request.host}/play?id={game_id}"
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage,
                      box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), mimetype="image/svg+xml",
                    headers={"Cache-Control": "no-store"})


@bp.get("/avatar/<int:i>.svg")
def avatar(i: int):
    if not (0 <= i < config.AVATAR_COUNT):
        return Response("not found", status=404)
    svg = avatar_svg(i)
    return Response(svg, mimetype="image/svg+xml",
                    headers={"Cache-Control": "max-age=86400"})


@bp.get("/api/results.csv")
def results_csv():
    hub = current_app.hub
    if not hub.room:
        return Response("no game", status=404)
    csv_text = hub.room.results_csv()
    return Response(
        stream_with_context(iter([csv_text])),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=quizy-results.csv"},
    )


@bp.get("/healthz")
def healthz():
    return {"ok": True}


@bp.get("/logo.svg")
def logo_svg():
    from .logo import mark_svg
    return Response(mark_svg(128), mimetype="image/svg+xml",
                    headers={"Cache-Control": "max-age=86400"})


@bp.get("/favicon.svg")
def favicon_svg():
    from .logo import mark_svg
    return Response(mark_svg(64), mimetype="image/svg+xml",
                    headers={"Cache-Control": "max-age=86400"})


@bp.get("/wordmark.svg")
def wordmark_svg_route():
    from .logo import wordmark_svg
    return Response(wordmark_svg(80), mimetype="image/svg+xml",
                    headers={"Cache-Control": "max-age=86400"})
