"""Auth + admin blueprint.

Server-rendered pages for sign-up / login / password recovery and the admin
console, plus small JSON APIs the question editor calls. Everything that writes
is CSRF-protected with a per-session token (forms send a hidden field, the
editor's fetch() calls send an X-CSRF header).
"""
from __future__ import annotations

import hmac
import re
import secrets

from flask import (Blueprint, abort, jsonify, redirect, render_template,
                   request, session, url_for)

from . import auth, store
from .auth import AuthError, login_required
from .db import get_setting, set_setting
from .store import ValidationError

admin_bp = Blueprint("admin", __name__)


# -- CSRF --------------------------------------------------------------------
def _csrf_token() -> str:
    tok = session.get("_csrf")
    if not tok:
        tok = session["_csrf"] = secrets.token_hex(16)
    return tok


@admin_bp.app_context_processor
def _inject():
    return {"csrf_token": _csrf_token, "current_name": session.get("name"),
            "is_admin": session.get("is_admin", False),
            "logged_in": session.get("uid") is not None}


def _check_csrf():
    sent = request.form.get("_csrf") or request.headers.get("X-CSRF", "")
    if not sent or not hmac.compare_digest(sent, session.get("_csrf", "")):
        abort(400)


@admin_bp.get("/admin/api/csrf")
@login_required
def api_csrf():
    """Hand back the session's current CSRF token so the editor can refresh a
    stale one (e.g. after a server restart or a re-login in another tab) and
    retry the write transparently instead of failing."""
    return jsonify({"csrf": _csrf_token()})


# -- sign up -----------------------------------------------------------------
@admin_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return render_template("signup.html")
    _check_csrf()
    f = request.form
    try:
        result = auth.create_user(
            email=f.get("email", ""), display_name=f.get("name", ""),
            password=f.get("password", ""),
            security_question=f.get("security_question", ""),
            security_answer=f.get("security_answer", ""))
    except AuthError as e:
        return render_template("signup.html", error=str(e), form=f), 400
    # Show the one-time recovery code once, then let them continue to login.
    user = auth.authenticate(f.get("email", ""), f.get("password", ""))
    auth.login_session(user)
    return render_template("recovery_code.html", recovery_code=result["recovery_code"])


# -- login / logout ----------------------------------------------------------
@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html", next=request.args.get("next", ""))
    _check_csrf()
    try:
        user = auth.authenticate(request.form.get("email", ""),
                                 request.form.get("password", ""))
    except AuthError as e:
        return render_template("login.html", error=str(e),
                               next=request.form.get("next", "")), 401
    auth.login_session(user)
    nxt = request.form.get("next", "")
    return redirect(nxt if nxt.startswith("/") else url_for("admin.dashboard"))


@admin_bp.get("/logout")
def logout():
    auth.logout_session()
    return redirect(url_for("wapa.start"))


# -- password recovery -------------------------------------------------------
@admin_bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "GET":
        return render_template("forgot.html", step="email")
    _check_csrf()
    step = request.form.get("step")
    email = request.form.get("email", "")

    if step == "email":
        question = auth.get_security_question(email)
        if question is None:
            return render_template("forgot.html", step="email",
                                   error="No account with that email."), 404
        return render_template("forgot.html", step="reset", email=email,
                               question=question or "")

    # step == "reset"
    try:
        auth.reset_password(
            email, request.form.get("password", ""),
            security_answer=request.form.get("security_answer", ""),
            recovery_code=request.form.get("recovery_code", ""))
    except AuthError as e:
        return render_template("forgot.html", step="reset", email=email,
                               question=auth.get_security_question(email) or "",
                               error=str(e)), 400
    return render_template("login.html",
                           notice="Password reset. Sign in with your new password.")


# -- admin dashboard ---------------------------------------------------------
@admin_bp.get("/admin")
@login_required
def dashboard():
    quizzes = store.list_quizzes()
    blacklist = store.list_blacklist()
    return render_template("admin.html", quizzes=quizzes,
                           blacklist_count=len(blacklist))


