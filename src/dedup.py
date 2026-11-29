"""Duplicate complaint detection: same pothole reported again.

Two signals are combined:
  1. Photo fingerprint - a 64-bit perceptual hash (DCT pHash) of the photo (or the middle
     frame of a video) plus an exact SHA-256. A re-upload of the same picture, even
     resized or re-compressed, has a Hamming distance of a few bits; different photos
     are usually > 20 bits apart.
  2. Location - distance between the GPS points.

Decision for a new report against every OPEN complaint:
  * exactly the same file (SHA-256)                              -> duplicate (merged automatically)
  * near-identical photo (<= SAME_PHOTO_BITS) within 200 m        -> duplicate (merged automatically)
  * within MERGE_RADIUS_M (15 m)                                  -> duplicate (merged automatically)
  * near-identical photo farther away, similar photo nearby,
    or anything within POSSIBLE_RADIUS_M (50 m)                   -> possible duplicate (registered, flagged for staff)
Different road photos can share the same low-resolution layout (road below, sky above), so a
look-alike photo far away is only flagged, never merged - an identical file always is.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np

from . import complaints, config, db
from .geo import haversine_m

SAME_PHOTO_BITS = 8
SIMILAR_PHOTO_BITS = 14
MERGE_RADIUS_M = 15.0
POSSIBLE_RADIUS_M = 50.0
PHOTO_MERGE_RADIUS_M = 200.0   # a look-alike photo only merges automatically when it is also this close
OPEN = ("Registered", "Under Review", "Reopened", "Assigned", "In Repair", "Resolved")
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp"}


def init_db():
    complaints.init_db()
    with db.connect() as conn:
        have = {r["name"] for r in conn.execute("PRAGMA table_info(complaint_evidence)")}
        for col in ("phash", "sha256"):
            if col not in have:
                conn.execute(f"ALTER TABLE complaint_evidence ADD COLUMN {col} TEXT")
        have = {r["name"] for r in conn.execute("PRAGMA table_info(complaints)")}
        for col in ("possible_duplicate_of", "possible_duplicate_reason"):
            if col not in have:
                conn.execute(f"ALTER TABLE complaints ADD COLUMN {col} TEXT")


# ---------- fingerprints ----------
def _image(path) -> np.ndarray | None:
    p = Path(path)
    if p.suffix.lower() in VIDEO_EXT:
        cap = cv2.VideoCapture(str(p))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if n > 1:
            cap.set(cv2.CAP_PROP_POS_FRAMES, n // 2)
        ok, frame = cap.read()
        cap.release()
        return frame if ok else None
    img = cv2.imread(str(p))
    if img is None:                                   # e.g. HEIC or other formats OpenCV cannot read
        try:
            from PIL import Image
            with Image.open(p) as im:
                img = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
        except Exception:
            return None
    return img


def phash(img: np.ndarray) -> str:
    """64-bit perceptual hash: low-frequency DCT of a 32x32 grey copy compared to its median.
    Measured on pothole photos: re-saving / resizing / brightening the same photo changes <= 2 bits,
    a 5 % crop ~14 bits, different potholes >= 20 bits."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.dct(small)[:8, :8].flatten()
    bits = low > np.median(low[1:])
    bits[0] = False                                   # DC term (overall brightness) is ignored
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


dhash = phash   # name used by older code / tests


def fingerprint(path) -> dict:
    sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    img = _image(path)
    return {"sha256": sha, "phash": phash(img) if img is not None else None}


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


# ---------- matching ----------
def _open_evidence() -> list:
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT e.complaint_id, e.phash, e.sha256, c.latitude, c.longitude, c.status, c.severity "
            "FROM complaint_evidence e JOIN complaints c ON c.complaint_id = e.complaint_id "
            f"WHERE c.status IN ({','.join('?' * len(OPEN))})", OPEN)]


