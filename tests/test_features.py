"""Repair cost, Road Health Index, transparency page, analytics, ward PDF, escalation,
citizen alerts (in-app + Telegram) and "me too"."""
import io
import json
import os
from datetime import date, timedelta

import pytest

from api import auth, escalation, notify
from src import complaints, db, insights, telegram_notify

from .test_api import JPG, H, citizen_token, client, staff_token  # noqa: F401

TODAY = date.today()


@pytest.fixture
def x(client, monkeypatch):
    monkeypatch.setattr(telegram_notify, "bot_ready", lambda: False)
    auth.create_staff("SEN-1", "Senior Officer", "senior", "senior-pass")
    auth.create_staff("ADM-1", "Admin", "admin", "admin-pass")
    ctx = {"c": client, "cit": citizen_token(client, "9876500001", "Priya"), "cit2": citizen_token(client, "9876500002", "Ravi"),
           "eng": staff_token(client, "ENG-1", "engineer-pass"), "ctr": staff_token(client, "CTR-1", "contractor-pass"),
           "sen": staff_token(client, "SEN-1", "senior-pass")}
    ctx["ctr_id"] = [s for s in client.get("/api/staff?role=contractor", headers=H(ctx["eng"])).json() if s["employee_id"] == "CTR-1"][0]["id"]
    return ctx


def report(x, lat="12.9300", lon="77.5800", sev="Critical", who="cit"):
    photo = JPG + os.urandom(16)                     # a different photo for every report (same file = duplicate)
    r = x["c"].post("/api/complaints", headers=H(x[who]), files={"photo": ("p.jpg", io.BytesIO(photo), "image/jpeg")},
                    data={"latitude": lat, "longitude": lon, "severity": sev})
    assert r.status_code == 200, r.text
    return r.json()["complaint_id"]


def backdate(cid, days):
    when = (TODAY - timedelta(days=days)).isoformat() + "T09:00:00"
    with db.connect() as conn:
        conn.execute("UPDATE complaints SET created_at = ? WHERE complaint_id = ?", (when, cid))
        conn.execute("UPDATE complaint_status_history SET changed_at = ? WHERE complaint_id = ?", (when, cid))


# ---------- 3. repair cost ----------
def test_cost_estimate():
    m = insights.estimate_cost(1.0, "Moderate")
    assert m["area_source"] == "measured" and m["cost"] == round(1800 * 1.1 / 10) * 10
    t = insights.estimate_cost(None, "Critical")
    assert t["area_source"] == "typical" and t["area_m2"] == 1.5
    assert insights.estimate_cost(0.01, "Minor")["cost"] == round(1500 * 1.1 / 10) * 10      # minimum charge
    assert insights.estimate_cost(None, "Weird")["area_m2"] == 0.8                           # unknown -> Moderate


# ---------- 1. wards + Road Health Index ----------
def test_wards_and_rhi():
    assert insights.ward_for(12.93, 77.58) == "Jayanagar" and insights.ward_for(1, 1) == "Unmapped"
    assert insights.rhi(0, 1.0) == {"rhi": 100.0, "grade": "A"}
    assert insights.rhi(10, 1.0) == {"rhi": 36.8, "grade": "D"}   # 10 weighted defects per km
    assert insights.rhi(5, 0) == {"rhi": None, "grade": None}
    assert insights.rhi(100, 1.0)["grade"] == "E"


def test_rhi_grade_bands():
    import math
    for density, grade in [(1, "A"), (4, "B"), (8, "C"), (14, "D"), (30, "E")]:
        assert insights.rhi(density, 1.0)["grade"] == grade, (density, math.exp(-density / 10))


def test_surveyed_km_and_repeat_drive_dedup(client):
    for vid_name in ("d1.mp4", "d2.mp4"):                  # the same 300 m road driven twice
        vid = db.create_video(vid_name, vid_name)
        with db.connect() as conn:
            conn.executemany("INSERT INTO video_gps (video_id, t_s, latitude, longitude) VALUES (?, ?, ?, ?)",
                             [(vid, 0, 12.9200, 77.5800), (vid, 30, 12.9227, 77.5800)])
        db.insert_pothole({"video_id": vid, "score": 0.7, "severity": "Critical", "priority": "P1 Urgent",
                           "latitude": 12.92100, "longitude": 77.58000})
    km = insights.surveyed_km_by_ward()["Jayanagar"]
    assert 0.25 <= km <= 0.40                               # ~300 m, not 600 m
    ai = [d for d in insights.open_defects() if d["kind"] == "ai"]
    assert len(ai) == 1                                     # one physical pothole, not two
    w = [r for r in insights.ward_scorecard() if r["ward"] == "Jayanagar"][0]
    assert w["open"] == 1 and w["weighted_defects"] == 3 and w["rhi"] is not None


