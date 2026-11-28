"""Complaint workflow: which step can happen next, and who may do it.

    Registered / Under Review / Reopened --assign--> Assigned --start--> In Repair
    Assigned / In Repair --repair (after-photo)--> Resolved
    Resolved --verify--> Closed            Resolved / Closed --reopen--> Reopened
    Registered / Under Review --duplicate--> Duplicate --restore--> Registered
    Registered / Under Review / Reopened --reject (reason)--> Closed
    citizen on Resolved: "fixed" -> Closed, "not fixed" -> Reopened

The server enforces these rules, and the web page only shows the actions this
module allows, so a stale screen can never move a complaint backwards.
"""
from __future__ import annotations

# action -> (statuses it can start from, resulting status, who may do it, reason required)
ACTIONS = {
    "review":    ({"Registered", "Reopened"}, "Under Review", {"engineer", "senior", "admin"}, False),
    "assign":    ({"Registered", "Under Review", "Reopened"}, "Assigned", {"engineer", "senior", "admin"}, False),
    "reassign":  ({"Assigned", "In Repair"}, "Assigned", {"engineer", "senior", "admin"}, False),
    "duplicate": ({"Registered", "Under Review"}, "Duplicate", {"engineer", "senior", "admin"}, False),
    "reject":    ({"Registered", "Under Review", "Reopened"}, "Closed", {"engineer", "senior", "admin"}, True),
    "start":     ({"Assigned", "Reopened"}, "In Repair", {"contractor", "engineer", "senior", "admin"}, False),
    "repair":    ({"Assigned", "In Repair", "Reopened"}, "Resolved", {"contractor", "engineer", "senior", "admin"}, False),
    "verify":    ({"Resolved"}, "Closed", {"engineer", "senior", "admin"}, False),
    "reopen":    ({"Resolved", "Closed"}, "Reopened", {"engineer", "senior", "admin"}, True),
    "restore":   ({"Duplicate"}, "Registered", {"engineer", "senior", "admin"}, False),
}

# actions done through their own endpoint (they need extra data: contractor / photo)
SPECIAL = {"assign", "reassign", "repair"}

STATUS_ORDER = ["Registered", "Under Review", "Reopened", "Assigned", "In Repair", "Resolved", "Closed", "Duplicate"]


class WorkflowError(Exception):
    pass


def allowed_actions(status: str, role: str, has_assignment: bool, is_my_job: bool) -> list:
    out = []
    for name, (frm, _, roles, _) in ACTIONS.items():
        if status not in frm or role not in roles:
            continue
        if name in ("start", "repair"):
            if not has_assignment:
                continue                      # someone must be assigned first
            if role == "contractor" and not is_my_job:
                continue
        if name == "start" and status == "Reopened" and role != "contractor":
            continue                          # staff reassigns a reopened job instead
        out.append(name)
    return out


def check(action: str, status: str, role: str, has_assignment: bool, is_my_job: bool, notes: str = "") -> str:
    """Return the new status, or raise WorkflowError with a readable message."""
    if action not in ACTIONS:
        raise WorkflowError(f"Unknown action '{action}'")
    frm, to, roles, needs_reason = ACTIONS[action]
    if role not in roles:
        raise WorkflowError("You are not allowed to do this")
    if action in ("start", "repair") and not has_assignment:
        raise WorkflowError("Assign a contractor first")
    if action not in allowed_actions(status, role, has_assignment, is_my_job):
        if status not in frm:
            raise WorkflowError(f"Cannot {action} a complaint that is '{status}'")
        raise WorkflowError("This job is not assigned to you")
    if needs_reason and not (notes or "").strip():
        raise WorkflowError("Please give a reason")
    return to
