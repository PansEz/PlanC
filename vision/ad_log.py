"""Appends audience statistics to the CSV file that the dashboard reads."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from .audience import Audience

HEADER = [
    "timestamp", "overall_gender", "faces_all", "faces_valid",
    "male", "female", "neutral", "ad_file", "fps",
]


class AdLog:
    def __init__(self, path: Path, interval: float):
        self._path = self._writable_path(Path(path))
        self._interval = interval
        self._last_write: float | None = None
        is_new = not self._path.exists() or self._path.stat().st_size == 0
        self._file = open(self._path, "a", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file)
        if is_new:
            self._write(HEADER)

    @property
    def path(self) -> Path:
        return self._path

    def record(self, now: float, overall: str, audience: Audience, ad: Path, fps: float) -> None:
        """Write a row, at most once per interval. ``now`` is a monotonic clock."""
        if self._last_write is not None and now - self._last_write < self._interval:
            return
        self._last_write = now
        self._write([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), overall,
            audience.total, audience.valid, audience.male, audience.female,
            audience.neutral, ad.name, f"{fps:.1f}",
        ])

    def close(self) -> None:
        self._file.close()

    def _write(self, row: list) -> None:
        self._writer.writerow(row)
        self._file.flush()

    @staticmethod
    def _writable_path(path: Path) -> Path:
        """Do not mix columns: start a new file if this one has another header."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size:
            with open(path, newline="", encoding="utf-8") as file:
                if next(csv.reader(file), None) != HEADER:
                    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    return path.with_name(f"{path.stem}_{stamp}{path.suffix}")
        return path
