"""Counting, deduplication, severity and speed evaluation on labelled videos.

    python -m eval.evaluate --videos data/eval/videos --gt data/eval/gt --out results/

Writes
  results/counting_per_video.csv   one row per video
  results/counting_summary.csv     pooled numbers for the paper
  results/severity_confusion.csv   3x3 matrix (rows = human, cols = system)
  results/predictions.json         every predicted pothole (for later analysis)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import metrics
from .common import device_name, load_ground_truth, markdown_table, paired_videos, run_tracks, write_csv


def evaluate(pairs, sample_fps=None, conf=None, tol_s=0.5, label="ours", runner=None):
    """Evaluate one configuration. `runner(video_path)` -> run_tracks-style dict."""
    runner = runner or (lambda v: run_tracks(v, sample_fps, conf))
    per_video, all_pairs, all_gts, predictions = [], [], [], {}
    for v, g in pairs:
        gt = load_ground_truth(g)
        res = runner(v)
        c = metrics.counting_metrics(res["tracks"], gt["potholes"], tol_s)
        all_pairs += metrics.severity_pairs(res["tracks"], gt["potholes"], c)
        all_gts += gt["potholes"]
        t = res["timing"]
        per_video.append({
            "config": label, "video": v.name,
            **{k: val for k, val in c.items() if not k.startswith("_")},
            "frames": res["frames"], "blurry_skipped": res["blurry"], "raw_detections": res["raw"],
            "total_s": round(t["total_s"], 2),
            "fps_end_to_end": round(res["frames"] / t["total_s"], 2) if t["total_s"] else 0.0,
            "fps_detector": round(res["frames"] / t["detect_s"], 2) if t.get("detect_s") else 0.0,
        })
        predictions[v.name] = res["tracks"]
    summary = {"config": label, **metrics.summarize(per_video)}
    summary["severity_pairs"] = len(all_pairs)
    summary["kappa_quadratic"] = metrics.weighted_kappa(all_pairs)
    summary["kappa_linear"] = metrics.weighted_kappa(all_pairs, "linear")
    summary["exact_severity_agreement"] = (sum(a == b for a, b in all_pairs) / len(all_pairs)) if all_pairs else None
    summary["inter_rater_kappa"] = metrics.inter_rater_kappa(all_gts)
    frames = sum(r["frames"] for r in per_video)
    secs = sum(r["total_s"] for r in per_video)
    summary["fps_end_to_end"] = round(frames / secs, 2) if secs else 0.0
    summary["device"] = device_name()
    return per_video, summary, all_pairs, predictions


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--fps", type=float, default=None, help="sampling rate (default from config)")
    ap.add_argument("--conf", type=float, default=None)
    ap.add_argument("--tol", type=float, default=0.5, help="time tolerance (s) when matching to ground truth")
    args = ap.parse_args()

    out = Path(args.out)
    per_video, summary, pairs, preds = evaluate(paired_videos(args.videos, args.gt), args.fps, args.conf, args.tol)
    write_csv(out / "counting_per_video.csv", per_video)
    write_csv(out / "counting_summary.csv", [summary])
    m = metrics.confusion(pairs)
    write_csv(out / "severity_confusion.csv",
              [{"human \\ system": lvl, **dict(zip(metrics.LEVELS, row))} for lvl, row in zip(metrics.LEVELS, m)])
    (out / "predictions.json").write_text(json.dumps(preds, indent=1))

    print(markdown_table(per_video, ["video", "n_gt", "n_pred", "found", "duplicates", "false_pos",
                                     "missed", "precision", "recall", "fps_end_to_end"]))
    print()
    print(markdown_table([summary], ["n_gt", "n_pred", "precision", "recall", "dup_rate",
                                     "mean_abs_count_error", "kappa_quadratic", "inter_rater_kappa",
                                     "fps_end_to_end", "device"]))
    print(f"\nTables written to {out}/")


if __name__ == "__main__":
    main()
