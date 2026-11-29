"""REST API for the web app (citizen portal + BBMP staff dashboard).

Run:  uvicorn api.main:app --reload        (then open http://localhost:8000)
The React app in web/ is served from web/dist after `npm run build`; during
development run `npm run dev` in web/ (it proxies /api to this server).
"""
from __future__ import annotations

import re
import uuid
from datetime import date
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import os

from src import complaints, config, db, dedup, insights, matching, privacy, reinspect
from src.geo import haversine_m
from src.geo import media_location
from src.geotag import geotag_video

from . import auth, escalation, notify, reports, workflow


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv"}
GPS_EXT = {".gpx", ".csv"}
MAX_UPLOAD_MB = 500
FOLLOW_SCHEMA = """
CREATE TABLE IF NOT EXISTS complaint_followers (
    complaint_id TEXT NOT NULL,
    user_id      INTEGER NOT NULL,
    PRIMARY KEY (complaint_id, user_id)
);
"""


def init_all():
    auth.init_db()
    complaints.init_db()
    with db.connect() as conn:
        conn.executescript(FOLLOW_SCHEMA)
    notify.init_db()
    escalation.init_db()
    notify.register()
    dedup.init_db()
    dedup.backfill()


@asynccontextmanager
async def lifespan(_app):
    init_all()
    stops = []
    if os.getenv("ROADWATCH_BACKGROUND", "1") == "1":     # Telegram poller + escalation check every 10 min
        stops = [notify.start_poller(), escalation.start_loop()]
    yield
    for s in stops:
        s.set()


app = FastAPI(title="RoadWatch - Pothole Accountability API", version="1.0", lifespan=lifespan)


