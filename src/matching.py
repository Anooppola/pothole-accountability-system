"""Link citizen complaints to AI-detected potholes that are at the same place.

A complaint is linked to the nearest geotagged pothole within `radius_m`.
The number of linked complaints (plus duplicates already merged into a
complaint) is a measure of public urgency, shown next to the AI priority.
"""
from __future__ import annotations

from . import complaints, config, db
from .geo import haversine_m

DEFAULT_RADIUS_M = config.COMPLAINT_MATCH_M


def _located_potholes():
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, latitude, longitude, severity, priority FROM potholes "
            "WHERE latitude IS NOT NULL AND longitude IS NOT NULL "
            "AND COALESCE(review_status, 'Pending') != 'Rejected'"
        )]


def nearest_pothole(lat: float, lon: float, potholes=None, radius_m: float = DEFAULT_RADIUS_M):
    potholes = _located_potholes() if potholes is None else potholes
    best = None
    for p in potholes:
        d = haversine_m(lat, lon, p["latitude"], p["longitude"])
        if d <= radius_m and (best is None or d < best[0]):
            best = (d, p)
    return (best[1], round(best[0], 1)) if best else (None, None)


def link_complaints(radius_m: float = DEFAULT_RADIUS_M) -> list:
    """Link every located complaint to its nearest pothole. Returns the new links."""
    db.init_db()
    complaints.init_db()
    potholes = _located_potholes()
    new = []
    with db.connect() as conn:
        have = {(r["complaint_id"], r["pothole_id"])
                for r in conn.execute("SELECT complaint_id, pothole_id FROM complaint_pothole_links")}
    for c in complaints.list_complaints():
        if c.get("latitude") is None or c.get("longitude") is None:
            continue
        p, d = nearest_pothole(c["latitude"], c["longitude"], potholes, radius_m)
        if p is None or (c["complaint_id"], p["id"]) in have:
            continue
        with db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO complaint_pothole_links (complaint_id, pothole_id, distance_m, linked_at) "
                "VALUES (?, ?, ?, ?)", (c["complaint_id"], p["id"], d, db.now()))
        new.append({"complaint_id": c["complaint_id"], "pothole_id": p["id"], "distance_m": d})
    return new


def links_for_pothole(pothole_id: str) -> list:
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM complaint_pothole_links WHERE pothole_id = ?", (pothole_id,))]


def links_for_complaint(complaint_id: str) -> list:
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM complaint_pothole_links WHERE complaint_id = ?", (complaint_id,))]


def public_urgency(pothole_id: str) -> int:
    """Number of citizen reports for a pothole (linked complaints + their duplicates)."""
    total = 0
    for link in links_for_pothole(pothole_id):
        c = complaints.get_complaint(link["complaint_id"])
        if c:
            total += 1 + int(c.get("duplicate_count") or 0)
    return total
