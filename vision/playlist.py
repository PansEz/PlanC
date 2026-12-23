"""Chooses which ad to play for the current audience."""
from __future__ import annotations

import random
from pathlib import Path

from . import config


class Playlist:
    def __init__(self, ads_dir: Path = config.ADS_DIR, mode: str = config.PLAYLIST_MODE):
        if mode not in ("cycle", "random", "latest"):
            raise ValueError(f"Unknown playlist mode: {mode}")
        self._ads_dir = Path(ads_dir)
        self._mode = mode
        self._positions = dict.fromkeys(config.AD_FOLDERS, 0)

    def pick(self, audience: str) -> Path:
        """Return the next ad for "Man", "Woman" or "Neutral"."""
        files = self._files(config.AD_FOLDERS[audience])
        if not files:
            files = self._files(config.FALLBACK_FOLDER)
        if not files:
            raise FileNotFoundError(f"No .mp4 ads for {audience} in {self._ads_dir}")
        if self._mode == "random":
            return random.choice(files)
        if self._mode == "latest":
            return files[0]
        position = self._positions[audience]
        self._positions[audience] += 1
        return files[position % len(files)]

    def _files(self, folder: str) -> list[Path]:
        """Newest first; the name breaks ties so that the order is stable."""
        files = (self._ads_dir / folder).glob("*.mp4")
        return sorted(files, key=lambda path: (-path.stat().st_mtime, path.name))


class AdScheduler:
    """Queues one ad per audience change or finished ad, not one per frame."""

    def __init__(self, playlist: Playlist, player):
        self._playlist = playlist
        self._player = player
        self._handled = None

    def update(self, audience: str) -> None:
        state = (audience, self._player.plays)
        if state != self._handled:
            self._player.queue(self._playlist.pick(audience))
            self._handled = state