@app.exception_handler(auth.AuthError)
def auth_error(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


# ---------- auth helpers ----------
def current_user(authorization: str = Header(default=""), t: str = Query(default="")) -> dict:
    token = authorization.removeprefix("Bearer ").strip() or t
    user = auth.user_for_token(token)
    if user is None:
        raise HTTPException(401, "Please sign in")
    user["_token"] = token
    return user


def require(*roles):
    def dep(user: dict = Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "You do not have access to this page")
        return user
    return dep


citizen_only = require("citizen")
staff = require("engineer", "senior", "admin")
any_staff = require("engineer", "senior", "admin", "contractor")


def save_upload(f: UploadFile, allowed: set, prefix: str) -> str:
    ext = Path(f.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"File type {ext or '(none)'} not allowed. Use: {', '.join(sorted(allowed))}")
    dest = config.UPLOAD_DIR / f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
    size = 0
    with open(dest, "wb") as out:
        while chunk := f.file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB << 20:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File larger than {MAX_UPLOAD_MB} MB")
            out.write(chunk)
    try:
        return str(dest.relative_to(config.ROOT))
    except ValueError:
        return str(dest)


def media_url(path: str | None) -> str | None:
    return f"/api/media?path={quote(path)}" if path else None


# ---------- auth endpoints ----------
class OtpRequest(BaseModel):
    phone: str


class OtpVerify(BaseModel):
    phone: str
    otp: str
    name: str = ""


class StaffLogin(BaseModel):
    employee_id: str
    password: str


@app.post("/api/auth/otp/request")
def otp_request(body: OtpRequest):
    code = auth.send_otp(body.phone)
    return {"sent": True, "demo_otp": code}


@app.post("/api/auth/otp/verify")
def otp_verify(body: OtpVerify):
    return auth.verify_otp(body.phone, body.otp, body.name)


@app.post("/api/auth/staff/login")
def staff_login(body: StaffLogin):
    return auth.staff_login(body.employee_id, body.password)


@app.get("/api/me")
def me(user: dict = Depends(current_user)):
    return {k: v for k, v in user.items() if not k.startswith("_")}


class ProfileUpdate(BaseModel):
    name: str | None = None
    email: str | None = None
    area: str | None = None


class PhoneChange(BaseModel):
    phone: str
    otp: str = ""


@app.patch("/api/me")
def update_me(body: ProfileUpdate, user: dict = Depends(current_user)):
    return auth.update_profile(user["id"], body.name, body.email, body.area)


@app.post("/api/me/phone/request")
def phone_change_request(body: PhoneChange, user: dict = Depends(citizen_only)):
    return {"sent": True, "demo_otp": auth.request_phone_change(user["id"], body.phone)}


@app.post("/api/me/phone/verify")
def phone_change_verify(body: PhoneChange, user: dict = Depends(citizen_only)):
    return auth.confirm_phone_change(user["id"], body.phone, body.otp)


@app.post("/api/auth/logout")
def logout(user: dict = Depends(current_user)):
    auth.logout(user["_token"])
    return {"ok": True}


# ---------- media (evidence photos) ----------
@app.get("/api/media")
def media(path: str, user: dict = Depends(current_user)):
    full = (config.ROOT / path).resolve()
    if config.DATA_DIR.resolve() not in full.parents or not full.is_file():
        raise HTTPException(404, "Not found")
    if user["role"] == "citizen" and not _citizen_may_see(user, path):
        raise HTTPException(403, "Not allowed")
    return FileResponse(full)


def _citizen_may_see(user: dict, path: str) -> bool:
    with db.connect() as conn:
        ids = [r["complaint_id"] for r in conn.execute(
            "SELECT complaint_id FROM complaint_followers WHERE user_id = ?", (user["id"],))]
        for cid in ids:
            if conn.execute("SELECT 1 FROM complaint_evidence WHERE complaint_id = ? AND file_path = ?", (cid, path)).fetchone():
                return True
            if conn.execute("SELECT 1 FROM complaint_repairs WHERE complaint_id = ? AND after_photo_path = ?", (cid, path)).fetchone():
                return True
    return False


# ---------- complaints ----------
CITIZEN_STEP = {"Registered": 1, "Under Review": 1, "Duplicate": 1, "Assigned": 2, "Reopened": 2,
                "In Repair": 2, "Pending Review": 3, "Resolved": 3, "Closed": 4}


def complaint_detail(c: dict, with_history: bool = True, viewer: dict = None) -> dict:
    cid = c["complaint_id"]
    out = dict(c)
    out["step"] = CITIZEN_STEP.get(c["status"], 1)
    out["evidence"] = [{**e, "url": media_url(e["file_path"])} for e in complaints.get_evidence(cid)]
    out["repairs"] = [{**r, "after_url": media_url(r["after_photo_path"])} for r in complaints.get_repairs(cid)]
    out["links"] = matching.links_for_complaint(cid)
    with db.connect() as conn:
        a = conn.execute("SELECT a.*, u.name AS contractor_name FROM complaint_assignments a "
                         "JOIN users u ON u.id = a.contractor_id WHERE complaint_id = ?", (cid,)).fetchone()
    out["assignment"] = dict(a) if a else None
    out["overdue"] = bool(a and a["due_date"] and c["status"] in ("Assigned", "In Repair", "Reopened")
                          and a["due_date"] < date.today().isoformat())
    out["ward"] = insights.ward_for(c["latitude"], c["longitude"])
    out["estimate"] = insights.estimate_cost(None, c["severity"])
    out["escalation"] = escalation.get(cid)
    if viewer is not None and viewer["role"] != "citizen":
        out["actions"] = workflow.allowed_actions(c["status"], viewer["role"], a is not None,
                                                  bool(a and a["contractor_id"] == viewer["id"]))
    if with_history:
        out["history"] = complaints.list_status_history(cid)
    return out


@app.post("/api/complaints")
def create_complaint(photo: UploadFile = File(...), latitude: float | None = Form(None), longitude: float | None = Form(None),
                     severity: str = Form("Moderate"), location_label: str = Form(""),
                     user: dict = Depends(citizen_only)):
    if severity not in ("Minor", "Moderate", "Critical"):
        raise HTTPException(400, "Severity must be Minor, Moderate or Critical")
    is_video = Path(photo.filename or "").suffix.lower() in VIDEO_EXT
    path = save_upload(photo, IMAGE_EXT | VIDEO_EXT, "complaint")
    if latitude is None or longitude is None:
        loc = media_location(config.ROOT / path)       # GPS stamp written by the phone camera
        if loc is None:
            (config.ROOT / path).unlink(missing_ok=True)
            raise HTTPException(400, "No location found. Allow location access, tap the map, "
                                     "or type the latitude and longitude.")
        latitude, longitude = loc
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        (config.ROOT / path).unlink(missing_ok=True)
        raise HTTPException(400, "Latitude must be between -90 and 90 and longitude between -180 and 180")
    fp = dedup.fingerprint(config.ROOT / path)          # before blurring, so re-uploads of one photo match
    matches = dedup.find_matches(fp, latitude, longitude)
    if not is_video:
        privacy.anonymize_file(config.ROOT / path)
    source = "video" if is_video else "photo"
    top = matches[0] if matches else None
    if top and top["level"] == "duplicate":
        res = complaints.add_duplicate_report(top["complaint_id"], source, path, top["reason"])
    else:
        res = complaints.register_complaint(user["name"], user["phone"], latitude, longitude, severity,
                                            source, path, location_label or None)
    dedup.store_fingerprint(path, fp)
    if top and top["level"] == "possible" and not res.get("is_duplicate"):
        dedup.flag_possible(res["complaint_id"], top)
    with db.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO complaint_followers (complaint_id, user_id) VALUES (?, ?)",
                     (res["complaint_id"], user["id"]))
    matching.link_complaints()
    dup = bool(res.get("is_duplicate"))
    return {"complaint_id": res["complaint_id"], "duplicate": dup,
            "duplicate_reason": (top["reason"] if dup and top else ("within 15 m" if dup else None)),
            "possible_duplicate_of": top["complaint_id"] if (top and not dup) else None,
            "possible_reason": top["reason"] if (top and not dup) else None,
            "latitude": latitude, "longitude": longitude}


