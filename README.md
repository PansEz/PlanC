# PlanC — AI-Powered Digital Signage

A digital sign that chooses its ads from who is standing in front of it. A camera
application estimates the audience with on-device face analysis and plays a matching
ad; a web dashboard turns its log into charts.

![Python 3.10](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white)
![Flask 3](https://img.shields.io/badge/Flask-3.1-000000?logo=flask)
![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-1.23-005CED?logo=onnx)

> **Warning:** Analysing faces can break privacy laws such as Thailand's PDPA. Before using this
> with the public, get legal advice, tell people, and get any consent the law requires.

## Features

- **Audience-aware playback.** Detects faces, votes over 15 frames to avoid flicker, and
  queues an ad from the `male`, `female` or `neutral` folder when the current one ends.
- **Quality gates.** Faces that are too small, blurred or dark are counted as *Neutral*
  instead of being guessed.
- **Private by design.** Frames are analysed in memory. Only counts reach the log, unless
  you ask for a picture with `--snapshot`.
- **Dashboard.** Upload a CSV log, filter it by time and ad, compare ads, and export the
  aggregated data.
- **Accounts and plans.** Sign-up, login and weekly, monthly or yearly plans (demo checkout).

## Preview

<table>
  <tr><th colspan="2">Main website</th></tr>
  <tr><td colspan="2"><img src="docs/screenshots/landing.png" alt="PlanC landing page"></td></tr>
  <tr><th width="50%">Dashboard</th><th width="50%">Account</th></tr>
  <tr>
    <td><img src="docs/screenshots/dashboard.png" alt="Dashboard with audience totals and a chart of faces per hour"></td>
    <td><img src="docs/screenshots/account.png" alt="Account page with the current plan and renewal options"></td>
  </tr>
</table>

The figures shown are simulated.

## How it works

```mermaid
flowchart LR
    camera[Webcam] --> faces[InsightFace] --> gates[Quality gates] --> vote[Audience vote]
    vote --> player[Ad player]
    vote --> log[(CSV log)]
    log -- upload --> dashboard[Flask dashboard]
```

## Getting started

You need **Python 3.10**, the version this project is tested with. The commands are for
Windows PowerShell.

```powershell
py -3.10 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

If `py` cannot find Python 3.10, run `py --list` and use the name it shows, for example
`py -V:Astral/CPython3.10.20 -m venv venv` for a copy installed by uv.

### Website

```powershell
python app.py
```

Open <http://127.0.0.1:5000>, create an account, and choose **Try sample data** on the
dashboard to load the sample log.

### Camera application

```powershell
python Shinjuku.py
```

The first run downloads the InsightFace `buffalo_l` model (about 275 MB) to `models/`.
Press `q` in a window to quit. The log is written to `data/logs/ad_log.csv`.

No webcam? Use an image, or a folder of images, in its place:

```powershell
python Shinjuku.py --source path\to\images
```

| Option | Meaning |
| --- | --- |
| `--source` | Camera number (default `0`), image or folder |
| `--headless --max-frames N` | Run N frames without windows |
| `--log PATH` | Where to write the CSV log |
| `--snapshot PATH` | Save the last annotated frame |

It runs on the CPU by default. For an NVIDIA GPU, replace `onnxruntime` with
`onnxruntime-gpu`; CUDA is then used when available. The GPU path has not been tested.

## Configuration

The website reads environment variables or a `.env` file; copy `.env.example` to start.

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Signs session cookies | Random, kept in `instance/` |
| `HOST`, `PORT` | Address to listen on | `127.0.0.1`, `5000` |
| `FLASK_DEBUG` | `1` turns on debug mode | off |
| `PLC_DB` | SQLite file | `instance/planc.db` |
| `PROMPTPAY_NUMBER`, `PROMPTPAY_NAME`, `PROMPTPAY_QR` | Shown at checkout; the QR path is relative to `static/` | Placeholders |
| `INVEST_FORM_URL` | Link for the landing page button | Opens the dashboard |

Camera settings such as thresholds, playlist mode and log interval are in
[`vision/config.py`](vision/config.py). To add ads, put `.mp4` files in `ads/male`,
`ads/female` or `ads/neutral`; `ads/current` is the fallback for an empty folder.

## Project structure

```text
PlanC/
├── app.py                 Starts the website
├── Shinjuku.py            Starts the camera application
├── planc/                 Website backend
│   ├── auth.py            Login, logout, access rules
│   ├── billing.py         Sign-up, checkout, renewal
│   ├── dashboard.py       Dashboard page and endpoints
│   ├── analytics.py       CSV parsing and statistics
│   └── db.py, plans.py, config.py, ...
├── vision/                Camera application
│   ├── detector.py        Loads InsightFace
│   ├── audience.py        Counts, majority and voting
│   ├── playlist.py        Chooses the next ad
│   ├── player.py          Plays videos
│   └── sources.py, quality.py, ad_log.py, ...
├── templates/, static/    Frontend
├── ads/                   Ad videos by audience
├── data/sample/           Simulated log for the demo
├── scripts/               Sample data and screenshots
├── test/                  Automated tests
└── docs/screenshots/      Images in this README
```

## Log format

| Column | Meaning |
| --- | --- |
| `timestamp` | Local time |
| `overall_gender` | `Man`, `Woman` or `Neutral` after voting |
| `faces_all`, `faces_valid` | Faces seen, and faces good enough to classify |
| `male`, `female`, `neutral` | Counts; `neutral` is seen but not classified |
| `ad_file`, `fps` | Ad on screen, and processing speed |

A row is written every 3 seconds, so the totals count sightings, not unique people. Logs
from the 2025 version can still be uploaded.

## Tests

```powershell
pip install -r requirements-dev.txt
pytest
```

The tests use generated images and a stand-in model, so they need no webcam or download. To
refresh the screenshots, run `python scripts/take_screenshots.py` (needs Chrome or Edge).

## Limitations

- **Payment is a demo.** Ticking a box activates the plan; nothing is checked with a bank.
- Only the estimated gender affects the ad, and a tie counts as *Man*.
- Uploaded logs are held in memory: they disappear on restart and are not shared between
  server workers.
- `python app.py` is a development server. Use a production WSGI server behind HTTPS to
  publish the site.
- The dashboard chart loads Chart.js from a CDN and needs internet access.

## Disclaimer

**AI can make mistakes.** Gender and age are estimates made by a model from a person's
appearance. They can be wrong, and they do not establish anyone's identity. Do not use
them for decisions about individuals.

**Test assets are not for commercial use.** The ads below are included only to test and
demonstrate this project and are not used commercially. Third-party files remain the
property of their respective owners.

| Files | Content |
| --- | --- |
| `ads/male/`, `ads/female/` | AI-generated with Google Gemini. The people and products are not real |
| `ads/neutral/` | Clip from a free video template site |
| `ads/current/` | Fallback ad made by the project author |
| `static/fonts/` | [Inter](https://rsms.me/inter/), under the [SIL Open Font License](static/fonts/Inter-LICENSE.txt) |

The ads advertise nothing real, and their audio has been removed.

InsightFace's pretrained models are also offered for **non-commercial research** only. See
the [InsightFace licence notes](https://github.com/deepinsight/insightface#license).

## License

The source code is released under the [MIT License](LICENSE). It does not cover the ad videos
in `ads/`, the picture `static/img/hero.png`, the Inter font or the InsightFace models, which
keep their own terms.
