"""Ablation study: switch off one step of the method at a time and measure the effect.

    python -m eval.ablation --videos data/eval/videos --gt data/eval/gt --out results/

Variants
  full             the complete method
  no_blur_filter   keep blurry frames
  no_sky_filter    keep detections in the top part of the frame (sky / buildings)
  no_overlap_nms   keep overlapping masks of the same pothole
  no_appearance    tracking and merging ignore colour-histogram similarity
  no_track_merge   do not merge tracks of the same pothole seen twice
  no_hit_filter    keep tracks seen only once with low confidence

Writes results/ablation.csv (one pooled row per variant).
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from pathlib import Path

from src import config, detector, tracker

from .common import markdown_table, paired_videos, write_csv
from .evaluate import evaluate


@contextmanager
def patched(obj, **values):
    old = {k: getattr(obj, k) for k in values}
    for k, v in values.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(obj, k, v)


@contextmanager
def variant(name: str):
    """Temporarily switch off one component (everything is restored afterwards)."""
    if name == "full":
        yield
    elif name == "no_blur_filter":
        with patched(config, BLUR_THRESHOLD=-1.0):
            yield
    elif name == "no_sky_filter":
        with patched(config, ROI_TOP=0.0):
            yield
    elif name == "no_overlap_nms":
        with patched(detector, remove_overlaps=lambda dets, contain=0.6: dets):
            yield
    elif name == "no_appearance":
        with patched(config, TRACK_HIST_SIM=-1.0, MERGE_HIST_SIM=-1.0):
            yield
    elif name == "no_track_merge":
        with patched(tracker, merge_tracks=lambda tracks: tracks):
            yield
    elif name == "no_hit_filter":
        with patched(config, MIN_HITS=1):
            yield
    else:
        raise ValueError(f"Unknown variant {name}")


VARIANTS = ["full", "no_blur_filter", "no_sky_filter", "no_overlap_nms",
            "no_appearance", "no_track_merge", "no_hit_filter"]


def run_ablation(pairs, variants=VARIANTS, sample_fps=None, conf=None, tol_s=0.5):
    rows = []
    for name in variants:
        with variant(name):
            _, summary, _, _ = evaluate(pairs, sample_fps, conf, tol_s, label=name)
        rows.append(summary)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--variants", nargs="*", default=VARIANTS)
    ap.add_argument("--fps", type=float, default=None)
    ap.add_argument("--conf", type=float, default=None)
    args = ap.parse_args()
    rows = run_ablation(paired_videos(args.videos, args.gt), args.variants, args.fps, args.conf)
    write_csv(Path(args.out) / "ablation.csv", rows)
    print(markdown_table(rows, ["config", "n_gt", "n_pred", "precision", "recall", "dup_rate",
                                "mean_abs_count_error", "kappa_quadratic", "fps_end_to_end"]))


if __name__ == "__main__":
    main()