@app.post("/api/complaints/check")
def check_duplicate(photo: UploadFile = File(...), latitude: float | None = Form(None), longitude: float | None = Form(None),
                    user: dict = Depends(citizen_only)):
    """Before submitting: does this photo / place match a complaint that is already open?"""
    tmp = save_upload(photo, IMAGE_EXT | VIDEO_EXT, "check")
    try:
        fp = dedup.fingerprint(config.ROOT / tmp)
        if latitude is None or longitude is None:
            loc = media_location(config.ROOT / tmp)
            latitude, longitude = loc if loc else (None, None)
    finally:
        (config.ROOT / tmp).unlink(missing_ok=True)
    with db.connect() as conn:
        mine = {r["complaint_id"] for r in conn.execute("SELECT complaint_id FROM complaint_followers WHERE user_id = ?", (user["id"],))}
    return [{**m, "following": m["complaint_id"] in mine} for m in dedup.find_matches(fp, latitude, longitude)]


@app.get("/api/my/complaints")
def my_complaints(user: dict = Depends(citizen_only)):
    with db.connect() as conn:
        ids = [r["complaint_id"] for r in conn.execute(
            "SELECT complaint_id FROM complaint_followers WHERE user_id = ?", (user["id"],))]
    rows = [complaints.get_complaint(i) for i in ids]
    return [complaint_detail(c, with_history=False) for c in sorted(filter(None, rows), key=lambda c: c["updated_at"], reverse=True)]


@app.get("/api/complaints/{cid}")
def get_complaint(cid: str, user: dict = Depends(current_user)):
    c = complaints.get_complaint(cid)
    if c is None:
        raise HTTPException(404, "Complaint not found")
    if user["role"] == "citizen":
        with db.connect() as conn:
            if not conn.execute("SELECT 1 FROM complaint_followers WHERE complaint_id = ? AND user_id = ?",
                                (cid, user["id"])).fetchone():
                raise HTTPException(403, "Not your complaint")
    elif user["role"] == "contractor":
        a = _assignment(cid)
        if not a or a["contractor_id"] != user["id"]:
            raise HTTPException(403, "This job is not assigned to you")
    return complaint_detail(c, viewer=user)


