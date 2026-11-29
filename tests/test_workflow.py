"""Complaint workflow: every allowed and forbidden step, for every role."""
import io
import os
from datetime import date, timedelta

import pytest

from api import workflow
from src import complaints

from .test_api import JPG, H, citizen_token, client, staff_token  # noqa: F401  (fixture)

FUTURE = (date.today() + timedelta(days=7)).isoformat()
PAST = (date.today() - timedelta(days=3)).isoformat()


@pytest.fixture
def ctx(client):
    ct = citizen_token(client)
    et = staff_token(client, "ENG-1", "engineer-pass")
    xt = staff_token(client, "CTR-1", "contractor-pass")
    ot = staff_token(client, "CTR-2", "contractor-pass")
    ctrs = {s["employee_id"]: s["id"] for s in client.get("/api/staff?role=contractor", headers=H(et)).json()}
    return {"c": client, "citizen": ct, "eng": et, "ctr": xt, "other": ot, "ctr_id": ctrs["CTR-1"], "other_id": ctrs["CTR-2"]}


def new_complaint(x, lat="12.93"):
    r = x["c"].post("/api/complaints", headers=H(x["citizen"]), files={"photo": ("p.jpg", io.BytesIO(JPG + os.urandom(16)), "image/jpeg")},
                    data={"latitude": lat, "longitude": "77.58", "severity": "Moderate"})
    assert r.status_code == 200, r.text
    return r.json()["complaint_id"]


def act(x, cid, action, who="eng", notes=""):
    return x["c"].post(f"/api/complaints/{cid}/action", headers=H(x[who]), json={"action": action, "notes": notes})


def assign(x, cid, who="eng", ctr="ctr_id", due=FUTURE):
    return x["c"].post(f"/api/complaints/{cid}/assign", headers=H(x[who]), json={"contractor_id": x[ctr], "due_date": due})


def repair(x, cid, who="ctr"):
    return x["c"].post(f"/api/complaints/{cid}/repair", headers=H(x[who]),
                       files={"after_photo": ("a.jpg", io.BytesIO(JPG), "image/jpeg")}, data={"description": "Filled with hot mix"})


def status(x, cid):
    return x["c"].get(f"/api/complaints/{cid}", headers=H(x["eng"])).json()["status"]


# ---------- the rules themselves ----------
def test_allowed_actions_table():
    A = workflow.allowed_actions
    assert A("Registered", "engineer", False, False) == ["review", "assign", "duplicate", "reject"]
    assert A("Assigned", "engineer", True, False) == ["reassign", "start", "repair"]
    assert A("Assigned", "contractor", True, True) == ["start", "repair"]
    assert A("Assigned", "contractor", True, False) == []            # someone else's job
    assert A("Resolved", "engineer", True, False) == ["verify", "reopen"]
    assert A("Resolved", "contractor", True, True) == []
    assert A("Closed", "engineer", True, False) == ["reopen"]
    assert A("Duplicate", "engineer", False, False) == ["restore"]
    assert A("Reopened", "engineer", True, False) == ["review", "assign", "reject", "repair"]
    assert A("Reopened", "contractor", True, True) == ["start", "repair"]
    assert A("Reopened", "engineer", False, False) == ["review", "assign", "reject"]


# ---------- the original bug ----------
def test_resolved_status_shows_and_cannot_be_overwritten_by_stale_form(ctx):
    cid = new_complaint(ctx)
    assign(ctx, cid)
    assert repair(ctx, cid).json()["status"] == "Resolved"
    listed = {c["complaint_id"]: c for c in ctx["c"].get("/api/complaints", headers=H(ctx["eng"])).json()}
    assert listed[cid]["status"] == "Resolved" and listed[cid]["actions"] == ["verify", "reopen"]
    # the old page could send "Registered" from a stale dropdown - that endpoint is gone
    assert ctx["c"].patch(f"/api/complaints/{cid}/status", headers=H(ctx["eng"]), json={"status": "Registered"}).status_code in (404, 405)
    assert act(ctx, cid, "review").status_code == 409
    assert status(ctx, cid) == "Resolved"


# ---------- happy paths ----------
def test_full_path_verified_by_engineer(ctx):
    cid = new_complaint(ctx)
    assert act(ctx, cid, "review").json()["status"] == "Under Review"
    r = assign(ctx, cid)
    assert r.json()["status"] == "Assigned" and r.json()["assignment"]["due_date"] == FUTURE
    assert act(ctx, cid, "start", "ctr").json()["status"] == "In Repair"
    assert repair(ctx, cid).json()["status"] == "Resolved"
    r = act(ctx, cid, "verify")
    assert r.json()["status"] == "Closed" and r.json()["step"] == 4
    hist = [h["new_status"] for h in ctx["c"].get(f"/api/complaints/{cid}", headers=H(ctx["eng"])).json()["history"]]
    assert hist == ["Registered", "Under Review", "Assigned", "In Repair", "Resolved", "Closed"]   # no duplicates, no backwards jumps


