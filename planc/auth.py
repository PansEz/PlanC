"""Login, logout and the access rules used by other blueprints."""
from __future__ import annotations

from functools import wraps

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import UserMixin, current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash

from . import db, plans
from .extensions import login_manager
from .utils import safe_next, wants_json

bp = Blueprint("auth", __name__)


class User(UserMixin):
    """Flask-Login user backed by a row of the ``users`` table."""

    def __init__(self, row):
        self.id = str(row["id"])
        self.email = row["email"]
        self.plan = plans.PLANS.get(row["plan"])
        self.expiry_date = row["expiry_date"]

    @property
    def expires_at(self):
        return plans.parse_expiry(self.expiry_date)

    @property
    def has_active_plan(self) -> bool:
        return plans.is_active(self.expiry_date)


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    row = db.get_user_by_id(user_id)
    return User(row) if row else None


@login_manager.unauthorized_handler
def unauthorized():
    if wants_json():
        return jsonify({"ok": False, "error": "Please log in again"}), 401
    flash("Please log in to continue", "error")
    return redirect(url_for("auth.login", next=request.path))


def subscription_required(view):
    """Allow only signed-in users whose plan has not expired."""

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.has_active_plan:
            return view(*args, **kwargs)
        message = "Your plan has expired. Renew it to use the dashboard"
        if wants_json():
            return jsonify({"ok": False, "error": message}), 403
        flash(message, "error")
        return redirect(url_for("billing.account"))

    return wrapped


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        row = db.get_user_by_email(email)
        if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
            login_user(User(row))
            return redirect(safe_next(request.args.get("next")) or url_for("main.landing"))
        flash("Incorrect email or password", "error")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.landing"))