# -- quizzes -----------------------------------------------------------------
@admin_bp.post("/admin/quiz/new")
@login_required
def quiz_new():
    _check_csrf()
    qid = store.create_quiz(session.get("uid"), request.form.get("title", "New quiz"))
    return redirect(url_for("admin.quiz_editor", quiz_id=qid))


@admin_bp.post("/admin/quiz/import")
@login_required
def quiz_import():
    """Create a quiz from an uploaded Kahoot! spreadsheet (.xlsx) — e.g. the
    post-game report a paying Kahoot! teacher can download (PDF reports are
    converted to .xlsx first)."""
    _check_csrf()
    from .kahoot_import import ImportError_, parse_kahoot_xlsx, parse_quiz_csv

    f = request.files.get("file")
    if not f or not f.filename:
        return _import_fail("Choose a file to import.")
    if f.filename.lower().endswith(".pdf"):
        return _import_fail("That is the PDF report — run it through a "
                            "pdf-to-xlsx converter, then import the .xlsx.")
    data = f.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        return _import_fail("That file is bigger than 5 MB.")
    try:
        if f.filename.lower().endswith(".csv"):
            questions, skipped = parse_quiz_csv(data)
        else:
            questions, skipped = parse_kahoot_xlsx(data)
    except ImportError_ as e:
        return _import_fail(str(e))

    title = (request.form.get("title", "").strip()
             or re.sub(r"\.xlsx$", "", f.filename, flags=re.I)[:60]
             or "Imported quiz")
    quiz_id = store.create_quiz(session.get("uid"), title)
    added = 0
    for q in questions:
        try:
            store.add_question(quiz_id, q)
            added += 1
        except ValidationError as e:
            skipped.append(f"“{q.get('text', '')[:60]}” — {e}")
    if not added:
        store.delete_quiz(quiz_id)
        return _import_fail("Every row failed validation: " + "; ".join(skipped[:3]))
    return redirect(url_for("admin.quiz_editor", quiz_id=quiz_id,
                            imported=added, skipped=len(skipped)))


@admin_bp.get("/admin/quiz/<int:quiz_id>/export.csv")
@login_required
def quiz_export(quiz_id: int):
    """Stream the quiz as a CSV download, built in memory (spec: nothing is
    written to disk). The header matches what the importer detects, so an
    exported quiz re-imports into Quizy — or into another game that reads
    question CSVs."""
    quiz = store.get_quiz(quiz_id)
    if not quiz:
        abort(404)
    import csv
    import io as _io

    buf = _io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Question", "Answer 1", "Answer 2", "Answer 3", "Answer 4",
                "Correct answer", "Time limit (seconds)"])
    for q in quiz["questions"]:
        if q["type"] == "truefalse":
            opts = ["True", "False", "", ""]
            correct = "True" if q.get("correct_bool") else "False"
        else:
            options = list(q.get("options") or [])
            opts = (options + [""] * 4)[:4]
            ci = q.get("correct_index") or 0
            correct = options[ci] if ci < len(options) else ""
        w.writerow([q["text"], *opts, correct, q.get("timer", 20)])
    fname = re.sub(r"[^A-Za-z0-9_-]+", "_", quiz.get("title") or "quiz").strip("_")[:40] or "quiz"
    from flask import Response
    return Response(buf.getvalue().encode("utf-8-sig"), mimetype="text/csv",
                    headers={"Content-Disposition":
                             f'attachment; filename="{fname}.csv"'})


def _import_fail(msg: str):
    quizzes = store.list_quizzes()
    blacklist = store.list_blacklist()
    return render_template("admin.html", quizzes=quizzes,
                           blacklist_count=len(blacklist), import_error=msg), 400


@admin_bp.get("/admin/quiz/<int:quiz_id>")
@login_required
def quiz_editor(quiz_id: int):
    quiz = store.get_quiz(quiz_id)
    if not quiz:
        abort(404)
    return render_template("admin_quiz.html", quiz=quiz)


@admin_bp.post("/admin/quiz/<int:quiz_id>/rename")
@login_required
def quiz_rename(quiz_id: int):
    _check_csrf()
    store.rename_quiz(quiz_id, request.form.get("title", ""))
    return redirect(url_for("admin.quiz_editor", quiz_id=quiz_id))