def test_citizen_confirms_or_reopens(ctx):
    cid = new_complaint(ctx)
    assign(ctx, cid)
    repair(ctx, cid)
    r = ctx["c"].post(f"/api/complaints/{cid}/feedback", headers=H(ctx["citizen"]), json={"fixed": False, "reason": "still deep"})
    assert r.json()["status"] == "Reopened" and r.json()["reopened_count"] == 1
    # same contractor can redo the job, then the citizen confirms
    assert act(ctx, cid, "start", "ctr").json()["status"] == "In Repair"
    repair(ctx, cid)
    assert ctx["c"].post(f"/api/complaints/{cid}/feedback", headers=H(ctx["citizen"]), json={"fixed": True}).json()["status"] == "Closed"


def test_citizen_feedback_only_after_repair(ctx):
    cid = new_complaint(ctx)
    r = ctx["c"].post(f"/api/complaints/{cid}/feedback", headers=H(ctx["citizen"]), json={"fixed": True})
    assert r.status_code == 409 and status(ctx, cid) == "Registered"


def test_reassign_to_other_contractor(ctx):
    cid = new_complaint(ctx)
    assign(ctx, cid)
    act(ctx, cid, "start", "ctr")
    r = assign(ctx, cid, ctr="other_id")
    assert r.json()["status"] == "Assigned" and r.json()["assignment"]["contractor_id"] == ctx["other_id"]
    assert "Reassigned" in r.json()["history"][-1]["notes"]
    assert repair(ctx, cid, "ctr").status_code == 403          # old contractor lost the job
    assert repair(ctx, cid, "other").json()["status"] == "Resolved"


def test_duplicate_and_restore(ctx):
    cid = new_complaint(ctx)
    assert act(ctx, cid, "duplicate", notes="same as CMP-1").json()["status"] == "Duplicate"
    assert assign(ctx, cid).status_code == 409
    assert act(ctx, cid, "restore").json()["status"] == "Registered"


def test_reject_needs_reason(ctx):
    cid = new_complaint(ctx)
    r = act(ctx, cid, "reject")
    assert r.status_code == 400 and "reason" in r.json()["detail"]
    assert act(ctx, cid, "reject", notes="not a pothole – a speed bump").json()["status"] == "Closed"
    assert act(ctx, cid, "reopen", notes="citizen sent new photo").json()["status"] == "Reopened"


def test_reopen_needs_reason_and_counts(ctx):
    cid = new_complaint(ctx)
    assign(ctx, cid)
    repair(ctx, cid)
    assert act(ctx, cid, "reopen").status_code == 400
    r = act(ctx, cid, "reopen", notes="patch already broken")
    assert r.json()["status"] == "Reopened" and r.json()["reopened_count"] == 1


# ---------- forbidden steps ----------
def test_cannot_repair_before_assignment(ctx):
    cid = new_complaint(ctx)
    r = repair(ctx, cid, "eng")
    assert r.status_code == 400 and "Assign a contractor first" in r.json()["detail"]


def test_contractor_limits(ctx):
    cid = new_complaint(ctx)
    assign(ctx, cid)
    assert ctx["c"].get(f"/api/complaints/{cid}", headers=H(ctx["other"])).status_code == 403   # not their job
    assert act(ctx, cid, "start", "other").status_code == 403
    assert act(ctx, cid, "verify", "ctr").status_code == 403                                   # contractors cannot close
    assert ctx["c"].post(f"/api/complaints/{cid}/assign", headers=H(ctx["ctr"]),
                         json={"contractor_id": ctx["ctr_id"]}).status_code == 403
    repair(ctx, cid)
    assert act(ctx, cid, "verify", "ctr").status_code == 403


def test_bad_inputs(ctx):
    cid = new_complaint(ctx)
    assert act(ctx, cid, "fly").status_code == 400
    assert act(ctx, cid, "assign").status_code == 400                     # must use the assign form
    assert assign(ctx, cid, due=PAST).status_code == 400
    assert assign(ctx, cid, due="30-12-2026").status_code == 400
    assert ctx["c"].post(f"/api/complaints/{cid}/assign", headers=H(ctx["eng"]), json={"contractor_id": 99999}).status_code == 400
    assert act(ctx, "CMP-NOPE", "review").status_code == 404
    assign(ctx, cid)
    r = ctx["c"].post(f"/api/complaints/{cid}/repair", headers=H(ctx["ctr"]),
                      files={"after_photo": ("a.jpg", io.BytesIO(JPG), "image/jpeg")}, data={"description": "   "})
    assert r.status_code == 400
    assert status(ctx, cid) == "Assigned"


def test_overdue_flag(ctx, monkeypatch):
    cid = new_complaint(ctx)
    assign(ctx, cid, due=FUTURE)
    assert ctx["c"].get(f"/api/complaints/{cid}", headers=H(ctx["eng"])).json()["overdue"] is False
    from src import db
    with db.connect() as conn:
        conn.execute("UPDATE complaint_assignments SET due_date = ? WHERE complaint_id = ?", (PAST, cid))
    assert ctx["c"].get(f"/api/complaints/{cid}", headers=H(ctx["eng"])).json()["overdue"] is True
    repair(ctx, cid)
    assert ctx["c"].get(f"/api/complaints/{cid}", headers=H(ctx["eng"])).json()["overdue"] is False


def test_repair_history_uses_real_previous_status(ctx):
    cid = new_complaint(ctx)
    assign(ctx, cid)
    repair(ctx, cid)
    h = complaints.list_status_history(cid)
    assert ("Assigned", "In Repair") in [(x["old_status"], x["new_status"]) for x in h]
    assert ("Registered", "In Repair") not in [(x["old_status"], x["new_status"]) for x in h]
