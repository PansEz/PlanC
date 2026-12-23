"""Write data/sample/ad_log_sample.csv: SIMULATED data for demos, not real people."""
import csv
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "sample" / "ad_log_sample.csv"
START = datetime(2025, 9, 27, 10, 0)
HOURS = 11
STEP = timedelta(seconds=15)
FOLDERS = {"Man": "male", "Woman": "female", "Neutral": "neutral"}


def main() -> None:
    rng = random.Random(2025)
    ads = {label: sorted(path.name for path in (ROOT / "ads" / folder).glob("*.mp4"))
           for label, folder in FOLDERS.items()}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", "overall_gender", "faces_all", "faces_valid",
                         "male", "female", "neutral", "ad_file", "fps"])
        for index in range(int(timedelta(hours=HOURS) / STEP)):
            now = START + index * STEP
            hour = now.hour + now.minute / 60
            # Two busy periods, around lunch and in the evening.
            crowd = 0.4 + 1.6 * math.exp(-(hour - 12.5) ** 2) + 2.2 * math.exp(-(hour - 18.5) ** 2 / 2)
            male = min(6, int(rng.expovariate(1 / (crowd * 0.9))))
            female = min(6, int(rng.expovariate(1 / (crowd * 1.1))))
            neutral = int(rng.random() < 0.08 * crowd)
            valid = male + female
            overall = "Neutral" if not valid else "Man" if male >= female else "Woman"
            ad = ads[overall][index // 4 % len(ads[overall])]
            writer.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), overall, valid + neutral, valid,
                             male, female, neutral, ad, f"{rng.gauss(27, 1.5):.1f}"])


if __name__ == "__main__":
    main()
