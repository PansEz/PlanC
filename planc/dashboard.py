"""Dashboard page and its JSON/CSV endpoints."""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock

import pandas as pd
from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user

from . import analytics
from .auth import subscription_required
from .config import BASE_DIR

bp = Blueprint("dashboard", __name__)

SAMPLE_LOG = BASE_DIR / "data" / "sample" / "ad_log_sample.csv"


class LogStore:
    """Keeps the latest upload of each user in memory.

    It lives in one process: data is lost on restart and is not shared between
    several server workers.
    """

    def __init__(self, max_users: int = 20):
        self._frames: OrderedDict[str, pd.DataFrame] = OrderedDict()
        self._lock = Lock()
        self._max_users = max_users

    def put(self, user_id: str, frame: pd.DataFrame) -> None:
        with self._lock:
            self._frames[user_id] = frame
            self._frames.move_to_end(user_id)
            while len(self._frames) > self._max_users:
                self._frames.popitem(last=False)

    def get(self, user_id: str) -> pd.DataFrame | None:
        with self._lock:
            return self._frames.get(user_id)


store = LogStore()


@bp.errorhandler(analytics.LogError)
def log_error(error):
    return _fail(str(error))


@bp.route("/dashboard")
@subscription_required
def dashboard():
    return render_template("dashboard.html")


@bp.route("/upload", methods=["POST"])
@subscription_required
def upload():
    file = request.files.get("file")
    if file is None or not file.filename:
        return _fail("Please choose a CSV file")
    return _load(analytics.read_log(file.read(), file.filename), file.filename)


@bp.route("/upload/sample", methods=["POST"])
@subscription_required
def upload_sample():
    """Load the simulated log that ships with the project."""
    return _load(analytics.read_log(SAMPLE_LOG.read_bytes(), SAMPLE_LOG.name), SAMPLE_LOG.name, sample=True)


@bp.route("/api/log")
@subscription_required
def api_log():
    """Describe the data already loaded, so that a page refresh keeps it."""
    frame = store.get(current_user.id)
    if frame is None:
        return jsonify({"ok": True, "loaded": False})
    return jsonify({"ok": True, "loaded": True, **frame.attrs, **analytics.describe(frame)})


@bp.route("/api/summary")
@subscription_required
def api_summary():
    frame = store.get(current_user.id)
    if frame is None:
        return _fail("No data yet. Please upload a CSV file")
    return jsonify({"ok": True, **analytics.summarize(frame, _filters())})


@bp.route("/download/aggregated.csv")
@subscription_required
def download_aggregated():
    frame = store.get(current_user.id)
    if frame is None:
        return _fail("No data yet. Please upload a CSV file")
    return Response(
        analytics.aggregate_csv(frame, _filters()),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=aggregated.csv"},
    )


def _load(frame: pd.DataFrame, name: str, sample: bool = False):
    frame.attrs = {"name": name, "sample": sample}
    store.put(current_user.id, frame)
    return jsonify({"ok": True, **frame.attrs, **analytics.describe(frame)})


def _filters() -> analytics.Filters:
    args = request.args
    return analytics.Filters(
        start=args.get("start"),
        end=args.get("end"),
        ads=args.getlist("ad"),
        bin=args.get("bin", "auto"),
    )


def _fail(message: str, status: int = 400):
    return jsonify({"ok": False, "error": message}), status
