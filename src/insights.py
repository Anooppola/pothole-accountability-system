"""Shared numbers for the dashboard, transparency page, analytics and ward reports:
repair cost estimates, wards, the Road Health Index and contractor scorecards.

Road Health Index (RHI), per ward
---------------------------------
    weighted defects = sum over OPEN defects of severity weight (Minor 1, Moderate 2, Critical 3)
                       (AI-detected potholes + citizen complaints not already linked to one)
    surveyed km      = length of road covered by survey videos inside the ward
                       (union of 50 m grid cells the GPS tracks passed through x 0.05 km)
    density          = weighted defects / surveyed km
    RHI              = 100 * exp(-density / 10)               -> 100 = no defects, falls towards 0
    grade            = A (>=80) B (>=60) C (>=40) D (>=20) E (<20)
A ward with no survey video has no RHI (only citizen reports, no km to divide by).
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from functools import lru_cache

from . import complaints, config, db
from .geo import haversine_m, point_in_polygon

SEV_WEIGHT = {"Minor": 1, "Moderate": 2, "Critical": 3}
RHI_SCALE = 10.0          # weighted defects per km at which the index falls to ~37
CELL_DEG = 0.00045          # ~50 m grid for surveyed length
HEAT_CELL_DEG = 0.002       # ~220 m grid for the heat-map
OPEN_COMPLAINT = ("Registered", "Under Review", "Reopened", "Assigned", "In Repair", "Resolved")


# ---------- repair cost ----------
@lru_cache(maxsize=2)
def _rates(path: str = None) -> dict:
    return json.loads((config.ROOT / "config" / "repair_rates.json").read_text() if path is None else open(path).read())


def estimate_cost(area_m2: float | None, severity: str) -> dict:
    r = _rates()
    sev = severity if severity in r["rate_per_m2"] else "Moderate"
    measured = area_m2 is not None and area_m2 > 0
    area = area_m2 if measured else r["default_area_m2"][sev]
    cost = max(r["min_charge"], area * r["rate_per_m2"][sev]) * (1 + r["overhead_pct"] / 100)
    return {"cost": round(cost / 10) * 10, "area_m2": round(area, 2),
            "area_source": "measured" if measured else "typical", "currency": r["currency"]}


# ---------- wards ----------
@lru_cache(maxsize=2)
def _wards() -> list:
    return json.loads((config.ROOT / "config" / "wards.json").read_text())["wards"]


def ward_for(lat, lon) -> str:
    if lat is None or lon is None:
        return "Unmapped"
    for w in _wards():
        if point_in_polygon(lat, lon, w["polygon"]):
            return w["name"]
    return "Unmapped"


def ward_names() -> list:
    return [w["name"] for w in _wards()]


def ward_polygons() -> list:
    return _wards()


# ---------- open defects ----------
def _resighted() -> set:
    with db.connect() as conn:
        return {r[0] for r in conn.execute("SELECT matched_pothole_id FROM reinspections WHERE matched_pothole_id IS NOT NULL")}


def _repaired_by_reinspection() -> set:
    with db.connect() as conn:
        rows = conn.execute("SELECT pothole_id, status FROM reinspections ORDER BY id").fetchall()
    last = {}
    for r in rows:
        last[r["pothole_id"]] = r["status"]
    return {k for k, v in last.items() if v == "Repaired"}


def open_defects() -> list:
    """Every open problem on the road, one row each, with ward and estimated cost."""
    db.init_db()
    complaints.init_db()
    out = []
    skip = _resighted() | _repaired_by_reinspection()
    kept = []          # AI detections from repeated drives of the same road = one physical pothole
    for p in sorted(db.list_potholes(), key=lambda p: p["created_at"], reverse=True):
        if p["review_status"] == "Rejected" or p["id"] in skip or p["latitude"] is None:
            continue
        if any(haversine_m(p["latitude"], p["longitude"], k[0], k[1]) <= config.REINSPECT_MATCH_M for k in kept):
            continue
        kept.append((p["latitude"], p["longitude"]))
        c = estimate_cost(p["area_m2"], p["severity"])
        out.append({"kind": "ai", "id": p["id"], "lat": p["latitude"], "lon": p["longitude"],
                    "severity": p["severity"], "ward": ward_for(p["latitude"], p["longitude"]),
                    "area_m2": p["area_m2"], "cost": c["cost"], "created_at": p["created_at"], "priority": p["priority"]})
    with db.connect() as conn:
        linked = {r[0] for r in conn.execute("SELECT complaint_id FROM complaint_pothole_links")}
    for c in complaints.list_complaints():
        if c["status"] not in OPEN_COMPLAINT or c["complaint_id"] in linked or c["latitude"] is None:
            continue
        est = estimate_cost(None, c["severity"])
        out.append({"kind": "complaint", "id": c["complaint_id"], "lat": c["latitude"], "lon": c["longitude"],
                    "severity": c["severity"], "ward": ward_for(c["latitude"], c["longitude"]),
                    "area_m2": None, "cost": est["cost"], "created_at": c["created_at"], "priority": None})
    return out


# ---------- surveyed length ----------
def surveyed_km_by_ward() -> dict:
    with db.connect() as conn:
        pts = conn.execute("SELECT video_id, t_s, latitude, longitude FROM video_gps ORDER BY video_id, t_s").fetchall()
    cells = {}
    prev = None
    for p in pts:
        if prev is not None and prev["video_id"] == p["video_id"]:
            d = haversine_m(prev["latitude"], prev["longitude"], p["latitude"], p["longitude"])
            steps = max(1, int(d // 25))                      # sample the segment every <= 25 m
            for i in range(steps + 1):
                f = i / steps
                la = prev["latitude"] + f * (p["latitude"] - prev["latitude"])
                lo = prev["longitude"] + f * (p["longitude"] - prev["longitude"])
                key = (round(la / CELL_DEG), round(lo / CELL_DEG))
                cells.setdefault(key, (la, lo))
        prev = p
    km = {}
    for la, lo in cells.values():
        w = ward_for(la, lo)
        km[w] = km.get(w, 0.0) + CELL_DEG * 111.0             # one ~50 m cell of road
    return {k: round(v, 3) for k, v in km.items()}


def rhi(weighted: float, km: float) -> dict:
    if not km:
        return {"rhi": None, "grade": None}
    score = 100 * math.exp(-(weighted / km) / RHI_SCALE)
    grade = "A" if score >= 80 else "B" if score >= 60 else "C" if score >= 40 else "D" if score >= 20 else "E"
    return {"rhi": round(score, 1), "grade": grade}


# ---------- repair timing ----------
def _history_all() -> dict:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM complaint_status_history ORDER BY id").fetchall()
    h = {}
    for r in rows:
        h.setdefault(r["complaint_id"], []).append(dict(r))
    return h


def _days(a: str, b: str) -> float:
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 86400


def repair_days(c: dict, hist: list) -> float | None:
    """Days from complaint to the first reported repair."""
    for h in hist:
        if h["new_status"] == "Resolved":
            return round(_days(c["created_at"], h["changed_at"]), 2)
    return None


# ---------- ward scorecard ----------
def ward_scorecard() -> list:
    defects = open_defects()
    km = surveyed_km_by_ward()
    hist = _history_all()
    allc = complaints.list_complaints()
    names = ward_names() + ["Unmapped"]
    rows = []
    for w in names:
        d = [x for x in defects if x["ward"] == w]
        cs = [c for c in allc if ward_for(c["latitude"], c["longitude"]) == w]
        rd = [v for v in (repair_days(c, hist.get(c["complaint_id"], [])) for c in cs) if v is not None]
        weighted = sum(SEV_WEIGHT.get(x["severity"], 2) for x in d)
        row = {"ward": w, "open": len(d), "critical_open": sum(1 for x in d if x["severity"] == "Critical"),
               "complaints_total": len(cs), "closed": sum(1 for c in cs if c["status"] == "Closed"),
               "reopened": sum(1 for c in cs if (c["reopened_count"] or 0) > 0),
               "avg_repair_days": round(sum(rd) / len(rd), 1) if rd else None,
               "surveyed_km": km.get(w, 0.0), "weighted_defects": weighted,
               "budget": sum(x["cost"] for x in d), **rhi(weighted, km.get(w, 0.0))}
        if w != "Unmapped" or row["open"] or row["complaints_total"]:
            rows.append(row)
    return rows


# ---------- contractor scorecard ----------
def contractor_scorecard() -> list:
    with db.connect() as conn:
        users = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, employee_id FROM users WHERE role = 'contractor'")}
        assigns = [dict(r) for r in conn.execute("SELECT * FROM complaint_assignments")]
    hist = _history_all()
    today = date.today().isoformat()
    out = []
    for uid, u in users.items():
        mine = [a for a in assigns if a["contractor_id"] == uid]
        passed = failed = pending = overdue = 0
        days = []
        for a in mine:
            c = complaints.get_complaint(a["complaint_id"])
            if not c:
                continue
            h = hist.get(c["complaint_id"], [])
            resolved = [x for x in h if x["new_status"] == "Resolved" and x["changed_at"] >= a["assigned_at"]]
            if resolved:
                days.append(_days(a["assigned_at"], resolved[0]["changed_at"]))
            if c["status"] == "Closed" and resolved and not (c["reopened_count"] or 0):
                passed += 1
            elif (c["reopened_count"] or 0) > 0 and resolved:
                failed += 1
            elif c["status"] == "Resolved":
                pending += 1
            if a["due_date"] and a["due_date"] < today and c["status"] in ("Assigned", "In Repair", "Reopened"):
                overdue += 1
        judged = passed + failed
        out.append({"contractor": u["name"], "employee_id": u["employee_id"], "jobs": len(mine),
                    "passed": passed, "failed": failed, "awaiting_check": pending, "overdue": overdue,
                    "pass_rate": round(100 * passed / judged, 1) if judged else None,
                    "avg_days_to_repair": round(sum(days) / len(days), 1) if days else None})
    return sorted(out, key=lambda r: (-(r["pass_rate"] or -1), r["contractor"]))


def heat_cells(defects: list = None) -> list:
    """Severity-weighted defect counts on a ~220 m grid (for the heat-map)."""
    defects = open_defects() if defects is None else defects
    cells = {}
    for d in defects:
        key = (round(d["lat"] / HEAT_CELL_DEG), round(d["lon"] / HEAT_CELL_DEG))
        c = cells.setdefault(key, {"lat": key[0] * HEAT_CELL_DEG, "lon": key[1] * HEAT_CELL_DEG, "weight": 0, "count": 0})
        c["weight"] += SEV_WEIGHT.get(d["severity"], 2)
        c["count"] += 1
    return sorted(cells.values(), key=lambda c: -c["weight"])


# ---------- analytics over time ----------
def weekly_series(weeks: int = 12, today: date = None) -> list:
    """Per ISO week (Monday start): complaints created, closed, reopened, repairs reported, open backlog at week end."""
    from datetime import timedelta
    today = today or date.today()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    allc = complaints.list_complaints()
    hist = _history_all()
    out = []
    for i in range(weeks):
        a = start + timedelta(weeks=i)
        b = a + timedelta(weeks=1)
        A, B = a.isoformat(), b.isoformat()
        ev = [h for hs in hist.values() for h in hs if A <= h["changed_at"][:10] < B and h["old_status"] != h["new_status"]]
        created = sum(1 for c in allc if A <= c["created_at"][:10] < B)
        backlog = 0
        for c in allc:
            if c["created_at"][:10] >= B:
                continue
            status = None
            for h in hist.get(c["complaint_id"], []):
                if h["changed_at"][:10] < B:
                    status = h["new_status"]
            if status in OPEN_COMPLAINT:
                backlog += 1
        out.append({"week": A, "created": created,
                    "closed": sum(1 for h in ev if h["new_status"] == "Closed"),
                    "reopened": sum(1 for h in ev if h["new_status"] == "Reopened"),
                    "repaired": sum(1 for h in ev if h["new_status"] == "Resolved"),
                    "backlog": backlog})
    return out


def sla_compliance() -> dict:
    """Share of repaired jobs reported done on or before their due date."""
    with db.connect() as conn:
        assigns = [dict(r) for r in conn.execute("SELECT * FROM complaint_assignments WHERE due_date IS NOT NULL")]
    hist = _history_all()
    on_time = late = 0
    for a in assigns:
        res = [h for h in hist.get(a["complaint_id"], []) if h["new_status"] == "Resolved" and h["changed_at"] >= a["assigned_at"]]
        if not res:
            continue
        if res[0]["changed_at"][:10] <= a["due_date"]:
            on_time += 1
        else:
            late += 1
    total = on_time + late
    return {"on_time": on_time, "late": late, "pct": round(100 * on_time / total, 1) if total else None}
