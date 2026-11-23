"""GPS track handling, authority routing, geotagging and complaint matching."""
import pytest

from src import complaints, config, db, matching, routing
from src.geo import (GpsTrack, haversine_m, parse_iso6709, point_in_polygon,
                     point_polyline_distance_m, video_location)
from src.geotag import geotag_video

GPX = """<?xml version="1.0"?>
<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
 <trk><trkseg>
  <trkpt lat="12.9300" lon="77.5800"><time>2026-11-20T10:00:00Z</time></trkpt>
  <trkpt lat="12.9310" lon="77.5800"><time>2026-11-20T10:00:10Z</time></trkpt>
  <trkpt lat="12.9320" lon="77.5800"><time>2026-11-20T10:00:20Z</time></trkpt>
 </trkseg></trk>
</gpx>"""


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    complaints.init_db()
    return tmp_path


def add_video_with_potholes(tmp_path, name, potholes):
    """potholes: list of dicts with best_time_s / score / optional latitude, longitude."""
    path = tmp_path / name
    path.write_bytes(b"\x00" * 64)
    vid = db.create_video(name, str(path))
    ids = []
    for p in potholes:
        rec = {"video_id": vid, "first_seen_s": p["best_time_s"], "last_seen_s": p["best_time_s"],
               "best_time_s": p["best_time_s"], "frames_seen": 3, "confidence": 0.7,
               "score": p.get("score", 0.5), "severity": p.get("severity", "Moderate"),
               "priority": "P2 Soon"}
        for k in ("latitude", "longitude"):
            if k in p:
                rec[k] = p[k]
        ids.append(db.insert_pothole(rec))
    return vid, ids


# ---------- geometry ----------
def test_haversine_one_millidegree_latitude_is_about_111_m():
    assert haversine_m(12.93, 77.58, 12.931, 77.58) == pytest.approx(111.2, abs=0.5)


def test_point_polyline_distance_and_polygon():
    line = [(12.93, 77.58), (12.94, 77.58)]
    assert point_polyline_distance_m(12.935, 77.58, line) == pytest.approx(0, abs=0.5)
    assert point_polyline_distance_m(12.935, 77.5801, line) == pytest.approx(10.8, abs=0.5)
    square = [(13, 77), (13, 78), (12, 78), (12, 77)]
    assert point_in_polygon(12.5, 77.5, square)
    assert not point_in_polygon(13.5, 77.5, square)


# ---------- GPS sources ----------
def test_gpx_track_interpolates_between_points(tmp_path):
    f = tmp_path / "drive.gpx"
    f.write_text(GPX)
    t = GpsTrack.from_file(f)
    assert t.duration_s == 20
    lat, lon = t.position_at(5)
    assert lat == pytest.approx(12.9305) and lon == pytest.approx(77.58)
    assert t.position_at(-3) == (12.93, 77.58)          # clamps before start
    assert t.position_at(99) == (12.932, 77.58)         # clamps after end


def test_csv_track(tmp_path):
    f = tmp_path / "drive.csv"
    f.write_text("time_s,lat,lon\n0,12.93,77.58\n10,12.94,77.58\n")
    assert GpsTrack.from_file(f).position_at(5)[0] == pytest.approx(12.935)


def test_unsupported_and_empty_tracks(tmp_path):
    with pytest.raises(ValueError):
        GpsTrack.from_file(tmp_path / "drive.kml")
    with pytest.raises(ValueError):
        GpsTrack([])


def test_location_stamp_inside_video_file(tmp_path):
    f = tmp_path / "phone.mp4"
    f.write_bytes(b"\x00" * 1000 + b"\xa9xyz\x00\x12\x15\xc7+12.9716+077.5946/" + b"\x00" * 1000)
    assert video_location(f) == (12.9716, 77.5946)
    assert parse_iso6709("no location here") is None
    assert parse_iso6709("+95.0000+077.0000/") is None   # latitude out of range


# ---------- routing ----------
def test_routing_sample_rules():
    assert routing.route(13.0700, 77.5960).authority == "NHAI"    # on the NH-44 sample corridor
    assert routing.route(12.9450, 77.5300).authority == "PWD"     # on the SH-17 sample corridor
    assert routing.route(12.9716, 77.5946).authority == "BBMP"    # city centre
    assert routing.route(12.5000, 77.0000).authority == "PWD"     # outside -> default
    assert routing.route(None, None).authority == "Unassigned"


def test_nearest_corridor_wins():
    rules = {"corridors": [
        {"authority": "A", "name": "a", "buffer_m": 100, "polyline": [(12.93, 77.58), (12.94, 77.58)]},
        {"authority": "B", "name": "b", "buffer_m": 100, "polyline": [(12.93, 77.5805), (12.94, 77.5805)]},
    ], "zones": [], "default": "X"}
    assert routing.route(12.935, 77.5804, rules).authority == "B"


# ---------- geotagging ----------
def test_geotag_video_with_gpx_and_offset(tmp_db):
    gpx = tmp_db / "drive.gpx"
    gpx.write_text(GPX)
    vid, ids = add_video_with_potholes(tmp_db, "road.mp4", [{"best_time_s": 0}, {"best_time_s": 5}])
    res = geotag_video(vid, gpx, offset_s=10)            # video started 10 s into the GPS log
    assert res["potholes_located"] == 2
    p0, p1 = db.get_pothole(ids[0]), db.get_pothole(ids[1])
    assert p0["latitude"] == pytest.approx(12.931)
    assert p1["latitude"] == pytest.approx(12.9315)
    assert p0["authority"] == "BBMP"
    assert db.get_video(vid)["gps_offset_s"] == 10


def test_geotag_without_gps_leaves_potholes_unassigned(tmp_db):
    vid, ids = add_video_with_potholes(tmp_db, "nogps.mp4", [{"best_time_s": 1}])
    res = geotag_video(vid)
    assert res["gps_source"] == "none" and res["potholes_located"] == 0
    assert db.get_pothole(ids[0])["authority"] == "Unassigned"


# ---------- complaint matching ----------
def test_complaint_linked_to_nearby_pothole_only(tmp_db):
    _, ids = add_video_with_potholes(tmp_db, "v.mp4", [
        {"best_time_s": 1, "latitude": 12.9300, "longitude": 77.5800},
        {"best_time_s": 2, "latitude": 12.9400, "longitude": 77.5800},
    ])
    near = complaints.register_complaint("A", "1", 12.93005, 77.5800, "Minor", "photo", "x.jpg")
    far = complaints.register_complaint("B", "2", 12.9600, 77.5800, "Minor", "photo", "y.jpg")
    links = matching.link_complaints()
    assert [(l["complaint_id"], l["pothole_id"]) for l in links] == [(near["complaint_id"], ids[0])]
    assert links[0]["distance_m"] == pytest.approx(5.6, abs=0.5)
    assert matching.links_for_complaint(far["complaint_id"]) == []
    assert matching.link_complaints() == []              # running again adds nothing


def test_public_urgency_counts_duplicates(tmp_db):
    _, ids = add_video_with_potholes(tmp_db, "v.mp4", [
        {"best_time_s": 1, "latitude": 12.9300, "longitude": 77.5800}])
    complaints.register_complaint("A", "1", 12.93001, 77.58, "Minor", "photo", "a.jpg")
    complaints.register_complaint("B", "2", 12.93002, 77.58, "Minor", "photo", "b.jpg")  # duplicate
    matching.link_complaints()
    assert matching.public_urgency(ids[0]) == 2