class Feedback(BaseModel):
    fixed: bool
    reason: str = ""


@app.post("/api/complaints/{cid}/feedback")
def feedback(cid: str, body: Feedback, user: dict = Depends(citizen_only)):
    current = get_complaint(cid, user)  # access check
    if current["status"] != "Resolved":
        raise HTTPException(409, "You can confirm the repair only after it is reported as done")
    if body.fixed:
        complaints.submit_feedback(cid, user["name"], "Problem solved", body.reason)
        complaints.update_status(cid, "Closed", user["name"], "Citizen confirmed the repair.")
    else:
        complaints.submit_feedback(cid, user["name"], "Problem not solved", body.reason)
    return complaint_detail(complaints.get_complaint(cid))


@app.get("/api/complaints")
def all_complaints(status: str = "", user: dict = Depends(any_staff)):
    escalation.run_if_due()
    rows = complaints.list_complaints()
    if user["role"] == "contractor":
        with db.connect() as conn:
            mine = {r["complaint_id"] for r in conn.execute(
                "SELECT complaint_id FROM complaint_assignments WHERE contractor_id = ?", (user["id"],))}
        rows = [r for r in rows if r["complaint_id"] in mine]
    if status:
        rows = [r for r in rows if r["status"] == status]
    return [complaint_detail(r, with_history=False, viewer=user) for r in rows]


class ActionBody(BaseModel):
    action: str
    notes: str = ""


def _assignment(cid: str):
    with db.connect() as conn:
        r = conn.execute("SELECT * FROM complaint_assignments WHERE complaint_id = ?", (cid,)).fetchone()
    return dict(r) if r else None


def _check(cid: str, action: str, user: dict, notes: str = "") -> tuple:
    c = complaints.get_complaint(cid)
    if c is None:
        raise HTTPException(404, "Complaint not found")
    a = _assignment(cid)
    try:
        to = workflow.check(action, c["status"], user["role"], a is not None,
                            bool(a and a["contractor_id"] == user["id"]), notes)
    except workflow.WorkflowError as e:
        msg = str(e)
        code = 409 if msg.startswith("Cannot") else 403 if ("not allowed" in msg or "not assigned" in msg) else 400
        raise HTTPException(code, msg)
    return c, to


ACTION_NOTES = {"review": "Marked under review", "duplicate": "Marked as duplicate", "reject": "Rejected",
                "start": "Repair work started", "verify": "Repair verified by BBMP – complaint closed",
                "reopen": "Reopened by BBMP", "restore": "Not a duplicate – restored"}


@app.post("/api/complaints/{cid}/not-duplicate")
def dismiss_duplicate_flag(cid: str, user: dict = Depends(staff)):
    if complaints.get_complaint(cid) is None:
        raise HTTPException(404, "Complaint not found")
    dedup.clear_flag(cid)
    st = complaints.get_complaint(cid)["status"]
    with db.connect() as conn:
        complaints._write_status_history(conn, cid, st, st, user["employee_id"], "Checked by staff: not a duplicate.")
    return complaint_detail(complaints.get_complaint(cid), viewer=user)


