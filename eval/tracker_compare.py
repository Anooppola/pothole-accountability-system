"""Compare our tracker + deduplication with the standard ByteTrack and BoT-SORT trackers.

    python -m eval.tracker_compare --videos data/eval/videos --gt data/eval/gt --out results/ [--fps 2 5 10]

All methods use the same model, the same sampled frames, the same confidence
threshold, the same mask-area / sky-region filters and the same minimum-hits
rule, so only the association step differs. ByteTrack and BoT-SORT were built
for 25-30 fps video, so the comparison is repeated at several sampling rates.

Writes results/tracker_comparison.csv.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2
import numpy as np

from src import config, detector, video

from .common import markdown_table, paired_videos, run_tracks, write_csv
from .evaluate import evaluate

ULTRA_TRACKERS = {"bytetrack": "bytetrack.yaml", "botsort": "botsort.yaml"}


def _filtered(result, h, w):
    """Same filters as src/detector.py: mask polygon, minimum area, sky region."""
    out = []
    if result.boxes is None or result.boxes.id is None or result.masks is None:
        return out
    for i, box in enumerate(result.boxes):
        poly = result.masks.xy[i]
        if poly is None or len(poly) < 3:
            continue
        mask = np.zeros((h, w), np.uint8)
        cv2.fillPoly(mask, [poly.astype(np.int32)], 1)
        area = mask.sum() / (h * w)
        if area < config.MIN_MASK_AREA:
            continue
        ys, xs = np.nonzero(mask)
        cx, cy = xs.mean() / w, ys.mean() / h
        if cy < config.ROI_TOP:
            continue
        out.append((int(box.id[0]), float(box.conf[0]), float(cx), float(cy)))
    return out


def run_ultralytics_tracker(video_path, tracker_cfg: str, sample_fps=None, conf=None) -> dict:
    """Run a built-in Ultralytics tracker on the sampled frames; one ID = one pothole."""
    from ultralytics import YOLO

    model = YOLO(detector.ensure_model())          # fresh model -> fresh tracker state
    conf = config.CONF_THRESHOLD if conf is None else conf
    model.predict(np.zeros((config.IMG_SIZE, config.IMG_SIZE, 3), np.uint8), imgsz=config.IMG_SIZE,
                  device=config.DEVICE, verbose=False)   # warm-up, same as for our method
    tracks, frames, blurry = {}, 0, 0
    start = time.perf_counter()
    detect_s = 0.0
    for time_s, frame, is_blurry in video.sample_frames(video_path, sample_fps):
        if is_blurry:
            blurry += 1
            continue
        h, w = frame.shape[:2]
        t0 = time.perf_counter()
        res = model.track(frame, persist=True, tracker=tracker_cfg, conf=conf, iou=0.5,
                          imgsz=config.IMG_SIZE, device=config.DEVICE, verbose=False)[0]
        detect_s += time.perf_counter() - t0
        frames += 1
        for tid, c, cx, cy in _filtered(res, h, w):
            t = tracks.setdefault(tid, {"times": [], "confs": [], "cx": cx})
            t["times"].append(time_s)
            t["confs"].append(c)
    out = []
    for t in tracks.values():
        hits, mc = len(t["times"]), max(t["confs"])
        if hits >= config.MIN_HITS or mc >= config.SINGLE_HIT_CONF:
            out.append({"first_s": min(t["times"]), "last_s": max(t["times"]), "hits": hits,
                        "max_conf": mc, "cx": t["cx"], "severity": None, "score": None})
    out.sort(key=lambda t: t["first_s"])
    total = time.perf_counter() - start
    return {"tracks": out, "frames": frames, "blurry": blurry, "raw": None,
            "timing": {"total_s": total, "detect_s": detect_s}}


def compare(pairs, fps_list=(None,), conf=None, tol_s=0.5):
    rows = []
    for fps in fps_list:
        tag = f"@{fps or config.SAMPLE_FPS:g}fps"
        _, s, _, _ = evaluate(pairs, fps, conf, tol_s, label="ours" + tag,
                              runner=lambda v: run_tracks(v, fps, conf))
        rows.append({**s, "tracker": "ours", "sample_fps": fps or config.SAMPLE_FPS})
        for name, cfg in ULTRA_TRACKERS.items():
            _, s, _, _ = evaluate(pairs, fps, conf, tol_s, label=name + tag,
                                  runner=lambda v, cfg=cfg: run_ultralytics_tracker(v, cfg, fps, conf))
            s.update(kappa_quadratic=None, kappa_linear=None, exact_severity_agreement=None, severity_pairs=0)
            rows.append({**s, "tracker": name, "sample_fps": fps or config.SAMPLE_FPS})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--fps", type=float, nargs="*", default=[None], help="sampling rates to test, e.g. 2 5 10")
    ap.add_argument("--conf", type=float, default=None)
    args = ap.parse_args()
    rows = compare(paired_videos(args.videos, args.gt), args.fps, args.conf)
    write_csv(Path(args.out) / "tracker_comparison.csv", rows)
    print(markdown_table(rows, ["tracker", "sample_fps", "n_gt", "n_pred", "precision", "recall",
                                "dup_rate", "mean_abs_count_error", "fps_end_to_end"]))


if __name__ == "__main__":
    main()
