"""CSV parsing, statistics and the dashboard endpoints."""
import gzip
import io

import pytest

from conftest import sign_up
from planc import analytics
from planc.analytics import Filters, LogError, read_log, summarize

NEW = ("timestamp,overall_gender,faces_all,faces_valid,male,female,neutral,ad_file,fps\n"
       "2025-09-01 10:00:00,Man,4,3,2,1,1,gym.mp4,30\n"
       "2025-09-01 10:00:50,Woman,2,2,0,2,0,sale.mp4,20\n")
# Exactly what the 2025 camera script wrote.
OLD = ("timestamp,overall_gender,faces_all,male,female,ad_file,fps\n"
       "2025-09-01 10:00:00,Man,5,3,1,./ads\\male\\gym.mp4,30\n"
       "2025-09-01 12:00:00,Man,2,2,0,./ads/male/gym.mp4,20\n")


def upload(client, text, name="log.csv"):
    raw = text if isinstance(text, bytes) else text.encode()
    return client.post("/upload", data={"file": (io.BytesIO(raw), name)})


def test_new_log_totals():
    result = summarize(read_log(NEW.encode(), "a.csv"), Filters())
    assert result["kpi"] == {"avg_fps": 25.0, "row_count": 2,
                             "gender_mix": {"Man": 2, "Woman": 3, "Neutral": 1}}
    assert [ad["ad"] for ad in result["ads"]] == ["gym.mp4", "sale.mp4"]


def test_old_log_still_works():
    result = summarize(read_log(OLD.encode(), "a.csv"), Filters())
    assert result["kpi"]["gender_mix"] == {"Man": 5, "Woman": 1, "Neutral": 1}
    assert result["ads"] == [{"ad": "gym.mp4", "records": 2, "Man": 5, "Woman": 1, "Neutral": 1}]
    assert [point["Man"] for point in result["gender_timeseries"]] == [3, 0, 2]


def test_filters():
    frame = read_log(NEW.encode(), "a.csv")
    assert summarize(frame, Filters(ads=["sale.mp4"]))["kpi"]["gender_mix"]["Woman"] == 2
    assert summarize(frame, Filters(end="2025-09-01T10:00:30"))["kpi"]["row_count"] == 1
    assert summarize(frame, Filters(start="2026-01-01"))["empty"] is True


@pytest.mark.parametrize("stamp", ["1756720800", "1756720800000", "2025-09-01T10:00:00Z"])
def test_timestamp_formats(stamp):
    frame = read_log(f"timestamp,male,female\n{stamp},1,1\n".encode(), "a.csv")
    assert str(frame["timestamp"][0]) == "2025-09-01 10:00:00"


def test_missing_fps_is_not_counted_as_zero():
    text = "timestamp,male,female,fps\n2025-09-01 10:00,1,0,30\n2025-09-01 10:01,1,0,\n"
    assert summarize(read_log(text.encode(), "a.csv"), Filters())["kpi"]["avg_fps"] == 30


@pytest.mark.parametrize("raw, name", [
    (b"", "a.csv"), (b"foo,bar\n1,2\n", "a.csv"), (b"not gzip", "a.csv.gz"),
    (b"timestamp,male,female\nhello,1,1\n", "a.csv"),
])
def test_bad_files_give_a_clear_error(raw, name):
    with pytest.raises(LogError):
        read_log(raw, name)


def test_bin_choice_and_limits():
    frame = read_log(b"timestamp,male,female\n2024-01-01,1,1\n2025-09-01,1,1\n", "a.csv")
    assert summarize(frame, Filters())["bin"] == "week"
    for bad in ("minute", "nonsense"):
        with pytest.raises(LogError):
            summarize(frame, Filters(bin=bad))


def test_upload_summary_and_download(member):
    assert member.get("/api/log").json == {"ok": True, "loaded": False}
    assert member.get("/api/summary").status_code == 400
    log = upload(member, gzip.compress(NEW.encode()), "log.csv.gz").json
    assert log["ads"] == ["gym.mp4", "sale.mp4"]
    current = member.get("/api/log").json
    assert (current["loaded"], current["name"], current["sample"]) == (True, "log.csv.gz", False)
    assert member.get("/api/summary?ad=gym.mp4").json["kpi"]["row_count"] == 1
    assert member.get("/api/summary?bin=nonsense").status_code == 400

    csv = member.get("/download/aggregated.csv?bin=hour")
    assert csv.text.splitlines() == ["timestamp,male,female,neutral", "2025-09-01 10:00:00,2,3,1"]
    empty = member.get("/download/aggregated.csv?start=2030-01-01")
    assert empty.text == "timestamp,male,female,neutral\n"


def test_users_do_not_see_each_others_data(app, member):
    upload(member, NEW)
    other = app.test_client()
    sign_up(other, email="other@example.com")
    assert other.get("/api/log").json["loaded"] is False


def test_sample_log(member):
    log = member.post("/upload/sample").json
    assert log["ok"] and log["ads"] and log["sample"] is True
    assert member.get("/api/log").json["sample"] is True
    assert member.get("/api/summary").json["kpi"]["row_count"] == 2640


def test_endpoints_need_login(client):
    for method, path in (("post", "/upload"), ("get", "/api/log"), ("get", "/api/summary")):
        assert getattr(client, method)(path).status_code == 401


def test_too_large_upload(app, member):
    app.config["MAX_CONTENT_LENGTH"] = 100
    assert upload(member, NEW * 5).status_code == 413


def test_columns_match_what_the_camera_writes():
    from vision.ad_log import HEADER
    assert set(analytics.COLUMNS) <= set(HEADER)
