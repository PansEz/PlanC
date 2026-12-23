"""Parsing and aggregation of the camera's CSV log. No Flask in here."""
from __future__ import annotations

import gzip
from dataclasses import dataclass, field
from io import BytesIO

import pandas as pd

COUNT_COLUMNS = ["male", "female", "neutral"]
NUMERIC_COLUMNS = [*COUNT_COLUMNS, "faces_valid", "fps"]
COLUMNS = ["timestamp", "ad_file", *NUMERIC_COLUMNS]
# Logs written by the 2025 version of Shinjuku.py call this column "faces_all".
LEGACY_NAMES = {"faces_all": "faces_valid"}

BIN_RULES = {"minute": "min", "hour": "h", "day": "D", "week": "W"}
BIN_LENGTHS = {
    "minute": pd.Timedelta(minutes=1),
    "hour": pd.Timedelta(hours=1),
    "day": pd.Timedelta(days=1),
    "week": pd.Timedelta(weeks=1),
}
MAX_POINTS = 5000
MAX_UNZIPPED = 500 * 1024 * 1024
TOP_ADS = 8


class LogError(ValueError):
    """A problem with the file or the filters that the user can fix."""


@dataclass
class Filters:
    start: str | None = None
    end: str | None = None
    ads: list[str] = field(default_factory=list)
    bin: str = "auto"