# ---------- 7. public transparency page ----------
def test_public_summary_no_login_no_personal_data(x):
    cid = report(x)
    r = x["c"].get("/api/public/summary")                  # no token
    assert r.status_code == 200
    body = r.text
    assert "Priya" not in body and "9876500001" not in body and cid not in body and "uploads" not in body
    data = r.json()
    assert data["totals"]["open"] == 1 and data["points"][0]["ward"] == "Jayanagar"
    assert any(w["ward"] == "Jayanagar" and w["open"] == 1 for w in data["wards"])


# ---------- 8. analytics ----------
def test_analytics(x):
    cid = report(x)
    x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]})
    x["c"].post(f"/api/complaints/{cid}/repair", headers=H(x["ctr"]),
                files={"after_photo": ("a.jpg", io.BytesIO(JPG), "image/jpeg")}, data={"description": "done"})
    assert x["c"].get("/api/analytics", headers=H(x["cit"])).status_code == 403
    a = x["c"].get("/api/analytics?weeks=4", headers=H(x["eng"])).json()
    assert len(a["weeks"]) == 4 and a["weeks"][-1]["created"] == 1 and a["weeks"][-1]["repaired"] == 1
    assert a["sla"]["on_time"] == 1 and a["sla"]["pct"] == 100.0
    assert a["contractors"][0]["awaiting_check"] == 1


# ---------- 9. ward PDF ----------
def test_ward_pdf(x):
    report(x)
    r = x["c"].get("/api/reports/ward.pdf?ward=Jayanagar", headers=H(x["eng"]))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF" and len(r.content) > 1500
    assert "ward-report-Jayanagar" in r.headers["content-disposition"]
    assert x["c"].get("/api/reports/ward.pdf?ward=Atlantis", headers=H(x["eng"])).status_code == 404
    assert x["c"].get("/api/reports/ward.pdf?ward=Jayanagar&month=11-2026", headers=H(x["eng"])).status_code == 400
    assert x["c"].get("/api/reports/ward.pdf?ward=Jayanagar", headers=H(x["cit"])).status_code == 403


# ---------- 10. deadlines + escalation ----------
def test_default_due_date_from_severity(x):
    cid = report(x, sev="Critical")
    r = x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]}).json()
    assert r["assignment"]["due_date"] == (TODAY + timedelta(days=3)).isoformat()


def test_unassigned_complaint_escalates_then_level2_then_clears(x):
    cid = report(x)
    assert escalation.run()["escalated"] == 0                       # new: still within 2 days
    backdate(cid, 5)
    assert escalation.run()["escalated"] == 1
    e = x["c"].get(f"/api/complaints/{cid}", headers=H(x["eng"])).json()["escalation"]
    assert e["level"] == 1 and e["to"] == "Senior Officer" and "Not assigned" in e["reason"]
    assert escalation.run()["escalated"] == 0                       # no repeat at the same level
    sen = x["c"].get("/api/me/notifications", headers=H(x["sen"])).json()
    assert sen["unread"] == 1 and cid in sen["items"][0]["message"]
    with db.connect() as conn:
        conn.execute("UPDATE complaint_escalations SET escalated_at = ? WHERE complaint_id = ?",
                     ((TODAY - timedelta(days=8)).isoformat() + "T09:00:00", cid))
    escalation.run()
    assert escalation.get(cid)["level"] == 2
    # assigning in time clears the 'not assigned' breach
    x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]})
    escalation.run()
    assert escalation.get(cid) is None
    hist = [h["notes"] for h in complaints.list_status_history(cid)]
    assert any("Escalated to Senior Officer" in n for n in hist) and any("Escalated to Admin" in n for n in hist)


def test_overdue_repair_escalates_and_senior_can_act(x):
    cid = report(x)
    x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]})
    escalation.run(today=TODAY + timedelta(days=10))                # 3-day deadline long passed
    assert "overdue" in escalation.get(cid)["reason"]
    # the senior officer can reassign / act on it
    r = x["c"].post(f"/api/complaints/{cid}/action", headers=H(x["sen"]), json={"action": "start"})
    assert r.status_code == 200 and r.json()["status"] == "In Repair"
    x["c"].post(f"/api/complaints/{cid}/repair", headers=H(x["ctr"]),
                files={"after_photo": ("a.jpg", io.BytesIO(JPG), "image/jpeg")}, data={"description": "done"})
    escalation.run(today=TODAY + timedelta(days=10))
    assert escalation.get(cid) is None                              # repaired -> cleared


