"""Frame sources: a live camera, or still images that stand in for one."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from . import config

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


class CameraSource:
    """Reads a webcam on a thread and always hands out the newest frame."""

    def __init__(self, index: int):
        self._capture = self._open(index)
        self._lock = threading.Lock()
        self._frame = None
        self._running = True
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def read(self):
        with self._lock:
            return self._frame

    def close(self) -> None:
        self._running = False
        self._thread.join(timeout=2)
        self._capture.release()

    def _read_loop(self) -> None:
        while self._running:
            ok, frame = self._capture.read()
            with self._lock:
                self._frame = frame if ok else None
            if not ok:
                time.sleep(0.005)

    @staticmethod
    def _open(index: int) -> cv2.VideoCapture:
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        for candidate in dict.fromkeys((index, *config.CAMERA_FALLBACKS)):
            capture = cv2.VideoCapture(candidate, backend)
            if capture.isOpened():
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_SIZE[0])
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_SIZE[1])
                capture.set(cv2.CAP_PROP_FPS, config.CAMERA_FPS)
                return capture
            capture.release()
        raise RuntimeError("Cannot open any camera")


class ImageSource:
    """Simulates a camera by showing each image for ``hold`` frames, in a loop."""

    def __init__(self, path: Path, hold: int = 30):
        path = Path(path)
        files = sorted(path.iterdir()) if path.is_dir() else [path]
        self._images = [self._load(file) for file in files if file.suffix.lower() in IMAGE_TYPES]
        if not self._images:
            raise RuntimeError(f"No images found in {path}")
        self._hold = hold
        self._reads = 0

    def read(self):
        image = self._images[self._reads // self._hold % len(self._images)]
        self._reads += 1
        return image

    def close(self) -> None:
        """Nothing to release."""

    @staticmethod
    def _load(file: Path):
        # imdecode, because cv2.imread cannot open non-ASCII paths on Windows.
        image = cv2.imdecode(np.fromfile(file, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"Cannot read image: {file}")
        return image


def open_source(spec: str):
    """A number opens that camera; anything else is an image or a folder of images."""
    return CameraSource(int(spec)) if spec.isdigit() else ImageSource(Path(spec))