@app.post("/api/complaints/{cid}/action")
def complaint_action(cid: str, body: ActionBody, user: dict = Depends(any_staff)):
    if body.action in workflow.SPECIAL:
        raise HTTPException(400, f"Use the {body.action} form for this step")
    c, to = _check(cid, body.action, user, body.notes)
    target = None
    if body.action == "duplicate":
        m = re.search(r"CMP-\d{4}-\d+", (body.notes or "") + " " + (c.get("possible_duplicate_of") or ""))
        target = complaints.get_complaint(m.group(0)) if m else None
        if target and target["complaint_id"] == cid:
            raise HTTPException(400, "A complaint cannot be a duplicate of itself")
        if m and target is None:
            raise HTTPException(400, f"Complaint {m.group(0)} not found")
    note = ACTION_NOTES[body.action] + (f": {body.notes.strip()}" if body.notes.strip() else "")
    if target and target["complaint_id"] not in (body.notes or ""):
        note += f": {target['complaint_id']}"
    complaints.update_status(cid, to, user["employee_id"], note)
    if target:   # the reporters now follow the original complaint, which counts their report
        with db.connect() as conn:
            conn.execute("INSERT OR IGNORE INTO complaint_followers (complaint_id, user_id) "
                         "SELECT ?, user_id FROM complaint_followers WHERE complaint_id = ?", (target["complaint_id"], cid))
            conn.execute("UPDATE complaints SET duplicate_count = duplicate_count + 1 + ?, updated_at = ? WHERE complaint_id = ?",
                         (c["duplicate_count"] or 0, db.now(), target["complaint_id"]))
            complaints._write_status_history(conn, target["complaint_id"], target["status"], target["status"], user["employee_id"],
                                             f"{cid} merged into this complaint as a duplicate.")
    if body.action in ("duplicate", "restore"):
        dedup.clear_flag(cid)
    if body.action == "reopen":
        with db.connect() as conn:
            conn.execute("UPDATE complaints SET reopened_count = reopened_count + 1 WHERE complaint_id = ?", (cid,))
    return complaint_detail(complaints.get_complaint(cid), viewer=user)


class Assign(BaseModel):
    contractor_id: int
    due_date: str = ""


@app.post("/api/complaints/{cid}/assign")
def assign(cid: str, body: Assign, user: dict = Depends(staff)):
    current = complaints.get_complaint(cid)
    if current is None:
        raise HTTPException(404, "Complaint not found")
    action = "reassign" if current["status"] in ("Assigned", "In Repair") else "assign"
    _check(cid, action, user)
    c = auth.get_user(body.contractor_id)
    if not c or c["role"] != "contractor" or not c["active"]:
        raise HTTPException(400, "Choose a contractor")
    due = (body.due_date or "").strip() or escalation.default_due(current["severity"])
    if due:
        try:
            if date.fromisoformat(due) < date.today():
                raise HTTPException(400, "Due date cannot be in the past")
        except ValueError:
            raise HTTPException(400, "Due date must be a date (YYYY-MM-DD)")
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO complaint_assignments (complaint_id, contractor_id, assigned_by, due_date, assigned_at) "
                     "VALUES (?, ?, ?, ?, ?)", (cid, body.contractor_id, user["id"], due or None, db.now()))
    verb = "Reassigned" if action == "reassign" else "Assigned"
    complaints.update_status(cid, "Assigned", user["employee_id"], f"{verb} to {c['name']}" + (f", due {due}" if due else ""))
    return complaint_detail(complaints.get_complaint(cid), viewer=user)


@app.post("/api/complaints/{cid}/repair")
def report_repair(cid: str, after_photo: UploadFile = File(...), description: str = Form(...),
                  user: dict = Depends(any_staff)):
    if not description.strip():
        raise HTTPException(400, "Describe what was done")
    _check(cid, "repair", user)
    ev = complaints.get_evidence(cid)
    after = save_upload(after_photo, IMAGE_EXT, f"repair_{cid}")
    privacy.anonymize_file(config.ROOT / after)
    complaints.add_repair(cid, user["employee_id"], ev[0]["file_path"] if ev else "", after, description.strip())
    complaints.update_status(cid, "Resolved", user["employee_id"],
                             "Repair reported. Waiting for citizen confirmation and BBMP verification.")
    return complaint_detail(complaints.get_complaint(cid), viewer=user)


@app.get("/api/staff")
def staff_list(role: str = "", user: dict = Depends(staff)):
    return auth.list_staff(role or None)


# ---------- videos & AI detections ----------
def _process(path: str, name: str, gps: str | None, offset: float):
    vid = None
    try:
        from src.pipeline import process_video
        vid = process_video(config.ROOT / path, name, send_telegram=config.telegram_configured())
        geotag_video(vid, config.ROOT / gps if gps else None, offset)
        matching.link_complaints()
    except Exception as e:  # recorded on the video row by process_video; log for the console too
        print(f"Video processing failed for {name}: {e}")


