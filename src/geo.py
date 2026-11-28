"""GPS helpers: read a GPS track for a video and give every pothole a location.

Supported GPS sources
---------------------
1. GPX file (from any phone GPS-logger app, e.g. "GPS Logger", "Geo Tracker").
2. CSV file with columns  time_s,lat,lon   (seconds from the start of the video),
   which most dashcam exporters can produce.
3. The single location stamp that phones write inside MP4/MOV files
   (ISO-6709 string such as "+12.9716+077.5946/"). This is one point for the
   whole video, so it is only a fallback for short clips.

The video and the GPS log are aligned with `offset_s`: the GPS time (seconds
from the first GPS point) that corresponds to second 0 of the video.
"""
from __future__ import annotations

import csv
import math
import re
import xml.etree.ElementTree as ET
from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(min(1.0, a)))


def _to_xy(lat: float, lon: float, lat0: float) -> tuple:
    """Local flat projection in metres (good enough over a few km)."""
    x = math.radians(lon) * EARTH_RADIUS_M * math.cos(math.radians(lat0))
    y = math.radians(lat) * EARTH_RADIUS_M
    return x, y


def point_segment_distance_m(lat, lon, a, b) -> float:
    """Distance (m) from a point to the segment a-b, each given as (lat, lon)."""
    lat0 = (lat + a[0] + b[0]) / 3
    px, py = _to_xy(lat, lon, lat0)
    ax, ay = _to_xy(a[0], a[1], lat0)
    bx, by = _to_xy(b[0], b[1], lat0)
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy)


def point_polyline_distance_m(lat, lon, polyline) -> float:
    if len(polyline) == 1:
        return haversine_m(lat, lon, *polyline[0])
    return min(point_segment_distance_m(lat, lon, polyline[i], polyline[i + 1])
               for i in range(len(polyline) - 1))


def point_in_polygon(lat: float, lon: float, polygon) -> bool:
    """Ray casting; polygon is a list of (lat, lon)."""
    inside = False
    n = len(polygon)
    for i in range(n):
        y1, x1 = polygon[i]
        y2, x2 = polygon[(i + 1) % n]
        if (y1 > lat) != (y2 > lat):
            x_cross = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_cross:
                inside = not inside
    return inside


@dataclass
class GpsTrack:
    """GPS points as (t_seconds, lat, lon), t measured from the first point."""
    points: list

    def __post_init__(self):
        self.points = sorted(self.points)
        if not self.points:
            raise ValueError("GPS track has no points")
        self._times = [p[0] for p in self.points]

    @property
    def duration_s(self) -> float:
        return self._times[-1] - self._times[0]

    def position_at(self, t: float):
        """Linear interpolation; clamps to the first/last point outside the track."""
        pts, times = self.points, self._times
        if t <= times[0]:
            return pts[0][1], pts[0][2]
        if t >= times[-1]:
            return pts[-1][1], pts[-1][2]
        i = bisect_left(times, t)
        t0, la0, lo0 = pts[i - 1]
        t1, la1, lo1 = pts[i]
        f = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
        return la0 + f * (la1 - la0), lo0 + f * (lo1 - lo0)

    def min_distance_m(self, lat: float, lon: float) -> float:
        """How close the drive came to a location (used to check re-inspection coverage)."""
        poly = [(p[1], p[2]) for p in self.points]
        return point_polyline_distance_m(lat, lon, poly)

    # ---------- loaders ----------
    @classmethod
    def from_gpx(cls, path) -> "GpsTrack":
        root = ET.parse(str(path)).getroot()
        raw = []
        for el in root.iter():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag not in ("trkpt", "rtept", "wpt"):
                continue
            lat, lon = float(el.attrib["lat"]), float(el.attrib["lon"])
            when = None
            for child in el:
                if child.tag.rsplit("}", 1)[-1] == "time" and child.text:
                    when = _parse_time(child.text.strip())
            raw.append((when, lat, lon))
        if not raw:
            raise ValueError(f"No track points in {path}")
        if all(r[0] is not None for r in raw):
            t0 = min(r[0] for r in raw)
            pts = [((r[0] - t0).total_seconds(), r[1], r[2]) for r in raw]
        else:  # no timestamps: assume 1 point per second
            pts = [(float(i), r[1], r[2]) for i, r in enumerate(raw)]
        return cls(pts)

    @classmethod
    def from_csv(cls, path) -> "GpsTrack":
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        pts = [(float(r["time_s"]), float(r["lat"]), float(r["lon"])) for r in rows]
        return cls(pts)

    @classmethod
    def from_file(cls, path) -> "GpsTrack":
        suffix = Path(path).suffix.lower()
        if suffix == ".gpx":
            return cls.from_gpx(path)
        if suffix == ".csv":
            return cls.from_csv(path)
        raise ValueError(f"Unsupported GPS file type: {suffix} (use .gpx or .csv)")


def _parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


_ISO6709 = re.compile(rb"([+-]\d{1,2}\.\d+)([+-]\d{1,3}\.\d+)")


def parse_iso6709(value) -> tuple | None:
    """'+12.9716+077.5946+920.000/' -> (12.9716, 77.5946)."""
    if isinstance(value, str):
        value = value.encode()
    m = _ISO6709.search(value)
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def video_location(path, scan_bytes: int = 4 * 1024 * 1024) -> tuple | None:
    """Find the location stamp phones write into MP4/MOV metadata ('\\xa9xyz' atom
    or Apple's 'com.apple.quicktime.location.ISO6709' key). Reads only the start and
    the end of the file, where the metadata box lives."""
    p = Path(path)
    size = p.stat().st_size
    with open(p, "rb") as f:
        head = f.read(scan_bytes)
        f.seek(max(0, size - scan_bytes))
        tail = f.read(scan_bytes)
    for blob in (head, tail):
        for marker in (b"\xa9xyz", b"location.ISO6709"):
            i = blob.find(marker)
            if i >= 0:
                loc = parse_iso6709(blob[i: i + 120])
                if loc:
                    return loc
    return None


def locate(track: GpsTrack | None, video_time_s: float, offset_s: float = 0.0,
           fallback: tuple | None = None) -> tuple | None:
    """Location of the vehicle at a given second of the video."""
    if track is not None:
        return track.position_at(video_time_s + offset_s)
    return fallback


def image_location(path) -> tuple | None:
    """GPS position stored in a photo's EXIF data by the phone camera, if any."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            gps = im.getexif().get_ifd(0x8825)
    except Exception:
        return None
    if not gps or 2 not in gps or 4 not in gps:
        return None

    def deg(v):
        d, m, s = (float(x) for x in v)
        return d + m / 60 + s / 3600

    try:
        lat, lon = deg(gps[2]), deg(gps[4])
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if str(gps.get(1, "N")).upper().startswith("S"):
        lat = -lat
    if str(gps.get(3, "E")).upper().startswith("W"):
        lon = -lon
    if (lat, lon) == (0.0, 0.0) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def media_location(path) -> tuple | None:
    """Location stamp of a phone photo (EXIF) or video (MP4/MOV metadata)."""
    suffix = Path(path).suffix.lower()
    if suffix in (".mp4", ".mov", ".m4v", ".3gp"):
        return video_location(path)
    return image_location(path)
