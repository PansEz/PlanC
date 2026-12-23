"""Plays ad videos on a background thread."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import cv2


class AdPlayer(threading.Thread):
    """Streams ads from disk. A queued ad starts when the current one ends."""

    def __init__(self, first_ad: Path):
        super().__init__(daemon=True)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._frame = None
        self._next: Path | None = None
        self._plays = 0
        self._current = Path(first_ad)
        self._capture = self._open(self._current)

    @property
    def current(self) -> Path:
        with self._lock:
            return self._current

    @property
    def plays(self) -> int:
        """How many ads have finished; changes each time an ad starts over."""
        with self._lock:
            return self._plays

    @property
    def frame(self):
        with self._lock:
            return self._frame

    def queue(self, path: Path) -> None:
        with self._lock:
            self._next = Path(path)

    def stop(self) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=2)

    def run(self) -> None:
        deadline = time.perf_counter()
        while not self._stop_event.is_set():
            ok, frame = self._capture.read()
            if not ok:
                self._advance()
                deadline = time.perf_counter()
                continue
            with self._lock:
                self._frame = frame
            deadline = max(deadline + 1 / self._fps(), time.perf_counter() - 0.5)
            self._stop_event.wait(max(0.0, deadline - time.perf_counter()))
        self._capture.release()

    def _advance(self) -> None:
        with self._lock:
            path = self._next or self._current
            self._next = None
        try:
            capture = self._open(path)
        except RuntimeError as error:
            print(f"[WARN] {error}")
            capture, path = self._capture, self._current
            capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self._stop_event.wait(0.5)  # never spin on a broken file
        else:
            self._capture.release()
        with self._lock:
            self._capture, self._current = capture, path
            self._plays += 1

    def _fps(self) -> float:
        fps = self._capture.get(cv2.CAP_PROP_FPS)
        return fps if fps and fps > 1 else 30.0

    @staticmethod
    def _open(path: Path) -> cv2.VideoCapture:
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            raise RuntimeError(f"Cannot open ad: {path}")
        return capture