@app.post("/api/videos")
def upload_video(bg: BackgroundTasks, video: UploadFile = File(...), gps: UploadFile | None = File(None),
                 gps_offset_s: float = Form(0.0), user: dict = Depends(staff)):
    vpath = save_upload(video, VIDEO_EXT, "survey")
    gpath = save_upload(gps, GPS_EXT, "gps") if gps is not None and gps.filename else None
    bg.add_task(_process, vpath, video.filename, gpath, gps_offset_s)
    return {"queued": True, "filename": video.filename}


@app.get("/api/videos")
def videos(user: dict = Depends(staff)):
    return [dict(v) for v in db.list_videos()]


def pothole_out(p) -> dict:
    p = dict(p)
    p["image_url"] = media_url(p.get("image_path"))
    p["crop_url"] = media_url(p.get("crop_path"))
    p["citizen_reports"] = matching.public_urgency(p["id"])
    with db.connect() as conn:
        r = conn.execute("SELECT status FROM reinspections WHERE pothole_id = ? ORDER BY id DESC LIMIT 1",
                         (p["id"],)).fetchone()
    p["repair_status"] = r["status"] if r else None
    p["ward"] = insights.ward_for(p["latitude"], p["longitude"])
    p["estimate"] = insights.estimate_cost(p.get("area_m2"), p["severity"])
    return p


@app.get("/api/potholes")
def potholes(video_id: int | None = None, review: str = "", user: dict = Depends(staff)):
    rows = [pothole_out(p) for p in db.list_potholes(video_id)]
    if review:
        rows = [p for p in rows if (p["review_status"] or "Pending") == review]
    return rows


class Review(BaseModel):
    status: str
    note: str = ""


@app.patch("/api/potholes/{pid}/review")
def review(pid: str, body: Review, user: dict = Depends(staff)):
    if body.status not in ("Pending", "Approved", "Rejected"):
        raise HTTPException(400, "Status must be Pending, Approved or Rejected")
    if db.get_pothole(pid) is None:
        raise HTTPException(404, "Pothole not found")
    db.update_pothole(pid, review_status=body.status, review_note=body.note, reviewed_at=db.now())
    return pothole_out(db.get_pothole(pid))


# ---------- re-inspection ----------
class Reinspect(BaseModel):
    before_video_id: int
    after_video_id: int


@app.post("/api/reinspect")
def run_reinspect(body: Reinspect, user: dict = Depends(staff)):
    try:
        res = reinspect.reinspect(body.before_video_id, body.after_video_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"summary": reinspect.summary(res), "results": _reinspection_rows(body.before_video_id, body.after_video_id)}


def _reinspection_rows(before=None, after=None, failed_only=False, limit=200):
    sql = ("SELECT r.*, b.image_path AS before_image, b.crop_path AS before_crop, a.crop_path AS after_crop, "
           "b.severity, b.latitude, b.longitude FROM reinspections r JOIN potholes b ON b.id = r.pothole_id "
           "LEFT JOIN potholes a ON a.id = r.matched_pothole_id WHERE 1=1")
    args = []
    if before is not None:
        sql += " AND r.before_video_id = ? AND r.after_video_id = ?"
        args += [before, after]
    if failed_only:
        sql += " AND r.status IN ('Not repaired', 'Patched badly')"
    sql += " ORDER BY r.id DESC LIMIT ?"
    args.append(limit)
    with db.connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, args)]
    for r in rows:
        r["before_url"] = media_url(r["before_crop"])
        r["after_url"] = media_url(r["after_crop"])
    return rows


@app.get("/api/reinspections")
def reinspections(failed_only: bool = False, user: dict = Depends(staff)):
    return _reinspection_rows(failed_only=failed_only)


