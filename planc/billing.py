"""Sign-up, checkout and subscription renewal.

Payment is a demo: the customer ticks a box to say they have paid and nothing
checks it with a bank. Connect a payment provider before using this for real.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import (
    Blueprint, current_app, flash, redirect, render_template, request, session, url_for,
)
from flask_login import current_user, login_required, login_user
from werkzeug.security import generate_password_hash

from . import db, plans
from .auth import User
from .utils import safe_next

bp = Blueprint("billing", __name__)

MIN_PASSWORD_LENGTH = 8
PENDING = "pending_order"
QR_PLACEHOLDER = "img/qr-placeholder.svg"


@bp.route("/register")
def register():
    return _register_page()


@bp.route("/checkout", methods=["POST"])
def checkout():
    """Validate the sign-up form, then show the payment page."""
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    plan = plans.get_plan(request.form.get("plan"))

    error = _signup_error(email, password)
    if error:
        flash(error, "error")
        return _register_page(email, plan.key), 400

    # Session cookies are signed but readable, so only the hash is kept there.
    session[PENDING] = {
        "kind": "signup",
        "email": email,
        "password_hash": generate_password_hash(password),
        "plan": plan.key,
        "next": safe_next(request.args.get("next")),
    }
    return _checkout_page(email, plan, url_for("billing.register"))


@bp.route("/subscribe", methods=["POST"])
@login_required
def subscribe():
    """Renew or change the plan of the signed-in user."""
    plan = plans.get_plan(request.form.get("plan"))
    session[PENDING] = {"kind": "renewal", "user_id": current_user.id, "plan": plan.key}
    return _checkout_page(current_user.email, plan, url_for("billing.account"))


@bp.route("/checkout/confirm", methods=["POST"])
def checkout_confirm():
    order = session.get(PENDING)
    if not order:
        flash("Your session has expired. Please start again", "error")
        return redirect(url_for("billing.register"))
    if request.form.get("agree") != "1":
        flash("Please confirm your payment first", "error")
        return redirect(_order_start(order))

    session.pop(PENDING)
    plan = plans.get_plan(order["plan"])
    return _renew(order, plan) if order["kind"] == "renewal" else _sign_up(order, plan)


@bp.route("/account")
@login_required
def account():
    return render_template("account.html", plans=plans.PLANS.values())


def _renew(order: dict, plan: plans.Plan):
    if not current_user.is_authenticated or current_user.id != order["user_id"]:
        flash("Please log in and start again", "error")
        return redirect(url_for("auth.login"))
    db.update_subscription(
        current_user.id, plan.key, plans.extend_expiry(plan, current_user.expiry_date)
    )
    flash("Your plan has been updated", "success")
    return redirect(url_for("billing.account"))


def _sign_up(order: dict, plan: plans.Plan):
    try:
        row = db.create_user(
            order["email"], order["password_hash"], plan.key, plans.extend_expiry(plan)
        )
    except sqlite3.IntegrityError:
        flash("This email is already registered", "error")
        return redirect(url_for("billing.register"))
    login_user(User(row))
    flash("Your membership is now active", "success")
    return redirect(order.get("next") or url_for("main.landing"))


def _order_start(order: dict) -> str:
    return url_for("billing.account" if order["kind"] == "renewal" else "billing.register")


def _signup_error(email: str, password: str) -> str | None:
    name, _, domain = email.partition("@")
    if not name or "." not in domain:
        return "Please enter a valid email address"
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"The password must have at least {MIN_PASSWORD_LENGTH} characters"
    if db.get_user_by_email(email):
        return "This email is already registered"
    return None


def _register_page(email: str = "", selected: str = plans.DEFAULT_PLAN):
    return render_template(
        "register.html",
        plans=plans.PLANS.values(),
        email=email,
        selected=selected,
        min_password=MIN_PASSWORD_LENGTH,
    )


def _checkout_page(email: str, plan: plans.Plan, back_url: str):
    qr = current_app.config["PROMPTPAY_QR"]
    has_qr = bool(qr) and (Path(current_app.static_folder) / qr).is_file()
    return render_template(
        "checkout.html", email=email, plan=plan, back_url=back_url,
        qr=qr if has_qr else QR_PLACEHOLDER, is_placeholder=not has_qr,
    )
