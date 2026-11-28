"""Deadlines and automatic escalation.

Rules (numbers in src/config.py):
  * A complaint that is new / under review / reopened must be assigned within SLA_ASSIGN_DAYS.
  * An assigned job must be repaired by its due date (default due date = SLA_REPAIR_DAYS[severity]).
  * Breaking either rule escalates the complaint to level 1 -> Senior Officer.
  * Still not fixed ESCALATE_LEVEL2_DAYS after that -> level 2 -> Admin (commissioner).
  * When the complaint is repaired / closed / marked duplicate, the escalation is cleared.
Each new level writes a timeline entry and alerts the officers of that level.
`run()` is called every few minutes by the server and whenever staff open the dashboard.
"""
from __future__ import annotations

import threading
import time
from datetime import date, datetime, timedelta

from src import complaints, config, db

from . import notify

SCHEMA = """
CREATE TABLE IF NOT EXISTS complaint_escalations (
    complaint_id TEXT PRIMARY KEY,
    level        INTEGER NOT NULL,
    reason       TEXT NOT NULL,
    escalated_at TEXT NOT NULL,
    cleared_at   TEXT
);
"""
LEVEL_ROLE = {1: "senior", 2: "admin"}
LEVEL_NAME = {1: "Senior Officer", 2: "Admin"}
WAITING_ASSIGN = ("Registered", "Under Review", "Reopened")
WAITING_REPAIR = ("Assigned", "In Repair")
DONE = ("Resolved", "Closed", "Duplicate")


def init_db():
    with db.connect() as conn:
        conn.executescript(SCHEMA)


def default_due(severity: str, start: date = None) -> str:
    return ((start or date.today()) + timedelta(days=config.SLA_REPAIR_DAYS.get(severity, 7))).isoformat()


def _last_change(cid: str, statuses) -> str | None:
    with db.connect() as conn:
        rows = conn.execute("SELECT new_status, changed_at FROM complaint_status_history WHERE complaint_id = ? "
                            "AND old_status IS NOT new_status ORDER BY id", (cid,)).fetchall()
    when = None
    for r in rows:
        if r["new_status"] in statuses:
            when = r["changed_at"]
    return when


def breach(c: dict, assignment: dict | None, today: date = None) -> tuple:
    """(days_late, reason) if the complaint broke a deadline, else (0, None)."""
    today = today or date.today()
    if c["status"] in WAITING_ASSIGN:
        since = _last_change(c["complaint_id"], (c["status"],)) or c["created_at"]
        limit = datetime.fromisoformat(since).date() + timedelta(days=config.SLA_ASSIGN_DAYS)
        if today > limit:
            return (today - limit).days, f"Not assigned within {config.SLA_ASSIGN_DAYS} days"
    if c["status"] in WAITING_REPAIR and assignment and assignment.get("due_date"):
        due = date.fromisoformat(assignment["due_date"])
        if today > due:
            return (today - due).days, f"Repair overdue by {(today - due).days} day(s) (due {due.isoformat()})"
    return 0, None


def run(today: date = None) -> dict:
    """Check every open complaint once. Returns counts of what changed."""
    init_db()
    today = today or date.today()
    changed = {"escalated": 0, "cleared": 0}
    with db.connect() as conn:
        assigns = {r["complaint_id"]: dict(r) for r in conn.execute("SELECT * FROM complaint_assignments")}
        current = {r["complaint_id"]: dict(r) for r in conn.execute("SELECT * FROM complaint_escalations WHERE cleared_at IS NULL")}
    for c in complaints.list_complaints():
        cid = c["complaint_id"]
        esc = current.get(cid)
        if c["status"] in DONE:
            if esc:
                with db.connect() as conn:
                    conn.execute("UPDATE complaint_escalations SET cleared_at = ? WHERE complaint_id = ?", (db.now(), cid))
                changed["cleared"] += 1
            continue
        late, reason = breach(c, assigns.get(cid), today)
        if not reason:
            if esc:  # e.g. it was assigned in time after all, or got a new due date
                with db.connect() as conn:
                    conn.execute("UPDATE complaint_escalations SET cleared_at = ? WHERE complaint_id = ?", (db.now(), cid))
                changed["cleared"] += 1
            continue
        level = 1
        if esc and (today - datetime.fromisoformat(esc["escalated_at"]).date()).days >= config.ESCALATE_LEVEL2_DAYS:
            level = 2
        if esc and esc["level"] >= level:
            continue
        with db.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO complaint_escalations (complaint_id, level, reason, escalated_at, cleared_at) "
                         "VALUES (?, ?, ?, ?, NULL)", (cid, level, reason, db.now()))
            complaints._write_status_history(conn, cid, c["status"], c["status"], "auto-escalation",
                                             f"Escalated to {LEVEL_NAME[level]}: {reason}")
            officers = [r["id"] for r in conn.execute("SELECT id FROM users WHERE role = ? AND active = 1", (LEVEL_ROLE[level],))]
        for uid in officers:
            notify.notify_user(uid, f"Escalated to you: complaint {cid} – {reason}", cid)
        changed["escalated"] += 1
    return changed


def get(cid: str) -> dict | None:
    init_db()
    with db.connect() as conn:
        r = conn.execute("SELECT * FROM complaint_escalations WHERE complaint_id = ? AND cleared_at IS NULL", (cid,)).fetchone()
    if not r:
        return None
    return {**dict(r), "to": LEVEL_NAME[r["level"]]}


_last_run = {"t": 0.0}


def run_if_due(min_interval_s: int = 60):
    if time.time() - _last_run["t"] >= min_interval_s:
        _last_run["t"] = time.time()
        try:
            run()
        except Exception as e:
            print(f"escalation check failed: {e}")


def start_loop(every_s: int = 600) -> threading.Event:
    stop = threading.Event()

    def loop():
        while not stop.wait(every_s):
            run_if_due(0)
    threading.Thread(target=loop, daemon=True, name="escalation").start()
    return stop