def read_log(raw: bytes, filename: str) -> pd.DataFrame:
    """Turn an uploaded ``.csv`` or ``.csv.gz`` into a clean, sorted frame."""
    if filename.lower().endswith(".gz"):
        raw = _unzip(raw)
    try:
        frame = pd.read_csv(
            BytesIO(raw), encoding="utf-8-sig", encoding_errors="ignore", low_memory=False
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise LogError(f"Could not read the CSV file: {error}") from error

    if "faces_valid" not in frame.columns:
        frame = frame.rename(columns=LEGACY_NAMES)
    missing = [name for name in ("timestamp", "male", "female") if name not in frame.columns]
    if missing:
        raise LogError(f"The CSV file is missing required columns: {', '.join(missing)}")
    return _clean(frame)


def _unzip(raw: bytes) -> bytes:
    try:
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            data = stream.read(MAX_UNZIPPED + 1)
    except (OSError, EOFError) as error:
        raise LogError("The .gz file is damaged or not valid") from error
    if len(data) > MAX_UNZIPPED:
        raise LogError("The file is too large once unzipped")
    return data


def _clean(frame: pd.DataFrame) -> pd.DataFrame:
    has_neutral = "neutral" in frame.columns
    has_faces = "faces_valid" in frame.columns
    frame = frame.reindex(columns=COLUMNS)

    frame["timestamp"] = _to_datetime(frame["timestamp"])
    frame = frame.dropna(subset=["timestamp"]).copy()
    if frame.empty:
        raise LogError("No rows with a valid timestamp were found")

    for name in COUNT_COLUMNS + ["faces_valid"]:
        frame[name] = pd.to_numeric(frame[name], errors="coerce").fillna(0)
    frame["fps"] = pd.to_numeric(frame["fps"], errors="coerce")
    if not has_neutral and has_faces:
        rest = frame["faces_valid"] - frame["male"] - frame["female"]
        frame["neutral"] = rest.clip(lower=0)

    # Keep "gym.mp4" out of "./ads\\male\\gym.mp4".
    names = frame["ad_file"].fillna("").astype(str)
    frame["ad_file"] = names.str.replace("\\", "/", regex=False).str.rsplit("/", n=1).str[-1]
    return frame.sort_values("timestamp", kind="stable").reset_index(drop=True)


def _to_datetime(values: pd.Series) -> pd.Series:
    """Accept date strings as well as Unix epochs in seconds or milliseconds."""
    numbers = pd.to_numeric(values, errors="coerce")
    if numbers.notna().mean() > 0.5:
        unit = "ms" if numbers.median() > 1e11 else "s"
        return pd.to_datetime(numbers, unit=unit, errors="coerce")
    times = pd.to_datetime(values, errors="coerce")
    return times.dt.tz_localize(None) if times.dt.tz is not None else times


def describe(frame: pd.DataFrame) -> dict:
    """What the page needs to set up its filters after an upload."""
    return {
        "ads": sorted(name for name in frame["ad_file"].unique() if name),
        "ts_min": frame["timestamp"].iloc[0].isoformat(),
        "ts_max": frame["timestamp"].iloc[-1].isoformat(),
    }


def summarize(frame: pd.DataFrame, filters: Filters) -> dict:
    """KPIs, time series and per-ad totals for the selected rows."""
    rows, start, end = _select(frame, filters)
    if rows.empty:
        return {"empty": True}
    bin_key = _resolve_bin(filters.bin, start, end)
    totals = rows[COUNT_COLUMNS].sum()
    fps = rows["fps"].mean()
    return {
        "empty": False,
        "bin": bin_key,
        "ts_min": start.isoformat(),
        "ts_max": end.isoformat(),
        "kpi": {
            "avg_fps": None if pd.isna(fps) else round(float(fps), 2),
            "gender_mix": _counts(totals),
            "row_count": len(rows),
        },
        "gender_timeseries": [
            {"t": row["timestamp"].isoformat(), **_counts(row)}
            for row in _resample(rows, bin_key).to_dict("records")
        ],
        "ads": _by_ad(rows),
    }


def aggregate_csv(frame: pd.DataFrame, filters: Filters) -> str:
    """The chart's data as CSV text."""
    rows, start, end = _select(frame, filters)
    if rows.empty:
        return ",".join(["timestamp", *COUNT_COLUMNS]) + "\n"
    return _resample(rows, _resolve_bin(filters.bin, start, end)).to_csv(index=False)


def _select(frame: pd.DataFrame, filters: Filters):
    start = _parse_bound(filters.start, frame["timestamp"].iloc[0])
    end = _parse_bound(filters.end, frame["timestamp"].iloc[-1])
    mask = frame["timestamp"].between(start, end)
    if filters.ads:
        mask &= frame["ad_file"].isin(filters.ads)
    return frame[mask], start, end


def _parse_bound(value: str | None, default: pd.Timestamp) -> pd.Timestamp:
    if not value:
        return default
    stamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(stamp):
        raise LogError("The date and time are not valid")
    return stamp.tz_localize(None) if stamp.tzinfo else stamp


def _resolve_bin(requested: str, start: pd.Timestamp, end: pd.Timestamp) -> str:
    span = end - start
    if requested == "auto":
        if span <= pd.Timedelta(minutes=30):
            return "minute"
        if span <= pd.Timedelta(hours=36):
            return "hour"
        return "day" if span <= pd.Timedelta(days=45) else "week"
    if requested not in BIN_RULES:
        raise LogError(f"Unknown bin: {requested}")
    if span / BIN_LENGTHS[requested] > MAX_POINTS:
        raise LogError("This time range is too long for the selected bin. Choose a larger one")
    return requested


def _resample(rows: pd.DataFrame, bin_key: str) -> pd.DataFrame:
    grouped = rows.set_index("timestamp")[COUNT_COLUMNS].resample(BIN_RULES[bin_key]).sum()
    return grouped.astype(int).reset_index()


def _by_ad(rows: pd.DataFrame) -> list[dict]:
    named = rows[rows["ad_file"] != ""]
    totals = named.groupby("ad_file").agg(
        records=("ad_file", "size"), male=("male", "sum"),
        female=("female", "sum"), neutral=("neutral", "sum"),
    )
    top = totals.sort_values("records", ascending=False, kind="stable").head(TOP_ADS)
    return [
        {"ad": name, "records": int(row["records"]), **_counts(row)}
        for name, row in top.iterrows()
    ]


def _counts(row) -> dict:
    return {"Man": int(row["male"]), "Woman": int(row["female"]), "Neutral": int(row["neutral"])}
