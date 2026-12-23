"""Main loop of the camera application."""
from __future__ import annotations

import argparse
import time
from collections import deque
from pathlib import Path

import cv2

from . import config
from .ad_log import AdLog
from .audience import AudienceVote, analyse
from .overlay import draw
from .player import AdPlayer
from .playlist import AdScheduler, Playlist
from .sources import open_source

CAMERA_WINDOW, AD_WINDOW = "Webcam Feed", "Ad Display"


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PlanC audience-aware ad player")
    parser.add_argument("--source", default="0",
                        help="camera number, or an image/folder used instead of a camera")
    parser.add_argument("--headless", action="store_true", help="run without windows")
    parser.add_argument("--max-frames", type=int, default=0, help="stop after N frames (0 = never)")
    parser.add_argument("--log", type=Path, default=config.LOG_PATH, help="CSV log file")
    parser.add_argument("--snapshot", type=Path, help="save the last annotated frame here")
    args = parser.parse_args(argv)
    if args.headless and not args.max_frames:
        parser.error("--headless needs --max-frames, there is no window to press q in")
    return args


def run(args: argparse.Namespace, detector) -> Path:
    """Process frames until the user quits; returns the path of the log."""
    source = open_source(args.source)
    player = log = None
    try:
        playlist = Playlist()
        player = AdPlayer(playlist.pick("Neutral"))
        scheduler = AdScheduler(playlist, player)
        log = AdLog(args.log, config.LOG_INTERVAL_SEC)
        player.start()
        _loop(args, detector, source, player, scheduler, log)
        return log.path
    finally:
        if player:
            player.stop()
        if log:
            log.close()
        source.close()
        if not args.headless:
            cv2.destroyAllWindows()


def _loop(args, detector, source, player, scheduler, log) -> None:
    vote = AudienceVote()
    fps_history: deque[float] = deque(maxlen=30)
    preview = ad_shape = None
    frames = 0
    if not args.headless:
        cv2.namedWindow(CAMERA_WINDOW, cv2.WINDOW_NORMAL)
        cv2.namedWindow(AD_WINDOW, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)

    while not args.max_frames or frames < args.max_frames:
        frame = source.read()
        if frame is None:
            if _quit_pressed(args):
                break
            time.sleep(0.005)
            continue

        started = time.perf_counter()
        audience = analyse(frame, detector.get(frame))
        overall = vote.add(audience)
        scheduler.update(overall)
        fps_history.append(1 / max(1e-6, time.perf_counter() - started))
        fps = sum(fps_history) / len(fps_history)

        log.record(time.monotonic(), overall, audience, player.current, fps)
        preview = draw(frame, audience, overall, fps)
        frames += 1
        if not args.headless:
            cv2.imshow(CAMERA_WINDOW, preview)
            ad_shape = _show_ad(player.frame, ad_shape)
        if _quit_pressed(args):
            break

    if args.snapshot and preview is not None:
        args.snapshot.parent.mkdir(parents=True, exist_ok=True)
        ok, data = cv2.imencode(args.snapshot.suffix or ".png", preview)
        if ok:
            data.tofile(args.snapshot)


def _show_ad(frame, last_shape):
    """Show the ad undistorted, fitting the window whenever its shape changes."""
    if frame is None:
        return last_shape
    if frame.shape != last_shape:
        height, width = frame.shape[:2]
        scale = config.AD_WINDOW_HEIGHT / height
        cv2.resizeWindow(AD_WINDOW, round(width * scale), config.AD_WINDOW_HEIGHT)
    cv2.imshow(AD_WINDOW, frame)
    return frame.shape


def _quit_pressed(args) -> bool:
    return not args.headless and cv2.waitKey(1) & 0xFF == ord("q")


def main(argv=None) -> None:
    args = parse_args(argv)
    from .detector import load_detector  # slow import, so --help stays fast

    log_path = run(args, load_detector())
    print(f"[INFO] Log saved to {log_path}")
