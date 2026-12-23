"""Turns raw face detections into audience counts and one overall label."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import numpy as np

from . import config
from .quality import LOW_CONFIDENCE, UNKNOWN, check_quality


@dataclass
class Face:
    box: tuple[int, int, int, int]
    gender: str | None  # "Man", "Woman" or None when the crop is too poor
    text: str


@dataclass
class Audience:
    faces: list[Face] = field(default_factory=list)

    def count(self, gender: str | None) -> int:
        return sum(face.gender == gender for face in self.faces)

    @property
    def total(self) -> int:
        return len(self.faces)

    @property
    def male(self) -> int:
        return self.count("Man")

    @property
    def female(self) -> int:
        return self.count("Woman")

    @property
    def neutral(self) -> int:
        """Faces that were seen but could not be classified."""
        return self.count(None)

    @property
    def valid(self) -> int:
        return self.male + self.female

    @property
    def majority(self) -> str:
        if self.valid == 0:
            return "Neutral"
        return "Man" if self.male >= self.female else "Woman"


def analyse(frame: np.ndarray, detections) -> Audience:
    """Apply the quality gates to InsightFace detections."""
    height, width = frame.shape[:2]
    faces = []
    for found in detections:
        x1, y1, x2, y2 = (int(value) for value in found.bbox)
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(width - 1, x2), min(height - 1, y2)
        crop = frame[y1:max(y1, y2), x1:max(x1, x2)]
        quality = check_quality(crop)
        gender = {1: "Man", 0: "Woman"}.get(found.gender)
        if quality == UNKNOWN or gender is None:
            faces.append(Face((x1, y1, x2, y2), None, "Unknown"))
            continue
        mark = " *" if quality == LOW_CONFIDENCE else ""
        faces.append(Face((x1, y1, x2, y2), gender, f"{gender}/{int(found.age)}{mark}"))
    return Audience(faces)


class AudienceVote:
    """Smooths the per-frame majority so that one odd frame changes nothing."""

    def __init__(self, window: int = config.VOTE_WINDOW):
        self._votes: deque[str] = deque(maxlen=window)

    def add(self, audience: Audience) -> str:
        self._votes.append(audience.majority)
        return Counter(self._votes).most_common(1)[0][0]