def find_matches(fp: dict, lat: float | None, lon: float | None, exclude: str = None) -> list:
    """All open complaints that look like the same pothole, best first."""
    best = {}
    for e in _open_evidence():
        cid = e["complaint_id"]
        if cid == exclude:
            continue
        dist = haversine_m(lat, lon, e["latitude"], e["longitude"]) if None not in (lat, lon, e["latitude"]) else None
        bits = None
        if fp.get("sha256") and fp["sha256"] == e["sha256"]:
            bits = 0
        elif fp.get("phash") and e["phash"]:
            bits = hamming(fp["phash"], e["phash"])
        identical = bool(fp.get("sha256")) and fp["sha256"] == e["sha256"]
        same_photo = bits is not None and bits <= SAME_PHOTO_BITS
        similar = bits is not None and bits <= SIMILAR_PHOTO_BITS
        near = dist is not None and dist <= MERGE_RADIUS_M
        close = dist is not None and dist <= POSSIBLE_RADIUS_M
        photo_close = dist is None or dist <= PHOTO_MERGE_RADIUS_M
        if not (same_photo or near or close):
            continue
        level = "duplicate" if (identical or (same_photo and photo_close) or near) else "possible"
        reasons = []
        if identical:
            reasons.append("same photo")
        elif same_photo:
            reasons.append("almost the same photo")
        elif similar and close:
            reasons.append("similar photo")
        if dist is not None:
            reasons.append(f"{dist:.0f} m away")
        score = (0 if level == "duplicate" else 1, bits if bits is not None else 99, dist if dist is not None else 1e9)
        m = {"complaint_id": cid, "level": level, "reason": ", ".join(reasons), "photo_bits": bits,
             "distance_m": None if dist is None else round(dist, 1), "status": e["status"], "severity": e["severity"],
             "_score": score}
        if cid not in best or score < best[cid]["_score"]:
            best[cid] = m
    out = sorted(best.values(), key=lambda m: m["_score"])
    for m in out:
        m.pop("_score")
    return out


def store_fingerprint(evidence_path: str, fp: dict):
    with db.connect() as conn:
        conn.execute("UPDATE complaint_evidence SET phash = ?, sha256 = ? WHERE file_path = ?",
                     (fp.get("phash"), fp.get("sha256"), evidence_path))


def flag_possible(complaint_id: str, match: dict):
    with db.connect() as conn:
        conn.execute("UPDATE complaints SET possible_duplicate_of = ?, possible_duplicate_reason = ? WHERE complaint_id = ?",
                     (match["complaint_id"], match["reason"], complaint_id))


def clear_flag(complaint_id: str):
    with db.connect() as conn:
        conn.execute("UPDATE complaints SET possible_duplicate_of = NULL, possible_duplicate_reason = NULL WHERE complaint_id = ?",
                     (complaint_id,))


def backfill() -> dict:
    """Fingerprint evidence uploaded before this feature, then flag open complaints that duplicate an older one."""
    init_db()
    done = flagged = 0
    with db.connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT id, file_path FROM complaint_evidence WHERE sha256 IS NULL")]
    for r in rows:
        p = config.ROOT / r["file_path"]
        if not p.exists():
            continue
        fp = fingerprint(p)
        with db.connect() as conn:
            conn.execute("UPDATE complaint_evidence SET phash = ?, sha256 = ? WHERE id = ?", (fp["phash"], fp["sha256"], r["id"]))
        done += 1
    # flag each open complaint against OLDER open complaints only
    cs = sorted((c for c in complaints.list_complaints() if c["status"] in OPEN and not c.get("possible_duplicate_of")),
                key=lambda c: c["created_at"])
    for i, c in enumerate(cs):
        older = {o["complaint_id"] for o in cs[:i]}
        with db.connect() as conn:
            evs = [dict(e) for e in conn.execute("SELECT phash, sha256 FROM complaint_evidence WHERE complaint_id = ? AND is_duplicate = 0",
                                                 (c["complaint_id"],))]
        for ev in evs:
            ms = [m for m in find_matches(ev, c["latitude"], c["longitude"], exclude=c["complaint_id"]) if m["complaint_id"] in older]
            if ms:
                flag_possible(c["complaint_id"], ms[0])
                flagged += 1
                break
    return {"fingerprinted": done, "flagged": flagged}
