"""Configuration, read from environment variables or a local ``.env`` file."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

BASE_DIR = Path(__file__).resolve().parent.parent


def load_config(app: Flask, overrides: dict | None = None) -> None:
    load_dotenv(BASE_DIR / ".env")
    app.config.update(
        MAX_CONTENT_LENGTH=200 * 1024 * 1024,
        DATABASE=os.environ.get("PLC_DB") or str(BASE_DIR / "instance" / "planc.db"),
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SESSION_COOKIE_SAMESITE="Lax",
        PROMPTPAY_NUMBER=os.environ.get("PROMPTPAY_NUMBER") or "000-000-0000",
        PROMPTPAY_NAME=os.environ.get("PROMPTPAY_NAME") or "Demo Account",
        PROMPTPAY_QR=os.environ.get("PROMPTPAY_QR", ""),
        INVEST_FORM_URL=os.environ.get("INVEST_FORM_URL", ""),
    )
    app.config.update(overrides or {})
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = _local_secret_key(BASE_DIR / "instance" / "secret_key")


def _local_secret_key(path: Path) -> str:
    """Create a random key on first run and reuse it, so sessions survive restarts."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()
