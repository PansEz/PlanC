"""Camera application, driven by generated images and a stand-in model. No webcam."""
import csv
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from planc.analytics import Filters, read_log, summarize
from vision import app as camera_app
from vision import config
from vision.ad_log import HEADER, AdLog
from vision.audience import Audience, AudienceVote, Face, analyse
from vision.player import AdPlayer
from vision.playlist import AdScheduler, Playlist
from vision.quality import LOW_CONFIDENCE, OK, UNKNOWN, check_quality
from vision.sources import ImageSource, open_source


def noise(side, low=0, high=255):
    return np.random.default_rng(1).integers(low, high, (side, side, 3), dtype=np.uint8)


@pytest.fixture
def images(tmp_path):
    """Three images of different sizes that stand in for the webcam."""
    folder = tmp_path / "images"
    folder.mkdir()
    for side in (460, 500, 540):
        cv2.imwrite(str(folder / f"{side}.png"), noise(side))
    return folder


def detection(gender, box=(0, 0, 100, 100), age=30):
    return SimpleNamespace(bbox=np.array(box, dtype=float), gender=gender, age=age)


def crowd(*genders):
    return Audience([Face((0, 0, 1, 1), gender, "") for gender in genders])


def ads_folder(root, **folders):
    for folder, names in folders.items():
        (root / folder).mkdir()
        for name in names:
            (root / folder / name).touch()
    return root


@pytest.mark.parametrize("image, expected", [
    (noise(100), OK), (noise(50), LOW_CONFIDENCE), (noise(30), UNKNOWN),
    (np.full((100, 100, 3), 128, np.uint8), UNKNOWN),  # no detail, so blurred
    (noise(100, 0, 20), UNKNOWN),  # too dark
    (np.empty((0, 5, 3), np.uint8), UNKNOWN),
])
def test_quality(image, expected):
    assert check_quality(image) == expected


def test_analyse_counts_faces():
    found = [detection(1), detection(0), detection(1, (0, 0, 20, 20)), detection(0, (90, 90, 400, 400)),
             detection(1, (500, 500, 600, 600))]
    audience = analyse(noise(200), found)
    assert (audience.total, audience.male, audience.female, audience.neutral) == (5, 1, 2, 2)
    assert audience.majority == "Woman"


def test_majority_and_vote():
    assert crowd().majority == crowd(None).majority == "Neutral"
    assert crowd("Man", "Woman").majority == "Man"
    vote = AudienceVote(window=5)
    labels = [vote.add(crowd(gender)) for gender in ["Man", "Man", "Woman", "Man", "Woman", "Woman"]]
    assert labels == ["Man", "Man", "Man", "Man", "Man", "Woman"]


def test_playlist_cycles_and_falls_back(tmp_path):
    playlist = Playlist(ads_folder(tmp_path, male=["a.mp4", "b.mp4"], current=["f.mp4"]))
    assert len({playlist.pick("Man") for _ in range(2)}) == 2
    assert playlist.pick("Woman").name == "f.mp4"
    with pytest.raises(FileNotFoundError):
        Playlist(tmp_path / "missing").pick("Man")


def test_scheduler_picks_once_per_play_or_audience_change(tmp_path):
    queued = []
    player = SimpleNamespace(plays=0, queue=lambda path: queued.append(path.parent.name + path.name))
    scheduler = AdScheduler(
        Playlist(ads_folder(tmp_path, male=["a.mp4", "b.mp4"], female=["c.mp4"]), "cycle"), player)
    for _ in range(50):
        scheduler.update("Man")
    assert len(queued) == 1
    player.plays = 1
    scheduler.update("Man")
    scheduler.update("Woman")
    scheduler.update("Woman")
    assert len(queued) == 3 and queued[0] != queued[1] and queued[2] == "femalec.mp4"


def make_video(path, color, frames=6):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (72, 128))
    for _ in range(frames):
        writer.write(np.full((128, 72, 3), color, np.uint8))
    writer.release()
    return path


def test_player_switches_after_the_ad_ends_and_keeps_its_shape(tmp_path):
    first, second = make_video(tmp_path / "1.mp4", 40), make_video(tmp_path / "2.mp4", 200)
    player = AdPlayer(first)
    player.queue(second)
    assert player.current == first
    player.start()
    deadline = time.time() + 5
    while time.time() < deadline and (player.current != second or player.frame.mean() < 150):
        time.sleep(0.01)
    player.stop()
    assert player.current == second and player.frame.shape == (128, 72, 3)
    assert player.frame.mean() > 150 and player.plays >= 1


def test_player_survives_a_broken_ad(tmp_path):
    good, broken = make_video(tmp_path / "1.mp4", 40), tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    player = AdPlayer(good)
    player.queue(broken)
    player.start()
    deadline = time.time() + 5
    while time.time() < deadline and player.plays < 2:
        time.sleep(0.01)
    player.stop()
    assert player.current == good and player.plays >= 2


def test_all_bundled_ads_can_be_read():
    ads = list(config.ADS_DIR.glob("*/*.mp4"))
    assert {path.parent.name for path in ads} == {"male", "female", "neutral", "current"}
    for path in ads:
        capture = cv2.VideoCapture(str(path))
        assert capture.read()[0], path
        capture.release()


def test_image_source_replaces_the_camera(images):
    source = open_source(str(images))
    assert isinstance(source, ImageSource)
    shapes = [source.read().shape for _ in range(91)]
    assert len(set(shapes)) == 3 and shapes[0] == shapes[90] != shapes[30]
    with pytest.raises(RuntimeError):
        ImageSource(images.parent)


def test_log_interval_and_header_change(tmp_path):
    path = tmp_path / "ad_log.csv"
    path.write_text("timestamp,overall_gender,faces_all,male,female,ad_file,fps\n", encoding="utf-8")
    log = AdLog(path, interval=3)
    for now in (0, 1, 2.9, 3, 5, 6):
        log.record(now, "Man", crowd("Man", None), Path("ads/male/gym.mp4"), 30)
    log.close()
    assert log.path != path and len(path.read_text().splitlines()) == 1
    with open(log.path, newline="") as file:
        rows = list(csv.reader(file))
    assert rows[0] == HEADER and len(rows) == 4
    assert rows[1][1:] == ["Man", "2", "1", "1", "0", "1", "gym.mp4", "30.0"]


def test_whole_loop_writes_a_log_the_dashboard_can_read(tmp_path, images):
    class FakeDetector:
        def get(self, frame):
            return [detection(1, (0, 0, 150, 150)), detection(0, (150, 0, 300, 150)),
                    detection(0, (300, 0, 450, 150))]

    args = camera_app.parse_args([
        "--source", str(images), "--headless", "--max-frames", "40",
        "--log", str(tmp_path / "log.csv"), "--snapshot", str(tmp_path / "shot.png")])
    path = camera_app.run(args, FakeDetector())
    summary = summarize(read_log(path.read_bytes(), path.name), Filters())
    assert sum(summary["kpi"]["gender_mix"].values()) == 3 * summary["kpi"]["row_count"]
    assert (tmp_path / "shot.png").stat().st_size > 0


def test_headless_needs_a_frame_limit():
    with pytest.raises(SystemExit):
        camera_app.parse_args(["--headless"])
