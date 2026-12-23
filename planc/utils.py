"""Small request helpers shared by the blueprints."""
from __future__ import annotations

from urllib.parse import urlsplit

from flask import request


def wants_json() -> bool:
    """True for endpoints that the dashboard calls with ``fetch``."""
    return request.path.startswith(("/api/", "/upload"))


def safe_next(target: str | None) -> str | None:
    """Return ``target`` only when it is a path on this site (no open redirects)."""
    if not target or not target.startswith("/") or "\\" in target:
        return None
    if any(ord(char) < 32 for char in target):
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or target.startswith("//"):
        return None
    return target
