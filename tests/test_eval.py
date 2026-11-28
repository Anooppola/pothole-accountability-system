"""Evaluation metrics, ablation switches and a smoke run of the evaluation scripts."""
import json

import cv2
import numpy as np
import pytest

from eval import ablation, metrics
from eval.common import paired_videos
from eval.evaluate import evaluate
from src import config, detector, tracker

GT = [
    {"id": "G1", "first_s": 1.0, "last_s": 3.0, "severity": "Minor"},
    {"id": "G2", "first_s": 6.0, "last_s": 8.0, "severity": "Critical"},
    {"id": "G3", "first_s": 12.0, "last_s": 13.0, "raters": ["Moderate", "Critical"]},
]


def pred(a, b, sev="Minor", conf=0.6, cx=None):
    return {"first_s": a, "last_s": b, "severity": sev, "max_conf": conf, "cx": cx}


def test_perfect_predictions():
    preds = [pred(1, 3, "Minor"), pred(6, 8, "Critical"), pred(12, 13, "Critical")]
    c = metrics.counting_metrics(preds, GT)
    assert (c["found"], c["duplicates"], c["false_pos"], c["missed"]) == (3, 0, 0, 0)
    assert c["precision"] == 1 and c["recall"] == 1 and c["count_error"] == 0
    pairs = metrics.severity_pairs(preds, GT, c)
    assert metrics.weighted_kappa(pairs) == pytest.approx(1.0)


def test_duplicate_false_positive_and_miss():
    preds = [pred(1, 1.5), pred(2.5, 3, conf=0.9), pred(20, 21)]   # G1 twice, one ghost, G2+G3 missed
    c = metrics.counting_metrics(preds, GT)
    assert (c["found"], c["duplicates"], c["false_pos"], c["missed"]) == (1, 1, 1, 2)
    assert c["precision"] == pytest.approx(2 / 3)
    assert c["recall"] == pytest.approx(1 / 3)
    assert c["dup_rate"] == pytest.approx(1 / 3)
    assert c["count_error"] == 0           # same count, but wrong potholes -> why count alone is not enough


def test_horizontal_position_separates_side_by_side_potholes():
    gts = [{"first_s": 1, "last_s": 3, "x": 0.2}, {"first_s": 1, "last_s": 3, "x": 0.8}]
    c = metrics.counting_metrics([pred(1, 3, cx=0.25), pred(1, 3, cx=0.75)], gts)
    assert c["found"] == 2 and c["duplicates"] == 0


def test_tolerance_window():
    assert metrics.counting_metrics([pred(3.4, 3.4)], GT[:1], tol_s=0.5)["found"] == 1
    assert metrics.counting_metrics([pred(3.4, 3.4)], GT[:1], tol_s=0.1)["found"] == 0


def test_empty_cases():
    assert metrics.counting_metrics([], [])["precision"] == 1.0
    c = metrics.counting_metrics([], GT)
    assert c["recall"] == 0 and c["missed"] == 3
    assert metrics.weighted_kappa([]) is None


def test_rater_median_and_kappa_values():
    assert metrics.gt_severity({"raters": ["Minor", "Moderate", "Moderate"]}) == "Moderate"
    assert metrics.gt_severity({"raters": ["Moderate", "Critical"]}) == "Critical"   # tie -> more severe
    assert metrics.gt_severity({}) is None
    # one-level disagreement is penalised less than a two-level one
    near = [("Minor", "Minor"), ("Moderate", "Critical"), ("Critical", "Critical"), ("Minor", "Moderate")]
    far = [("Minor", "Minor"), ("Moderate", "Moderate"), ("Critical", "Minor"), ("Minor", "Critical")]
    assert metrics.weighted_kappa(near) > metrics.weighted_kappa(far)
    assert metrics.inter_rater_kappa([{"raters": ["Minor", "Minor"]}, {"raters": ["Critical", "Critical"]}]) == pytest.approx(1.0)


def test_summarize_pools_videos():
    rows = [metrics.counting_metrics([pred(1, 3)], GT[:1]), metrics.counting_metrics([], GT[1:2])]
    s = metrics.summarize(rows)
    assert s["n_gt"] == 2 and s["found"] == 1 and s["recall"] == 0.5 and s["mean_abs_count_error"] == 0.5


def test_ablation_variants_restore_settings():
    before = (config.BLUR_THRESHOLD, config.ROI_TOP, config.TRACK_HIST_SIM, config.MIN_HITS,
              detector.remove_overlaps, tracker.merge_tracks)
    for v in ablation.VARIANTS:
        with ablation.variant(v):
            pass
    with ablation.variant("no_track_merge"):
        assert tracker.merge_tracks(["a", "b"]) == ["a", "b"]
    assert before == (config.BLUR_THRESHOLD, config.ROI_TOP, config.TRACK_HIST_SIM, config.MIN_HITS,
                      detector.remove_overlaps, tracker.merge_tracks)
    with pytest.raises(ValueError):
        with ablation.variant("nonsense"):
            pass


def test_evaluate_smoke_on_plain_road(tmp_path):
    """Runs the real model on a 3 s synthetic road with no potholes (ground truth: none)."""
    vids, gts = tmp_path / "videos", tmp_path / "gt"
    vids.mkdir()
    gts.mkdir()
    w = cv2.VideoWriter(str(vids / "plain.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (640, 360))
    rng = np.random.default_rng(1)
    for _ in range(30):
        w.write(np.clip(rng.normal(110, 25, (360, 640, 3)), 0, 255).astype(np.uint8))
    w.release()
    (gts / "plain.json").write_text(json.dumps({"video": "plain.mp4", "potholes": []}))
    per_video, summary, _, _ = evaluate(paired_videos(vids, gts))
    assert per_video[0]["n_gt"] == 0 and per_video[0]["frames"] + per_video[0]["blurry_skipped"] >= 5
    assert summary["fps_end_to_end"] >= 0
