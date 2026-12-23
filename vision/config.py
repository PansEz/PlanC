"""Settings of the camera application. Edit the values here to tune it."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Camera ---
CAMERA_SIZE = (1280, 720)
CAMERA_FPS = 30
CAMERA_FALLBACKS = (1, 2, 3, 4)  # tried in order when the chosen camera is missing

# --- Face analysis ---
MODEL_NAME = "buffalo_l"
MODEL_ROOT = BASE_DIR  # InsightFace stores its files in <MODEL_ROOT>/models/
DETECTION_SIZE = (640, 640)
VOTE_WINDOW = 15  # frames that vote on the overall audience

# --- Face quality gates: below HARD a face is ignored, below SOFT it is marked "*" ---
MIN_SIDE_HARD, MIN_SIDE_SOFT = 40.0, 60.0
BLUR_HARD, BLUR_SOFT = 10.0, 25.0
BRIGHTNESS_HARD, BRIGHTNESS_SOFT = 30.0, 50.0

# --- Ads ---
ADS_DIR = BASE_DIR / "ads"
AD_FOLDERS = {"Man": "male", "Woman": "female", "Neutral": "neutral"}
FALLBACK_FOLDER = "current"  # used when the audience's folder is empty
PLAYLIST_MODE = "cycle"  # "cycle", "random" or "latest"
AD_WINDOW_HEIGHT = 720  # first size of the window; the width follows the ad

# --- Log ---
LOG_PATH = BASE_DIR / "data" / "logs" / "ad_log.csv"
LOG_INTERVAL_SEC = 3.0