# ---------- 11. citizen alerts ----------
def test_in_app_alerts_for_reporter_and_me_too_followers(x):
    cid = report(x)
    x["c"].post(f"/api/complaints/{cid}/metoo", headers=H(x["cit2"]))
    x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]})
    for who in ("cit", "cit2"):
        n = x["c"].get("/api/me/notifications", headers=H(x[who])).json()
        assert n["unread"] == 1 and "assigned to a contractor" in n["items"][0]["message"]
        assert "ನಿಮ್ಮ ದೂರು" in n["items"][0]["message"]                 # Kannada line too
        assert n["items"][0]["telegram"] == "not_configured"
    x["c"].post("/api/me/notifications/read", headers=H(x["cit"]))
    assert x["c"].get("/api/me/notifications", headers=H(x["cit"])).json()["unread"] == 0


def test_telegram_alert_sent_to_linked_citizen(x, monkeypatch):
    sent = []
    monkeypatch.setattr(telegram_notify, "bot_ready", lambda: True)
    monkeypatch.setattr(telegram_notify, "bot_username", lambda: "RoadWatchBot")
    monkeypatch.setattr(telegram_notify, "send_to", lambda chat, text: (sent.append((chat, text)), (True, None))[1])
    notify._bot_name["checked"] = 0
    st = x["c"].get("/api/me/telegram", headers=H(x["cit"])).json()
    assert st["configured"] and not st["linked"] and st["link_url"].startswith("https://t.me/RoadWatchBot?start=")
    token = st["link_url"].split("start=")[1]
    assert notify.handle_update({"update_id": 1, "message": {"text": f"/start {token}", "chat": {"id": 4242}}})
    assert not notify.handle_update({"update_id": 2, "message": {"text": "/start wrong", "chat": {"id": 1}}})
    assert x["c"].get("/api/me/telegram", headers=H(x["cit"])).json()["linked"]
    cid = report(x)
    sent.clear()
    x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]})
    assert sent and sent[0][0] == "4242" and cid in sent[0][1]
    assert x["c"].get("/api/me/notifications", headers=H(x["cit"])).json()["items"][0]["telegram"] == "sent"
    x["c"].delete("/api/me/telegram", headers=H(x["cit"]))
    assert not x["c"].get("/api/me/telegram", headers=H(x["cit"])).json()["linked"]


def test_alert_failure_never_breaks_workflow(x, monkeypatch):
    def boom(*a):
        raise RuntimeError("telegram down")
    monkeypatch.setattr(notify, "on_status_change", boom)
    complaints.status_listeners.clear()
    complaints.status_listeners.append(boom)
    try:
        cid = report(x)
        r = x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x["eng"]), json={"contractor_id": x["ctr_id"]})
        assert r.status_code == 200 and r.json()["status"] == "Assigned"
    finally:
        complaints.status_listeners.clear()
        notify.register()


# ---------- 12. me too ----------
def test_nearby_and_me_too(x):
    a = report(x, "12.9300", "77.5800")
    far = report(x, "12.9600", "77.5800", "Minor")
    near = x["c"].get("/api/nearby?lat=12.93005&lon=77.58&radius_m=300", headers=H(x["cit2"])).json()
    assert [n["id"] for n in near] == [a] and near[0]["following"] is False and near[0]["distance_m"] < 10
    r = x["c"].post(f"/api/complaints/{a}/metoo", headers=H(x["cit2"]))
    assert r.status_code == 200 and r.json()["duplicate_count"] == 1
    assert x["c"].post(f"/api/complaints/{a}/metoo", headers=H(x["cit2"])).status_code == 409        # only once
    assert x["c"].post(f"/api/complaints/{a}/metoo", headers=H(x["cit"])).status_code == 409         # reporter already follows
    assert a in [c["complaint_id"] for c in x["c"].get("/api/my/complaints", headers=H(x["cit2"])).json()]
    assert x["c"].get("/api/nearby?lat=12.93&lon=77.58", headers=H(x["cit2"])).json()[0]["following"] is True
    assert x["c"].post(f"/api/complaints/{a}/metoo", headers=H(x["eng"])).status_code == 403          # citizens only
    x["c"].post(f"/api/complaints/{far}/action", headers=H(x["eng"]), json={"action": "reject", "notes": "not a pothole"})
    assert x["c"].post(f"/api/complaints/{far}/metoo", headers=H(x["cit2"])).status_code == 409       # closed
    assert x["c"].post("/api/complaints/CMP-NONE/metoo", headers=H(x["cit2"])).status_code == 404
