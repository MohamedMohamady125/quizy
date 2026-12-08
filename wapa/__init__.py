"""create_app() — the Flask application factory (spec §3).

Now also initialises the SQLite store (accounts, saved quizzes, blacklist,
settings) and registers the admin/auth blueprint. Live game state is still
entirely in-memory.
"""
from __future__ import annotations

import datetime as _dt
import logging

from flask import Flask

from . import config
from .admin_routes import admin_bp
from .db import init_db
from .questions import load_default_bank
from .routes import bp
from .sockets import Hub, sock


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    app = Flask(__name__)
    app.secret_key = config.SECRET_KEY
    app.permanent_session_lifetime = _dt.timedelta(days=14)

    with app.app_context():
        init_db()                              # create tables + first-run seed
        title, questions = load_default_bank()  # starter quiz from the DB

    app.hub = Hub(title, questions)            # single in-memory hub for the process

    app.register_blueprint(bp)
    app.register_blueprint(admin_bp)
    sock.init_app(app)
    return app
