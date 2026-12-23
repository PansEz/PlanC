"""Pages, accounts, checkout and access rules."""
import base64
import re
import sqlite3
import zlib
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from conftest import sign_up
from planc import create_app
from planc.utils import safe_next


ROOT = Path(__file__).resolve().parent.parent


def expiry_of(app, email="user@example.com"):
    with sqlite3.connect(app.config["DATABASE"]) as conn:
        value = conn.execute("SELECT expiry_date FROM users WHERE email=?", (email,)).fetchone()[0]
    return datetime.fromisoformat(value)


def set_expiry(app, value):
    with sqlite3.connect(app.config["DATABASE"]) as conn:
        conn.execute("UPDATE users SET expiry_date=?", (value.isoformat(timespec="seconds"),))


def session_payload(client):
    value = client.get_cookie("session").value
    body = value.lstrip(".").split(".")[0]
    data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    return zlib.decompress(data) if value.startswith(".") else data


@pytest.mark.parametrize("path", ["/", "/login", "/register"])
def test_public_pages_and_every_local_asset_load(client, path):
    page = client.get(path)
    assert page.status_code == 200
    assets = set(re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text))
    assert assets
    for asset in assets:
        assert client.get(asset).status_code == 200, asset


def test_stylesheet_fonts_exist(app):
    css = Path(app.static_folder, "css", "style.css")
    fonts = re.findall(r'url\("([^"]+)"\)', css.read_text(encoding="utf-8"))
    assert fonts
    assert all((css.parent / font).is_file() for font in fonts)


def test_member_pages_load(member):
    for path in ("/", "/account", "/dashboard"):
        assert member.get(path).status_code == 200


def test_website_is_in_english_only():
    files = [*(ROOT / "templates").glob("*.html"), *(ROOT / "static/js").glob("*.js"), *(ROOT / "planc").glob("*.py")]
    assert len(files) > 15
    for path in files:
        text = path.read_text(encoding="utf-8").replace("฿", "")
        assert not re.search("[\u0e00-\u0e7f]", text), path


def test_unknown_page_is_404(client):
    assert client.get("/nope").status_code == 404


def test_sign_up_login_logout(app, client):
    response = sign_up(client, plan="weekly", next_url="/dashboard")
    assert response.location == "/dashboard"
    assert abs(expiry_of(app) - datetime.utcnow() - timedelta(days=7)) < timedelta(minutes=1)

    client.post("/logout")
    assert "/login?next=/dashboard" in client.get("/dashboard").location.replace("%2F", "/")
    wrong = client.post("/login", data={"email": "user@example.com", "password": "nope"})
    assert "Incorrect email or password" in wrong.text
    right = client.post("/login?next=/dashboard",
                        data={"email": "USER@example.com ", "password": "correct-horse"})
    assert right.location == "/dashboard"


@pytest.mark.parametrize("email, password", [
    ("", "correct-horse"), ("not-an-email", "correct-horse"), ("a@b.co", "short"),
])
def test_bad_sign_up_is_rejected(client, email, password):
    assert client.post("/checkout", data={"email": email, "password": password}).status_code == 400
    assert client.post("/checkout/confirm", data={"agree": "1"}).location == "/register"


def test_duplicate_email_is_rejected(app, member):
    response = app.test_client().post(
        "/checkout", data={"email": "user@example.com", "password": "correct-horse"})
    assert response.status_code == 400
    assert "already registered" in response.text


def test_account_needs_checkout_and_confirmation(client):
    assert client.post("/register", data={"email": "a@b.co", "password": "x" * 9}).status_code == 405
    client.post("/checkout", data={"email": "a@b.co", "password": "correct-horse"})
    client.post("/checkout/confirm", data={})
    assert client.get("/dashboard").status_code == 302


def test_password_is_not_in_the_cookie(client):
    client.post("/checkout", data={"email": "a@b.co", "password": "correct-horse"})
    payload = session_payload(client)
    assert b"a@b.co" in payload and b"correct-horse" not in payload


def test_checkout_shows_a_placeholder_unless_a_qr_is_set(app, client):
    form = {"email": "a@b.co", "password": "correct-horse"}
    assert "img/qr-placeholder.svg" in client.post("/checkout", data=form).text
    app.config["PROMPTPAY_QR"] = "img/missing.png"
    assert "img/qr-placeholder.svg" in client.post("/checkout", data=form).text
    app.config["PROMPTPAY_QR"] = "img/hero.png"
    assert "qr-placeholder" not in client.post("/checkout", data=form).text
    assert client.get("/static/img/qr-placeholder.svg").status_code == 200


def test_renewal_goes_through_checkout_and_adds_to_remaining_time(app, member):
    before = expiry_of(app)
    assert member.post("/subscribe", data={"plan": "weekly"}).status_code == 200
    assert expiry_of(app) == before
    member.post("/checkout/confirm", data={"agree": "1"})
    assert expiry_of(app) == before + timedelta(days=7)


def test_expired_plan_blocks_the_dashboard_until_renewed(app, member):
    set_expiry(app, datetime.utcnow() - timedelta(days=30))
    assert member.get("/dashboard").location == "/account"
    assert member.get("/api/summary").status_code == 403
    member.post("/subscribe", data={"plan": "weekly"})
    member.post("/checkout/confirm", data={"agree": "1"})
    assert member.get("/dashboard").status_code == 200
    assert abs(expiry_of(app) - datetime.utcnow() - timedelta(days=7)) < timedelta(minutes=1)


@pytest.mark.parametrize("target, expected", [
    ("/dashboard", "/dashboard"), ("//evil.example", None), ("https://evil.example", None),
    ("/\\evil.example", None), ("/\t/evil.example", None), (None, None), ("", None),
])
def test_safe_next(target, expected):
    assert safe_next(target) == expected


def test_posts_without_csrf_token_are_refused(tmp_path):
    app = create_app({"SECRET_KEY": "test", "DATABASE": str(tmp_path / "csrf.db")})
    client = app.test_client()
    client.post("/checkout", data={"email": "a@b.co", "password": "correct-horse"})
    assert client.get_cookie("session") is None or b"pending_order" not in session_payload(client)
    assert client.post("/upload").status_code == 400
    token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/register").text).group(1)
    good = client.post("/checkout", data={"email": "a@b.co", "password": "correct-horse",
                                          "csrf_token": token})
    assert good.status_code == 200
