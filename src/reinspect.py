"""Before/after re-inspection: drive the same road again and check every repair.

For each pothole found in the BEFORE drive:
  - the AFTER drive never passed within REINSPECT_COVERAGE_M  -> "Not inspected"
  - no pothole within REINSPECT_MATCH_M in the AFTER drive    -> "Repaired"
  - a pothole is still there and its severity score is at
    least REINSPECT_NOT_REPAIRED_RATIO x the old score         -> "Not repaired"
  - a pothole is still there but clearly smaller / shallower   -> "Patched badly"

Both videos must be geotagged first (src.geotag.geotag_video).
Linked citizen complaints are updated: a failed repair re-opens the complaint,
a confirmed repair is written to the complaint's history.
"""
from __future__ import annotations

from . import complaints, config, db, matching
from .geo import haversine_m
from .geotag import load_video_track

REPAIRED, NOT_REPAIRED, PATCHED_BADLY, NOT_INSPECTED = (
    "Repaired", "Not repaired", "Patched badly", "Not inspected")


def classify(before: dict, after_potholes: list, after_track, match_m=None,
             coverage_m=None, ratio=None) -> dict:
    """Decide the status of one BEFORE pothole. Pure function (no database)."""
    match_m = config.REINSPECT_MATCH_M if match_m is None else match_m
    coverage_m = config.REINSPECT_COVERAGE_M if coverage_m is None else coverage_m
    ratio = config.REINSPECT_NOT_REPAIRED_RATIO if ratio is None else ratio
    lat, lon = before["latitude"], before["longitude"]

    best = None
    for a in after_potholes:
        if a.get("latitude") is None:
            continue
        d = haversine_m(lat, lon, a["latitude"], a["longitude"])
        if d <= match_m and (best is None or d < best[0]):
            best = (d, a)

    if best is None:
        covered = after_track is not None and after_track.min_distance_m(lat, lon) <= coverage_m
        return {"status": REPAIRED if covered else NOT_INSPECTED,
                "matched_pothole_id": None, "distance_m": None, "after_score": None}

    d, a = best
    status = NOT_REPAIRED if a["score"] >= ratio * before["score"] else PATCHED_BADLY
    return {"status": status, "matched_pothole_id": a["id"],
            "distance_m": round(d, 1), "after_score": a["score"]}


def reinspect(before_video_id: int, after_video_id: int, update_complaints: bool = True) -> list:
    db.init_db()
    complaints.init_db()
    before = [dict(p) for p in db.list_potholes(before_video_id)
              if p["latitude"] is not None and p["review_status"] != "Rejected"]
    after = [dict(p) for p in db.list_potholes(after_video_id)
             if p["latitude"] is not None and p["review_status"] != "Rejected"]
    after_track = load_video_track(after_video_id)
    if not before:
        raise ValueError("The BEFORE video has no geotagged potholes. Run geotag_video first.")
    if after_track is None:
        raise ValueError("The AFTER video has no GPS track. Run geotag_video on it first.")

    results = []
    with db.connect() as conn:
        conn.execute("DELETE FROM reinspections WHERE before_video_id = ? AND after_video_id = ?",
                     (before_video_id, after_video_id))
    for b in before:
        r = classify(b, after, after_track)
        row = {"before_video_id": before_video_id, "after_video_id": after_video_id,
               "pothole_id": b["id"], "before_score": b["score"], "created_at": db.now(), **r}
        with db.connect() as conn:
            cols = ", ".join(row)
            conn.execute(f"INSERT INTO reinspections ({cols}) VALUES ({', '.join('?' * len(row))})",
                         tuple(row.values()))
        if update_complaints:
            _update_linked_complaints(b["id"], r["status"])
        results.append(row)
    return results


def _update_linked_complaints(pothole_id: str, status: str):
    if status == NOT_INSPECTED:
        return
    for link in matching.links_for_pothole(pothole_id):
        c = complaints.get_complaint(link["complaint_id"])
        if not c:
            continue
        note = f"AI re-inspection: {status} (pothole {pothole_id})"
        if status in (NOT_REPAIRED, PATCHED_BADLY) and c["status"] in ("In Repair", "Resolved"):
            complaints.update_status(c["complaint_id"], "Reopened", "ai-reinspection", note)
            with complaints.connect() as conn:
                conn.execute("UPDATE complaints SET reopened_count = reopened_count + 1 WHERE complaint_id = ?",
                             (c["complaint_id"],))
        else:
            with complaints.connect() as conn:
                complaints._write_status_history(conn, c["complaint_id"], c["status"], c["status"],
                                                 "ai-reinspection", note)


def summary(results: list) -> dict:
    out = {REPAIRED: 0, NOT_REPAIRED: 0, PATCHED_BADLY: 0, NOT_INSPECTED: 0}
    for r in results:
        out[r["status"]] += 1
    return out


if __name__ == "__main__":  # python -m src.reinspect BEFORE_VIDEO_ID AFTER_VIDEO_ID
    import sys
    res = reinspect(int(sys.argv[1]), int(sys.argv[2]))
    for r in res:
        print(f"{r['pothole_id']}: {r['status']}"
              + (f" (matched {r['matched_pothole_id']} at {r['distance_m']} m)" if r["matched_pothole_id"] else ""))
    print(summary(res))
