"""Web API: logins, roles and the complaint -> assign -> repair -> confirm flow."""
import io

import pytest
from fastapi.testclient import TestClient

from api import auth
from api.main import app, init_all
from src import config, db

JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 200


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    up = tmp_path / "uploads"
    up.mkdir()
    monkeypatch.setattr(config, "UPLOAD_DIR", up)
    monkeypatch.setenv("DEMO_OTP", "1")
    init_all()
    auth.create_staff("ENG-1", "Engineer", "engineer", "engineer-pass")
    auth.create_staff("CTR-1", "Contractor", "contractor", "contractor-pass")
    auth.create_staff("CTR-2", "Other Contractor", "contractor", "contractor-pass")
    with TestClient(app) as c:
        yield c


def citizen_token(client, phone="9876543210", name="Priya"):
    r = client.post("/api/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200
    code = r.json()["demo_otp"]
    r = client.post("/api/auth/otp/verify", json={"phone": phone, "otp": code, "name": name})
    assert r.status_code == 200
    return r.json()["token"]


def staff_token(client, emp, pw):
    r = client.post("/api/auth/staff/login", json={"employee_id": emp, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["token"]


H = lambda t: {"Authorization": f"Bearer {t}"}


def test_password_hashing():
    h = auth.hash_password("secret-123")
    assert auth.verify_password("secret-123", h) and not auth.verify_password("wrong", h)
    assert "secret-123" not in h


def test_otp_errors(client):
    assert client.post("/api/auth/otp/request", json={"phone": "12345"}).status_code == 400
    client.post("/api/auth/otp/request", json={"phone": "9876543210"})
    r = client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": "000000x"})
    assert r.status_code == 400 and "Wrong OTP" in r.json()["detail"]


def test_wrong_staff_password(client):
    r = client.post("/api/auth/staff/login", json={"employee_id": "ENG-1", "password": "nope"})
    assert r.status_code == 400


def test_role_separation(client):
    ct = citizen_token(client)
    et = staff_token(client, "ENG-1", "engineer-pass")
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/dashboard", headers=H(ct)).status_code == 403      # citizen cannot see staff pages
    assert client.get("/api/dashboard", headers=H(et)).status_code == 200
    assert client.get("/api/my/complaints", headers=H(et)).status_code == 403  # staff is not a citizen
    assert client.get("/api/me", headers=H(ct)).json()["role"] == "citizen"
    client.post("/api/auth/logout", headers=H(ct))
    assert client.get("/api/me", headers=H(ct)).status_code == 401


def test_full_complaint_flow(client):
    ct = citizen_token(client)
    et = staff_token(client, "ENG-1", "engineer-pass")
    xt = staff_token(client, "CTR-1", "contractor-pass")
    other = staff_token(client, "CTR-2", "contractor-pass")

    r = client.post("/api/complaints", headers=H(ct),
                    files={"photo": ("p.jpg", io.BytesIO(JPG), "image/jpeg")},
                    data={"latitude": "12.93", "longitude": "77.58", "severity": "Critical"})
    assert r.status_code == 200, r.text
    cid = r.json()["complaint_id"]
    mine = client.get("/api/my/complaints", headers=H(ct)).json()
    assert [c["complaint_id"] for c in mine] == [cid] and mine[0]["step"] == 1

    # evidence photo: visible to the owner and staff, not to another citizen
    url = mine[0]["evidence"][0]["url"]
    assert client.get(url, headers=H(ct)).status_code == 200
    assert client.get(url, headers=H(et)).status_code == 200
    stranger = citizen_token(client, "9123456780", "Ravi")
    assert client.get(url, headers=H(stranger)).status_code == 403
    assert client.get(f"/api/complaints/{cid}", headers=H(stranger)).status_code == 403

    # engineer assigns a contractor; only that contractor can report the repair
    ctr = [s for s in client.get("/api/staff?role=contractor", headers=H(et)).json() if s["employee_id"] == "CTR-1"][0]
    r = client.post(f"/api/complaints/{cid}/assign", headers=H(et), json={"contractor_id": ctr["id"], "due_date": "2099-11-30"})
    assert r.json()["status"] == "Assigned"
    assert [c["complaint_id"] for c in client.get("/api/complaints", headers=H(xt)).json()] == [cid]
    assert client.get("/api/complaints", headers=H(other)).json() == []
    files = {"after_photo": ("a.jpg", io.BytesIO(JPG), "image/jpeg")}
    assert client.post(f"/api/complaints/{cid}/repair", headers=H(other), files=files,
                       data={"description": "x"}).status_code == 403
    files = {"after_photo": ("a.jpg", io.BytesIO(JPG), "image/jpeg")}
    r = client.post(f"/api/complaints/{cid}/repair", headers=H(xt), files=files, data={"description": "Filled with hot mix"})
    assert r.json()["status"] == "Resolved" and r.json()["step"] == 3

    # citizen says it is NOT fixed -> reopened; then fixed -> closed
    r = client.post(f"/api/complaints/{cid}/feedback", headers=H(ct), json={"fixed": False, "reason": "still there"})
    assert r.json()["status"] == "Reopened"
    files = {"after_photo": ("a2.jpg", io.BytesIO(JPG), "image/jpeg")}
    assert client.post(f"/api/complaints/{cid}/repair", headers=H(xt), files=files,
                       data={"description": "Re-done properly"}).json()["status"] == "Resolved"
    r = client.post(f"/api/complaints/{cid}/feedback", headers=H(ct), json={"fixed": True})
    assert r.json()["status"] == "Closed" and r.json()["step"] == 4

    k = client.get("/api/dashboard", headers=H(et)).json()["kpis"]
    assert k["reopened"] == 1 and k["open_complaints"] == 0


def test_upload_rejects_bad_types(client):
    ct = citizen_token(client)
    r = client.post("/api/complaints", headers=H(ct), files={"photo": ("x.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
                    data={"latitude": "12.9", "longitude": "77.5"})
    assert r.status_code == 400


def test_media_path_traversal_blocked(client):
    et = staff_token(client, "ENG-1", "engineer-pass")
    assert client.get("/api/media?path=../../etc/passwd", headers=H(et)).status_code == 404


def test_pothole_review(client):
    et = staff_token(client, "ENG-1", "engineer-pass")
    vid = db.create_video("v.mp4", "v.mp4")
    pid = db.insert_pothole({"video_id": vid, "score": 0.7, "severity": "Critical", "priority": "P1 Urgent"})
    r = client.patch(f"/api/potholes/{pid}/review", headers=H(et), json={"status": "Rejected", "note": "shadow"})
    assert r.json()["review_status"] == "Rejected"
    assert client.get("/api/dashboard", headers=H(et)).json()["kpis"]["open_potholes"] == 0


def test_dashboard_counts_resighted_pothole_once(client):
    et = staff_token(client, "ENG-1", "engineer-pass")
    v1, v2 = db.create_video("a.mp4", "a.mp4"), db.create_video("b.mp4", "b.mp4")
    p1 = db.insert_pothole({"video_id": v1, "score": 0.7, "severity": "Critical", "priority": "P1 Urgent"})
    p2 = db.insert_pothole({"video_id": v2, "score": 0.7, "severity": "Critical", "priority": "P1 Urgent"})
    with db.connect() as conn:
        conn.execute("INSERT INTO reinspections (before_video_id, after_video_id, pothole_id, status, matched_pothole_id, created_at) "
                     "VALUES (?, ?, ?, 'Not repaired', ?, ?)", (v1, v2, p1, p2, db.now()))
    k = client.get("/api/dashboard", headers=H(et)).json()["kpis"]
    assert k["open_potholes"] == 1 and k["failed_repairs"] == 1


def _jpg_with_gps(lat, lon):
    from PIL import Image
    im = Image.new("RGB", (64, 48), (90, 90, 90))
    exif = Image.Exif()
    to_dms = lambda v: (float(int(v)), float(int((v % 1) * 60)), round(((v * 60) % 1) * 60, 4))
    exif[0x8825] = {1: "N", 2: to_dms(lat), 3: "E", 4: to_dms(lon)}
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_complaint_video_without_coordinates_uses_video_location(client):
    ct = citizen_token(client)
    mp4 = b"\x00" * 500 + b"\xa9xyz\x00\x12\x15\xc7+12.9352+077.6245/" + b"\x00" * 500
    r = client.post("/api/complaints", headers=H(ct), files={"photo": ("demo_road.mp4", io.BytesIO(mp4), "video/mp4")},
                    data={"severity": "Critical"})
    assert r.status_code == 200, r.text
    assert r.json()["latitude"] == pytest.approx(12.9352) and r.json()["longitude"] == pytest.approx(77.6245)
    c = client.get("/api/my/complaints", headers=H(ct)).json()[0]
    assert c["source_type"] == "video"


def test_complaint_photo_exif_gps(client):
    ct = citizen_token(client)
    r = client.post("/api/complaints", headers=H(ct), files={"photo": ("p.jpg", io.BytesIO(_jpg_with_gps(12.9716, 77.5946)), "image/jpeg")})
    assert r.status_code == 200, r.text
    assert r.json()["latitude"] == pytest.approx(12.9716, abs=1e-3)


def test_complaint_without_any_location_is_rejected_clearly(client):
    ct = citizen_token(client)
    r = client.post("/api/complaints", headers=H(ct), files={"photo": ("demo_road.mp4", io.BytesIO(b"\x00" * 300), "video/mp4")})
    assert r.status_code == 400 and "No location found" in r.json()["detail"]
    assert list((config.UPLOAD_DIR).iterdir()) == []          # rejected upload is not kept


def test_complaint_bad_coordinates(client):
    ct = citizen_token(client)
    r = client.post("/api/complaints", headers=H(ct), files={"photo": ("p.jpg", io.BytesIO(JPG), "image/jpeg")},
                    data={"latitude": "123", "longitude": "77.5"})
    assert r.status_code == 400


def test_edit_profile(client):
    ct = citizen_token(client, name="asdf")
    r = client.patch("/api/me", headers=H(ct), json={"name": "Priya Sharma", "email": "priya@example.com", "area": "Jayanagar"})
    assert r.status_code == 200
    me = client.get("/api/me", headers=H(ct)).json()
    assert (me["name"], me["email"], me["area"]) == ("Priya Sharma", "priya@example.com", "Jayanagar")
    assert client.patch("/api/me", headers=H(ct), json={"name": "A"}).status_code == 400
    assert client.patch("/api/me", headers=H(ct), json={"email": "not-an-email"}).status_code == 400
    assert client.patch("/api/me", headers=H(ct), json={"email": ""}).json()["email"] is None   # clearing is allowed


def test_change_phone_with_otp(client):
    ct = citizen_token(client, phone="9876543210")
    citizen_token(client, phone="9123456780", name="Other")
    assert client.post("/api/me/phone/request", headers=H(ct), json={"phone": "9123456780"}).status_code == 400  # taken
    assert client.post("/api/me/phone/request", headers=H(ct), json={"phone": "9876543210"}).status_code == 400  # same
    code = client.post("/api/me/phone/request", headers=H(ct), json={"phone": "9988776655"}).json()["demo_otp"]
    assert client.post("/api/me/phone/verify", headers=H(ct), json={"phone": "9988776655", "otp": "000000x"}).status_code == 400
    r = client.post("/api/me/phone/verify", headers=H(ct), json={"phone": "9988776655", "otp": code})
    assert r.status_code == 200 and r.json()["phone"] == "9988776655"
    # the new number now signs in to the same account
    code = client.post("/api/auth/otp/request", json={"phone": "9988776655"}).json()["demo_otp"]
    again = client.post("/api/auth/otp/verify", json={"phone": "9988776655", "otp": code}).json()
    assert again["user"]["id"] == client.get("/api/me", headers=H(ct)).json()["id"]


def test_wrong_otp_attempts_are_limited(client):
    client.post("/api/auth/otp/request", json={"phone": "9876543210"})
    for _ in range(5):
        client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": "000000x"})
    r = client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": "000000x"})
    assert "Too many" in r.json()["detail"]


def test_staff_login_ignores_pasted_spaces(client):
    for emp, pw in [("ENG-1", "engineer-pass "), (" eng-1", " engineer-pass"), ("ENG-1​", "﻿engineer-pass\n")]:
        r = client.post("/api/auth/staff/login", json={"employee_id": emp, "password": pw})
        assert r.status_code == 200, (emp, pw, r.text)
    assert client.post("/api/auth/staff/login", json={"employee_id": "ENG-1", "password": "engineer-pas"}).status_code == 400


def test_reset_password_logs_out_old_sessions(client):
    old = staff_token(client, "ENG-1", "engineer-pass")
    auth.reset_password("eng-1", "brand-new-pass")
    assert client.get("/api/me", headers=H(old)).status_code == 401
    assert client.post("/api/auth/staff/login", json={"employee_id": "ENG-1", "password": "engineer-pass"}).status_code == 400
    staff_token(client, "ENG-1", "brand-new-pass")
