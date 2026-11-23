"""Attach GPS locations and the responsible authority to every pothole of a processed video."""
from __future__ import annotations

from . import db, routing
from .geo import GpsTrack, locate, video_location


def load_video_track(video_id: int) -> GpsTrack | None:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT t_s, latitude, longitude FROM video_gps WHERE video_id = ? ORDER BY t_s",
            (video_id,),
        ).fetchall()
    return GpsTrack([(r["t_s"], r["latitude"], r["longitude"]) for r in rows]) if rows else None


def _store_track(video_id: int, track: GpsTrack, offset_s: float):
    """Store the track in video time (t_video = t_gps - offset)."""
    with db.connect() as conn:
        conn.execute("DELETE FROM video_gps WHERE video_id = ?", (video_id,))
        conn.executemany(
            "INSERT INTO video_gps (video_id, t_s, latitude, longitude) VALUES (?, ?, ?, ?)",
            [(video_id, t - offset_s, la, lo) for t, la, lo in track.points],
        )


def geotag_video(video_id: int, gps_path=None, offset_s: float = 0.0, rules: dict = None) -> dict:
    """Locate each pothole of `video_id` and route it to an authority.

    gps_path : .gpx or .csv track. If omitted, the location stamp inside the video
               file is used (one point for the whole clip).
    offset_s : GPS time (s from first GPS point) at which the video started.
    Returns a summary dict.
    """
    db.init_db()
    v = db.get_video(video_id)
    if v is None:
        raise ValueError(f"Video {video_id} not found")

    track, fallback, source = None, None, None
    if gps_path:
        track = GpsTrack.from_file(gps_path)
        _store_track(video_id, track, offset_s)
        source = str(gps_path)
    else:
        fallback = video_location(v["stored_path"])
        source = "video metadata" if fallback else None
        if fallback:
            _store_track(video_id, GpsTrack([(0.0, *fallback)]), 0.0)

    db.update_video(video_id, gps_source=source or "none", gps_offset_s=offset_s)
    counts = {}
    located = 0
    for p in db.list_potholes(video_id):
        loc = locate(track, p["best_time_s"] or 0.0, offset_s, fallback)
        lat, lon = loc if loc else (None, None)
        r = routing.route(lat, lon, rules)
        db.update_pothole(p["id"], latitude=lat, longitude=lon,
                          authority=r.authority, authority_reason=r.reason)
        counts[r.authority] = counts.get(r.authority, 0) + 1
        located += loc is not None
    return {"video_id": video_id, "gps_source": source or "none",
            "potholes_located": located, "by_authority": counts}
