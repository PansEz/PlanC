"""PlanC web application (Flask application factory)."""
from __future__ import annotations

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError

from . import auth, billing, dashboard, db, main
from .config import BASE_DIR, load_config
from .extensions import csrf, login_manager
from .utils import wants_json


def create_app(overrides: dict | None = None) -> Flask:
    """Build a configured app. ``overrides`` wins over the environment (tests)."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
        instance_path=str(BASE_DIR / "instance"),
    )
    load_config(app, overrides)

    db.init_db(app.config["DATABASE"])
    csrf.init_app(app)
    login_manager.init_app(app)

    for module in (main, auth, billing, dashboard):
        app.register_blueprint(module.bp)

    _register_error_handlers(app)
    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(413)
    def too_large(_error):
        limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return jsonify({"ok": False, "error": f"The file is too large (maximum {limit_mb} MB)"}), 413

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    @app.errorhandler(CSRFError)
    def csrf_failed(_error):
        message = "Your session has expired. Refresh the page and try again"
        if wants_json():
            return jsonify({"ok": False, "error": message}), 400
        flash(message, "error")
        return redirect(request.path if request.path == "/login" else url_for("main.landing"))