@admin_bp.post("/admin/quiz/<int:quiz_id>/delete")
@login_required
def quiz_delete(quiz_id: int):
    _check_csrf()
    store.delete_quiz(quiz_id)
    return redirect(url_for("admin.dashboard"))


# -- question JSON API -------------------------------------------------------
@admin_bp.get("/admin/api/quiz/<int:quiz_id>")
@login_required
def api_quiz(quiz_id: int):
    quiz = store.get_quiz(quiz_id)
    if not quiz:
        return jsonify({"error": "not found"}), 404
    return jsonify(quiz)


@admin_bp.post("/admin/api/quiz/<int:quiz_id>/question")
@login_required
def api_add_question(quiz_id: int):
    _check_csrf()
    try:
        qid = store.add_question(quiz_id, request.get_json(silent=True) or {})
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "id": qid})


@admin_bp.post("/admin/api/question/<int:question_id>")
@login_required
def api_update_question(question_id: int):
    _check_csrf()
    try:
        store.update_question(question_id, request.get_json(silent=True) or {})
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True})


@admin_bp.delete("/admin/api/question/<int:question_id>")
@login_required
def api_delete_question(question_id: int):
    _check_csrf()
    store.delete_question(question_id)
    return jsonify({"ok": True})


@admin_bp.post("/admin/api/quiz/<int:quiz_id>/reorder")
@login_required
def api_reorder(quiz_id: int):
    _check_csrf()
    ids = (request.get_json(silent=True) or {}).get("order", [])
    store.reorder_questions(quiz_id, [int(i) for i in ids])
    return jsonify({"ok": True})


# -- blacklist ---------------------------------------------------------------
@admin_bp.get("/admin/blacklist")
@login_required
def blacklist_page():
    return render_template("admin_blacklist.html", words=store.list_blacklist())


@admin_bp.post("/admin/api/blacklist")
@login_required
def api_blacklist_add():
    _check_csrf()
    try:
        store.add_blacklist_word(
            (request.get_json(silent=True) or {}).get("word", ""), session.get("uid"))
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "words": store.list_blacklist()})


@admin_bp.delete("/admin/api/blacklist/<int:word_id>")
@login_required
def api_blacklist_remove(word_id: int):
    _check_csrf()
    store.remove_blacklist_word(word_id)
    return jsonify({"ok": True, "words": store.list_blacklist()})


# -- settings (host defaults for music / accessibility) ----------------------
@admin_bp.route("/admin/settings", methods=["GET", "POST"])
@login_required
def settings_page():
    if request.method == "POST":
        _check_csrf()
        set_setting("music_track", request.form.get("music_track", "lobby"))
        set_setting("music_volume", request.form.get("music_volume", "32"))
        set_setting("music_on", "1" if request.form.get("music_on") else "0")
        set_setting("music_on_leaderboard",
                    "1" if request.form.get("music_on_leaderboard") else "0")
        set_setting("default_contrast", request.form.get("default_contrast", "default"))
        set_setting("default_font_scale", request.form.get("default_font_scale", "1"))
        return redirect(url_for("admin.settings_page", saved=1))

    from .routes import music_tracks
    current = {
        "music_track": get_setting("music_track", "lobby"),
        "music_volume": get_setting("music_volume", "32"),
        "music_on": get_setting("music_on", "1") == "1",
        "music_on_leaderboard": get_setting("music_on_leaderboard", "1") == "1",
        "default_contrast": get_setting("default_contrast", "default"),
        "default_font_scale": get_setting("default_font_scale", "1"),
    }
    return render_template("admin_settings.html", s=current,
                           tracks=music_tracks(), saved=request.args.get("saved"))


@admin_bp.get("/api/settings")
def api_settings():
    """Public read of host defaults so every screen's settings.js can apply the
    professor's chosen defaults before the viewer overrides them locally."""
    return jsonify({
        "music_track": get_setting("music_track", "lobby"),
        "music_volume": int(get_setting("music_volume", "32")),
        "music_on": get_setting("music_on", "1") == "1",
        "music_on_leaderboard": get_setting("music_on_leaderboard", "1") == "1",
        "default_contrast": get_setting("default_contrast", "default"),
        "default_font_scale": get_setting("default_font_scale", "1"),
    })
