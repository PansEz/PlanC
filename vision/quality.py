"""Decides whether a face crop is good enough to classify."""
from __future__ import annotations

import cv2
import numpy as np

from . import config

OK, LOW_CONFIDENCE, UNKNOWN = "ok", "low_conf", "unknown"


def check_quality(face_bgr: np.ndarray) -> str:
    """Grade a crop by its size, sharpness and brightness."""
    if face_bgr.size == 0:
        return UNKNOWN
    side = min(face_bgr.shape[:2])
    gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())

    if (side < config.MIN_SIDE_HARD or blur < config.BLUR_HARD
            or brightness < config.BRIGHTNESS_HARD):
        return UNKNOWN
    if (side < config.MIN_SIDE_SOFT or blur < config.BLUR_SOFT
            or brightness < config.BRIGHTNESS_SOFT):
        return LOW_CONFIDENCE
    return OK
