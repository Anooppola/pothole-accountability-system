"""Duplicate detection: same photo, re-saved photo, nearby location, different pothole, videos, staff flags."""
import io

import cv2
import numpy as np
import pytest
from PIL import Image

from src import complaints, dedup

from .test_api import H, citizen_token, client, staff_token  # noqa: F401


def pothole_image(seed: int, size=(640, 480)) -> np.ndarray:
    """A synthetic road photo with a dark blob; different seeds give clearly different pictures."""
    rng = np.random.default_rng(seed)
    img = np.clip(rng.normal(120, 18, (size[1], size[0], 3)), 0, 255).astype(np.uint8)
    for _ in range(3):
        c = (int(rng.integers(80, size[0] - 80)), int(rng.integers(80, size[1] - 80)))
        cv2.ellipse(img, c, (int(rng.integers(40, 120)), int(rng.integers(25, 70))), int(rng.integers(0, 180)), 0, 360,
                    (int(rng.integers(20, 70)),) * 3, -1)
    cv2.rectangle(img, (0, 0), (size[0] // int(rng.integers(2, 5)), size[1] // 5), (200, 200, 200), -1)
    return img


def as_png(img) -> bytes:
    return cv2.imencode(".png", img)[1].tobytes()


def as_jpg(img, q=70, scale=1.0) -> bytes:
    if scale != 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


@pytest.fixture
def x(client):
    return {"c": client, "a": citizen_token(client, "9876500021", "Anoop"), "b": citizen_token(client, "9876500022", "Bhavya"),
            "eng": staff_token(client, "ENG-1", "engineer-pass")}


def post(x, who, data, lat, lon, name="p.png", sev="Critical"):
    r = x["c"].post("/api/complaints", headers=H(x[who]), files={"photo": (name, io.BytesIO(data), "image/png")},
                    data={"latitude": str(lat), "longitude": str(lon), "severity": sev})
    assert r.status_code == 200, r.text
    return r.json()


# ---------- fingerprint maths ----------
def test_fingerprint_same_resaved_and_different():
    a = pothole_image(1)
    h_png = dedup.dhash(cv2.imdecode(np.frombuffer(as_png(a), np.uint8), 1))
    h_jpg = dedup.dhash(cv2.imdecode(np.frombuffer(as_jpg(a, 60, 0.5), np.uint8), 1))   # resized + recompressed
    h_other = dedup.dhash(pothole_image(2))
    assert dedup.hamming(h_png, h_jpg) <= dedup.SAME_PHOTO_BITS
    assert dedup.hamming(h_png, h_other) > dedup.SIMILAR_PHOTO_BITS


# ---------- the reported bug: same photo, GPS 32 m apart ----------
def test_same_photo_32m_apart_is_merged_as_duplicate(x):
    img = as_png(pothole_image(1))
    first = post(x, "a", img, 12.901303, 77.516545)
    second = post(x, "a", img, 12.901273, 77.516254, sev="Moderate")           # 31.7 m away, as in the screenshot
    assert second["duplicate"] is True and second["complaint_id"] == first["complaint_id"]
    assert "same photo" in second["duplicate_reason"] and "32 m" in second["duplicate_reason"]
    assert len(complaints.list_complaints()) == 1
    c = complaints.get_complaint(first["complaint_id"])
    assert c["duplicate_count"] == 1
    assert any("merged automatically" in h["notes"] for h in complaints.list_status_history(c["complaint_id"]))


def test_resaved_photo_nearby_is_merged(x):
    a = pothole_image(3)
    first = post(x, "a", as_png(a), 12.93, 77.58)
    second = post(x, "b", as_jpg(a, 55, 0.6), 12.9310, 77.58, name="p.jpg")     # 111 m away, re-compressed + resized
    assert second["duplicate"] and second["complaint_id"] == first["complaint_id"]
    assert "almost the same photo" in second["duplicate_reason"]
    # citizen B now follows the original complaint
    assert first["complaint_id"] in [c["complaint_id"] for c in x["c"].get("/api/my/complaints", headers=H(x["b"])).json()]


def test_lookalike_photo_far_away_is_only_flagged(x):
    """Road photos can look alike to the fingerprint - far apart they are flagged for staff, never merged."""
    a = pothole_image(30)
    first = post(x, "a", as_png(a), 12.93, 77.58)
    second = post(x, "b", as_jpg(a, 55, 0.6), 12.95, 77.60, name="p.jpg")       # ~3 km away
    assert not second["duplicate"] and second["possible_duplicate_of"] == first["complaint_id"]
    assert "almost the same photo" in second["possible_reason"]


def test_identical_file_far_away_is_merged(x):
    img = as_png(pothole_image(31))
    first = post(x, "a", img, 12.93, 77.58)
    second = post(x, "b", img, 12.98, 77.63)                                     # same file, ~7 km (wrong GPS)
    assert second["duplicate"] and second["complaint_id"] == first["complaint_id"]


def test_different_photo_same_spot_is_merged_by_location(x):
    first = post(x, "a", as_png(pothole_image(4)), 12.93, 77.58)
    second = post(x, "b", as_png(pothole_image(5)), 12.93005, 77.58)            # 5.6 m
    assert second["duplicate"] and second["complaint_id"] == first["complaint_id"]
    assert "6 m away" in second["duplicate_reason"]


def test_different_photo_30m_away_is_flagged_not_merged(x):
    first = post(x, "a", as_png(pothole_image(6)), 12.93, 77.58)
    second = post(x, "b", as_png(pothole_image(7)), 12.93027, 77.58)            # ~30 m
    assert second["duplicate"] is False and second["complaint_id"] != first["complaint_id"]
    assert second["possible_duplicate_of"] == first["complaint_id"]
    flagged = x["c"].get(f"/api/complaints/{second['complaint_id']}", headers=H(x["eng"])).json()
    assert flagged["possible_duplicate_of"] == first["complaint_id"] and "30 m" in flagged["possible_duplicate_reason"]


def test_different_photo_far_away_is_a_new_complaint(x):
    first = post(x, "a", as_png(pothole_image(8)), 12.93, 77.58)
    second = post(x, "b", as_png(pothole_image(9)), 12.94, 77.59)
    assert not second["duplicate"] and not second["possible_duplicate_of"] and second["complaint_id"] != first["complaint_id"]


def test_closed_complaint_is_not_a_duplicate_target(x):
    img = as_png(pothole_image(10))
    first = post(x, "a", img, 12.93, 77.58)
    x["c"].post(f"/api/complaints/{first['complaint_id']}/action", headers=H(x["eng"]), json={"action": "reject", "notes": "test"})
    again = post(x, "a", img, 12.93, 77.58)                                     # pothole came back after closing
    assert not again["duplicate"] and again["complaint_id"] != first["complaint_id"]


def test_same_video_is_detected(x, tmp_path):
    path = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for i in range(20):
        w.write(cv2.resize(pothole_image(11), (320, 240)))
    w.release()
    data = path.read_bytes()
    up = lambda lat: x["c"].post("/api/complaints", headers=H(x["a"]), files={"photo": ("v.mp4", io.BytesIO(data), "video/mp4")},
                                 data={"latitude": str(lat), "longitude": "77.58"}).json()
    first, second = up(12.93), up(12.931)                                        # 111 m apart
    assert second["duplicate"] and second["complaint_id"] == first["complaint_id"]


# ---------- warning before submitting ----------
def test_check_endpoint_warns_before_submit(x):
    img = as_png(pothole_image(12))
    first = post(x, "a", img, 12.93, 77.58)
    r = x["c"].post("/api/complaints/check", headers=H(x["b"]), files={"photo": ("p.png", io.BytesIO(img), "image/png")},
                    data={"latitude": "12.9303", "longitude": "77.58"})
    m = r.json()
    assert m[0]["complaint_id"] == first["complaint_id"] and m[0]["level"] == "duplicate" and "same photo" in m[0]["reason"]
    assert m[0]["following"] is False
    fresh = x["c"].post("/api/complaints/check", headers=H(x["b"]), files={"photo": ("q.png", io.BytesIO(as_png(pothole_image(13))), "image/png")},
                        data={"latitude": "12.99", "longitude": "77.70"}).json()
    assert fresh == []
    assert len(complaints.list_complaints()) == 1                               # checking never creates a complaint


# ---------- staff side ----------
def test_staff_marks_flagged_complaint_duplicate_or_dismisses(x):
    first = post(x, "a", as_png(pothole_image(14)), 12.93, 77.58)
    second = post(x, "b", as_png(pothole_image(15)), 12.93027, 77.58)
    third = post(x, "b", as_png(pothole_image(16)), 12.92973, 77.58)
    r = x["c"].post(f"/api/complaints/{second['complaint_id']}/action", headers=H(x["eng"]), json={"action": "duplicate", "notes": ""})
    assert r.status_code == 200 and r.json()["status"] == "Duplicate" and r.json()["possible_duplicate_of"] is None
    orig = complaints.get_complaint(first["complaint_id"])
    assert orig["duplicate_count"] == 1                                         # counted on the original
    assert first["complaint_id"] in [c["complaint_id"] for c in x["c"].get("/api/my/complaints", headers=H(x["b"])).json()]
    r = x["c"].post(f"/api/complaints/{third['complaint_id']}/not-duplicate", headers=H(x["eng"]))
    assert r.json()["possible_duplicate_of"] is None and r.json()["status"] == "Registered"
    assert x["c"].post(f"/api/complaints/{third['complaint_id']}/not-duplicate", headers=H(x["a"])).status_code == 403


def test_backfill_flags_existing_duplicates(x):
    """Complaints filed before fingerprinting existed get checked once at start-up."""
    img = as_png(pothole_image(17))
    first = post(x, "a", img, 12.901303, 77.516545)
    second = post(x, "a", as_png(pothole_image(18)), 12.9200, 77.5300)          # unrelated
    from src import db
    with db.connect() as conn:                                                  # simulate old data: same photo, no fingerprints
        conn.execute("UPDATE complaint_evidence SET phash = NULL, sha256 = NULL")
        p = conn.execute("SELECT file_path FROM complaint_evidence WHERE complaint_id = ?", (first["complaint_id"],)).fetchone()[0]
        conn.execute("UPDATE complaint_evidence SET file_path = ? WHERE complaint_id = ?", (p, second["complaint_id"]))
        conn.execute("UPDATE complaints SET latitude = 12.901273, longitude = 77.516254 WHERE complaint_id = ?", (second["complaint_id"],))
    res = dedup.backfill()
    assert res["fingerprinted"] == 2 and res["flagged"] == 1
    c2 = complaints.get_complaint(second["complaint_id"])
    assert c2["possible_duplicate_of"] == first["complaint_id"] and "same photo" in c2["possible_duplicate_reason"]
    assert complaints.get_complaint(first["complaint_id"])["possible_duplicate_of"] is None  # the older one is the original
