"""Before/after re-inspection."""
import pytest

from src import complaints, db, matching, reinspect
from src.geotag import geotag_video

from .test_geo import add_video_with_potholes, tmp_db  # noqa: F401  (fixture)


def write_csv_track(path, points):
    path.write_text("time_s,lat,lon\n" + "\n".join(f"{t},{la},{lo}" for t, la, lo in points))
    return path


def test_classify_rules():
    from src.geo import GpsTrack
    track = GpsTrack([(0, 12.93, 77.58), (10, 12.94, 77.58)])
    before = {"latitude": 12.935, "longitude": 77.58, "score": 0.6}
    same = {"id": "A", "latitude": 12.93502, "longitude": 77.58, "score": 0.55}
    smaller = {"id": "B", "latitude": 12.93502, "longitude": 77.58, "score": 0.20}
    assert reinspect.classify(before, [], track)["status"] == "Repaired"
    assert reinspect.classify(before, [same], track)["status"] == "Not repaired"
    assert reinspect.classify(before, [smaller], track)["status"] == "Patched badly"
    off_route = {"latitude": 12.95, "longitude": 77.60, "score": 0.6}
    assert reinspect.classify(off_route, [], track)["status"] == "Not inspected"
    assert reinspect.classify(before, [], None)["status"] == "Not inspected"


def test_reinspect_end_to_end_reopens_failed_repair(tmp_db):
    # BEFORE drive: 4 potholes along a north-south road, plus one on a side road
    track_pts = [(0, 12.9300, 77.5800), (40, 12.9340, 77.5800)]
    before_vid, b = add_video_with_potholes(tmp_db, "before.mp4", [
        {"best_time_s": 10, "score": 0.70},   # will be Repaired
        {"best_time_s": 20, "score": 0.60},   # will be Not repaired
        {"best_time_s": 30, "score": 0.70},   # will be Patched badly
    ])
    geotag_video(before_vid, write_csv_track(tmp_db / "b.csv", track_pts))
    side = add_video_with_potholes(tmp_db, "side.mp4", [
        {"best_time_s": 0, "score": 0.5, "latitude": 12.9500, "longitude": 77.6000}])[1][0]
    with db.connect() as conn:  # move the side-road pothole into the BEFORE video
        conn.execute("UPDATE potholes SET video_id = ? WHERE id = ?", (before_vid, side))

    # Citizen complaint about the pothole that will NOT be repaired; contractor says "In Repair"
    p_not = db.get_pothole(b[1])
    c = complaints.register_complaint("A", "1", p_not["latitude"], p_not["longitude"], "Moderate", "photo", "c.jpg")
    matching.link_complaints()
    complaints.add_repair(c["complaint_id"], "staff-1", "", "", "filled")

    # AFTER drive along the same road
    after_vid, _ = add_video_with_potholes(tmp_db, "after.mp4", [
        {"best_time_s": 20, "score": 0.58},   # same place, same size
        {"best_time_s": 30, "score": 0.25},   # same place, much smaller
    ])
    geotag_video(after_vid, write_csv_track(tmp_db / "a.csv", track_pts))

    res = reinspect.reinspect(before_vid, after_vid)
    status = {r["pothole_id"]: r["status"] for r in res}
    assert status[b[0]] == "Repaired"
    assert status[b[1]] == "Not repaired"
    assert status[b[2]] == "Patched badly"
    assert status[side] == "Not inspected"
    assert reinspect.summary(res) == {"Repaired": 1, "Not repaired": 1, "Patched badly": 1, "Not inspected": 1}

    after_c = complaints.get_complaint(c["complaint_id"])
    assert after_c["status"] == "Reopened" and after_c["reopened_count"] == 1
    assert any(h["changed_by"] == "ai-reinspection" for h in complaints.list_status_history(c["complaint_id"]))

    # running again replaces, not duplicates, the stored results
    reinspect.reinspect(before_vid, after_vid, update_complaints=False)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM reinspections").fetchone()[0] == 4


def test_reinspect_needs_gps(tmp_db):
    v1, _ = add_video_with_potholes(tmp_db, "x.mp4", [{"best_time_s": 1}])
    v2, _ = add_video_with_potholes(tmp_db, "y.mp4", [{"best_time_s": 1}])
    with pytest.raises(ValueError):
        reinspect.reinspect(v1, v2)