# ---------- dashboard ----------
@app.get("/api/dashboard")
def dashboard(user: dict = Depends(staff)):
    escalation.run_if_due()
    with db.connect() as conn:  # potholes seen again in a re-inspection drive are the same physical pothole
        resighted = {r["matched_pothole_id"] for r in conn.execute(
            "SELECT matched_pothole_id FROM reinspections WHERE matched_pothole_id IS NOT NULL")}
    ps = [pothole_out(p) for p in db.list_potholes() if p["id"] not in resighted]
    open_ps = [p for p in ps if p["review_status"] != "Rejected" and p["repair_status"] != "Repaired"]
    cs = complaints.list_complaints()
    prio = lambda p: (p["priority"] or "P9", -(p["score"] or 0), -p["citizen_reports"])
    return {
        "kpis": {
            "open_potholes": len(open_ps),
            "p1_urgent": sum(1 for p in open_ps if (p["priority"] or "").startswith("P1")),
            "verified_repaired": sum(1 for p in ps if p["repair_status"] == "Repaired"),
            "failed_repairs": sum(1 for p in ps if p["repair_status"] in ("Not repaired", "Patched badly")),
            "open_complaints": sum(1 for c in cs if c["status"] not in ("Resolved", "Closed")),
            "reopened": sum(1 for c in cs if c["status"] == "Reopened" or (c["reopened_count"] or 0) > 0),
            "pending_review": sum(1 for p in ps if (p["review_status"] or "Pending") == "Pending"),
            "budget": sum(d["cost"] for d in insights.open_defects()),
            "escalated": sum(1 for c in cs if escalation.get(c["complaint_id"])),
        },
        "map": {
            "potholes": [{k: p[k] for k in ("id", "latitude", "longitude", "severity", "priority", "authority", "repair_status")}
                         for p in open_ps if p["latitude"] is not None],
            "complaints": [{k: c[k] for k in ("complaint_id", "latitude", "longitude", "status", "severity")}
                           for c in cs if c["latitude"] is not None and c["status"] not in ("Closed",)],
        },
        "queue": sorted(open_ps, key=prio)[:8],
        "failed_repairs": _reinspection_rows(failed_only=True, limit=3),
    }


# ---------- notifications (citizens and staff) ----------
@app.get("/api/me/notifications")
def my_notifications(user: dict = Depends(current_user)):
    return notify.list_for(user["id"])


@app.post("/api/me/notifications/read")
def read_notifications(user: dict = Depends(current_user)):
    notify.mark_read(user["id"])
    return {"ok": True}


@app.get("/api/me/telegram")
def telegram_status(user: dict = Depends(current_user)):
    return notify.link_status(user["id"])


@app.delete("/api/me/telegram")
def telegram_unlink(user: dict = Depends(current_user)):
    notify.unlink(user["id"])
    return notify.link_status(user["id"])


# ---------- "me too" on nearby reports ----------
@app.get("/api/nearby")
def nearby(lat: float, lon: float, radius_m: float = 300, user: dict = Depends(citizen_only)):
    radius_m = max(10.0, min(radius_m, 2000.0))
    with db.connect() as conn:
        mine = {r["complaint_id"] for r in conn.execute("SELECT complaint_id FROM complaint_followers WHERE user_id = ?", (user["id"],))}
    out = []
    for c in complaints.list_complaints():
        if c["status"] in ("Closed", "Duplicate") or c["latitude"] is None:
            continue
        d = haversine_m(lat, lon, c["latitude"], c["longitude"])
        if d <= radius_m:
            out.append({"kind": "complaint", "id": c["complaint_id"], "severity": c["severity"], "status": c["status"],
                        "lat": c["latitude"], "lon": c["longitude"], "distance_m": round(d),
                        "reports": 1 + (c["duplicate_count"] or 0), "following": c["complaint_id"] in mine,
                        "label": c["location_label"]})
    for p in insights.open_defects():
        if p["kind"] != "ai":
            continue
        d = haversine_m(lat, lon, p["lat"], p["lon"])
        if d <= radius_m:
            out.append({"kind": "ai", "id": p["id"], "severity": p["severity"], "status": "Detected by survey",
                        "lat": p["lat"], "lon": p["lon"], "distance_m": round(d), "reports": 0, "following": False})
    return sorted(out, key=lambda x: x["distance_m"])


