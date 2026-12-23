"""Draws the results on the camera preview."""
from __future__ import annotations

import cv2
import numpy as np

from .audience import Audience

COLORS = {"Man": (0, 255, 0), "Woman": (255, 0, 0), None: (80, 80, 80)}  # BGR
FONT = cv2.FONT_HERSHEY_SIMPLEX


def draw(frame: np.ndarray, audience: Audience, overall: str, fps: float) -> np.ndarray:
    canvas = frame.copy()
    for face in audience.faces:
        x1, y1, x2, y2 = face.box
        color = COLORS[face.gender]
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        cv2.putText(canvas, face.text, (x1, y1 - 8), FONT, 0.6, color, 2)
    hud = (f"Overall:{overall}  Faces:{audience.valid}  "
           f"M:{audience.male}  F:{audience.female}  FPS:{fps:.1f}")
    color = (200, 200, 200) if overall == "Neutral" else (0, 255, 0)
    cv2.putText(canvas, hud, (20, 30), FONT, 0.7, color, 2)
    return canvas
