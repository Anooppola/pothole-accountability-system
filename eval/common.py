"""Shared helpers for the evaluation scripts: run the method on a video without the
database / Telegram, load ground truth, and write result tables."""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path

from src import config, detector, ground, severity, video
from src.tracker import PotholeTracker

VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv"}
_warmed = False


def _warm_up():
    """Run the model once so start-up cost is not counted in the speed numbers."""
    global _warmed
    if not _warmed:
        import numpy as np
        detector.detect(np.zeros((config.IMG_SIZE, config.IMG_SIZE, 3), np.uint8), 0.0)
        _warmed = True


def run_tracks(video_path, sample_fps: float = None, conf: float = None) -> dict:
    """Run sampling -> detection -> tracking -> severity on one video.

    Returns {"tracks": [...], "frames": n, "blurry": n, "raw": n, "timing": {...}}.
    Each track: first_s, last_s, best_time_s, hits, max_conf, score, severity, priority, cx, cy.
    """
    detector.load_model()
    _warm_up()
    tracker = PotholeTracker()
    timing = {"decode_s": 0.0, "detect_s": 0.0, "track_s": 0.0, "severity_s": 0.0}
    frames = blurry = raw = 0
    start = time.perf_counter()
    t_mark = start
    for time_s, frame, is_blurry in video.sample_frames(video_path, sample_fps):
        now = time.perf_counter()
        timing["decode_s"] += now - t_mark
        if is_blurry:
            blurry += 1
            t_mark = time.perf_counter()
            continue
        dets = detector.detect(frame, time_s, conf)
        t1 = time.perf_counter()
        tracker.update(time_s, frame, dets)
        t2 = time.perf_counter()
        timing["detect_s"] += t1 - now
        timing["track_s"] += t2 - t1
        raw += len(dets)
        frames += 1
        t_mark = time.perf_counter()

    t1 = time.perf_counter()
    tracks = tracker.finalize()
    timing["track_s"] += time.perf_counter() - t1

    out = []
    t1 = time.perf_counter()
    for t in sorted(tracks, key=lambda t: t.start):
        b = t.best
        r = severity.assess(t.best_frame, b.mask, b.area_ratio, b.centroid, t.hits)
        out.append({"first_s": round(t.start, 2), "last_s": round(t.end, 2), "best_time_s": round(b.time_s, 2),
                    "hits": t.hits, "max_conf": round(t.max_conf, 3), "score": r.score,
                    "severity": r.severity, "priority": r.priority, "area_m2": ground.mask_area_m2(b.mask),
                    "components": severity.components(r),
                    "cx": round(b.centroid[0], 3), "cy": round(b.centroid[1], 3)})
    timing["severity_s"] = time.perf_counter() - t1
    timing["total_s"] = time.perf_counter() - start
    return {"tracks": out, "frames": frames, "blurry": blurry, "raw": raw, "timing": timing}


def load_ground_truth(path) -> dict:
    """Ground-truth JSON for one video (format documented in eval/README.md)."""
    with open(path) as f:
        gt = json.load(f)
    if "potholes" not in gt:
        raise ValueError(f"{path}: missing 'potholes' list")
    return gt


def paired_videos(videos_dir, gt_dir) -> list:
    """(video_path, gt_path) pairs matched by file stem: road1.mp4 <-> road1.json."""
    videos_dir, gt_dir = Path(videos_dir), Path(gt_dir)
    pairs = []
    for v in sorted(videos_dir.iterdir()):
        if v.suffix.lower() in VIDEO_EXT:
            g = gt_dir / f"{v.stem}.json"
            if g.exists():
                pairs.append((v, g))
    if not pairs:
        raise SystemExit(f"No video/ground-truth pairs found in {videos_dir} and {gt_dir}")
    return pairs


def write_csv(path, rows: list):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("")
        return path
    keys = list(rows[0].keys())
    for r in rows[1:]:
        keys += [k for k in r if k not in keys]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    return path


def markdown_table(rows: list, cols: list = None) -> str:
    if not rows:
        return "(no rows)"
    cols = cols or list(rows[0].keys())
    fmt = lambda v: f"{v:.3f}" if isinstance(v, float) else str(v)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(r.get(c, "")) for c in cols) + " |" for r in rows]
    return "\n".join(lines)


def device_name() -> str:
    return str(config.DEVICE)