@app.post("/api/complaints/{cid}/metoo")
def me_too(cid: str, user: dict = Depends(citizen_only)):
    c = complaints.get_complaint(cid)
    if c is None:
        raise HTTPException(404, "Complaint not found")
    if c["status"] in ("Closed", "Duplicate"):
        raise HTTPException(409, "This complaint is already closed")
    with db.connect() as conn:
        if conn.execute("SELECT 1 FROM complaint_followers WHERE complaint_id = ? AND user_id = ?", (cid, user["id"])).fetchone():
            raise HTTPException(409, "You already follow this complaint")
        conn.execute("INSERT INTO complaint_followers (complaint_id, user_id) VALUES (?, ?)", (cid, user["id"]))
        conn.execute("UPDATE complaints SET duplicate_count = duplicate_count + 1, updated_at = ? WHERE complaint_id = ?",
                     (db.now(), cid))
        complaints._write_status_history(conn, cid, c["status"], c["status"], "citizen",
                                         "Another citizen reported the same pothole (me too).")
    return complaint_detail(complaints.get_complaint(cid))


# ---------- public transparency page (no login, no personal data) ----------
@app.get("/api/public/summary")
def public_summary():
    defects = insights.open_defects()
    wards = insights.ward_scorecard()
    rd = [w["avg_repair_days"] for w in wards if w["avg_repair_days"] is not None]
    allc = complaints.list_complaints()
    return {
        "generated_at": db.now(),
        "totals": {"open": len(defects), "critical_open": sum(1 for d in defects if d["severity"] == "Critical"),
                   "closed": sum(1 for c in allc if c["status"] == "Closed"),
                   "reopened": sum(1 for c in allc if (c["reopened_count"] or 0) > 0),
                   "avg_repair_days": round(sum(rd) / len(rd), 1) if rd else None,
                   "budget": sum(d["cost"] for d in defects), "sla": insights.sla_compliance()},
        "wards": wards,
        "contractors": insights.contractor_scorecard(),
        "points": [{"lat": round(d["lat"], 4), "lon": round(d["lon"], 4), "severity": d["severity"],
                    "ward": d["ward"], "source": "AI survey" if d["kind"] == "ai" else "Citizen"} for d in defects],
        "heat": insights.heat_cells(defects),
        "ward_areas": insights.ward_polygons(),
    }


# ---------- analytics + ward report (staff) ----------
@app.get("/api/analytics")
def analytics(weeks: int = 12, user: dict = Depends(staff)):
    weeks = max(4, min(weeks, 52))
    return {"weeks": insights.weekly_series(weeks), "wards": insights.ward_scorecard(),
            "contractors": insights.contractor_scorecard(), "sla": insights.sla_compliance(),
            "severity_open": {s: sum(1 for d in insights.open_defects() if d["severity"] == s) for s in ("Minor", "Moderate", "Critical")}}


@app.get("/api/wards")
def wards(user: dict = Depends(staff)):
    return insights.ward_names() + ["Unmapped"]


@app.get("/api/reports/ward.pdf")
def ward_pdf(ward: str, month: str = "", user: dict = Depends(staff)):
    if ward not in insights.ward_names() + ["Unmapped"]:
        raise HTTPException(404, "Unknown ward")
    if month:
        try:
            date.fromisoformat(month + "-01")
        except ValueError:
            raise HTTPException(400, "Month must look like 2026-11")
    pdf = reports.ward_report_pdf(ward, month or None)
    name = f"ward-report-{ward.replace(' ', '-')}-{month or date.today().strftime('%Y-%m')}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- web app ----------
WEB_DIST = config.ROOT / "web" / "dist"
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        f = WEB_DIST / full_path
        if full_path and f.is_file() and WEB_DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(WEB_DIST / "index.html")
