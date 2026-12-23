"""SQLite access. Every query about users lives here."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from flask import current_app

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    plan TEXT,
    expiry_date TEXT,  -- ISO 8601, UTC
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def _connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or current_app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: str) -> None:
    Path(path).resolve().parent.mkdir(parents=True, exist_ok=True)
    with closing(_connect(path)) as conn, conn:
        conn.execute(SCHEMA)


def get_user_by_id(user_id: str) -> sqlite3.Row | None:
    with closing(_connect()) as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_email(email: str) -> sqlite3.Row | None:
    with closing(_connect()) as conn:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def create_user(email: str, password_hash: str, plan: str, expiry_date: str) -> sqlite3.Row:
    """Insert a user. Raises ``sqlite3.IntegrityError`` when the email is taken."""
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO users (email, password_hash, plan, expiry_date) VALUES (?, ?, ?, ?)",
            (email, password_hash, plan, expiry_date),
        )
    return get_user_by_email(email)


def update_subscription(user_id: str, plan: str, expiry_date: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET plan = ?, expiry_date = ? WHERE id = ?",
            (plan, expiry_date, user_id),
        )
