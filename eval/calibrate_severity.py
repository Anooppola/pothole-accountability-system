"""Learn the severity weights and the Minor / Moderate / Critical cut-offs from human labels.

Step 1 - run the method on your labelled videos (this saves every pothole's cues):
    python -m eval.evaluate --videos data/eval/videos --gt data/eval/gt --out results/
Step 2 - calibrate:
    python -m eval.calibrate_severity --gt data/eval/gt --predictions results/predictions.json [--write]

The score is S = w_area*area + w_dark*dark + w_irregular*irregular + w_persist*persist
(weights >= 0, summing to 1). A grid search picks the weights and two cut-offs that give
the highest quadratic-weighted kappa against the human (median) label. 5-fold
cross-validation reports how well the fitted values work on potholes they were NOT
fitted on - report that number in the paper, not the training kappa.

--write saves config/severity_calibrated.json, which src/config.py loads automatically.
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
from pathlib import Path

from src import config

from . import metrics
from .common import load_ground_truth, write_csv

KEYS = ("area", "dark", "irregular", "persist")


def collect_samples(gt_dir, predictions: dict, tol_s: float = 0.5) -> list:
    """(components, human_level) for each ground-truth pothole that was detected."""
    samples = []
    for video, preds in predictions.items():
        g = Path(gt_dir) / f"{Path(video).stem}.json"
        if not g.exists():
            continue
        gts = load_ground_truth(g)["potholes"]
        c = metrics.counting_metrics(preds, gts, tol_s)
        for gi, pis in c["_per_gt"].items():
            level = metrics.gt_severity(gts[gi])
            p = max((preds[i] for i in pis), key=lambda x: x.get("max_conf", 0))
            if level and p.get("components"):
                samples.append((p["components"], level))
    return samples


def weight_grid(step: float = 0.05):
    n = round(1 / step)
    for a in range(n + 1):
        for b in range(n + 1 - a):
            for c in range(n + 1 - a - b):
                d = n - a - b - c
                yield dict(zip(KEYS, (a / n, b / n, c / n, d / n)))


def classify(score: float, t1: float, t2: float) -> str:
    return "Minor" if score < t1 else "Moderate" if score < t2 else "Critical"


def kappa_for(samples, weights, t1, t2) -> float:
    pairs = [(lvl, classify(sum(weights[k] * comp[k] for k in KEYS), t1, t2)) for comp, lvl in samples]
    k = metrics.weighted_kappa(pairs)
    return -1.0 if k is None else k


def fit(samples, step: float = 0.05, thr_step: float = 0.025) -> dict:
    if len({lvl for _, lvl in samples}) < 2:
        raise ValueError("Could not fit: need samples covering at least two severity levels")
    thresholds = [round(i * thr_step, 4) for i in range(1, round(1 / thr_step))]
    best = None
    for w in weight_grid(step):
        scores = [sum(w[k] * comp[k] for k in KEYS) for comp, _ in samples]
        levels = [lvl for _, lvl in samples]
        for t1, t2 in itertools.combinations(thresholds, 2):
            pairs = [(l, classify(s, t1, t2)) for s, l in zip(scores, levels)]
            k = metrics.weighted_kappa(pairs)
            if k is not None and (best is None or k > best["kappa"] + 1e-12):
                best = {"weights": w, "thresholds": [t1, t2], "kappa": k}
    if best is None:
        raise ValueError("Could not fit: need samples covering at least two severity levels")
    return best


def cross_validate(samples, folds: int = 5, seed: int = 0, step: float = 0.1) -> float | None:
    """Mean held-out kappa (coarser grid for speed)."""
    if len(samples) < folds * 2:
        return None
    idx = list(range(len(samples)))
    random.Random(seed).shuffle(idx)
    pairs = []
    for f in range(folds):
        test = set(idx[f::folds])
        train = [samples[i] for i in idx if i not in test]
        try:
            m = fit(train, step=step, thr_step=0.05)
        except ValueError:
            continue
        for i in test:
            comp, lvl = samples[i]
            s = sum(m["weights"][k] * comp[k] for k in KEYS)
            pairs.append((lvl, classify(s, *m["thresholds"])))
    return metrics.weighted_kappa(pairs)


def baseline_kappa(samples) -> float:
    cuts = [u for u, _ in config.SEVERITY_LEVELS[:2]]
    return kappa_for(samples, config.SEVERITY_WEIGHTS, *cuts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--predictions", required=True, help="results/predictions.json from eval.evaluate")
    ap.add_argument("--out", default="results")
    ap.add_argument("--write", action="store_true", help="save config/severity_calibrated.json")
    args = ap.parse_args()

    preds = json.loads(Path(args.predictions).read_text())
    samples = collect_samples(args.gt, preds)
    print(f"{len(samples)} detected potholes with human severity labels")
    if len(samples) < 20:
        print("Warning: fewer than 20 labelled potholes - the fit will not be reliable.")
    base = baseline_kappa(samples)
    best = fit(samples)
    cv = cross_validate(samples)
    row = {"n": len(samples), "kappa_hand_set": round(base, 3), "kappa_fitted_train": round(best["kappa"], 3),
           "kappa_fitted_5fold_cv": None if cv is None else round(cv, 3),
           **{f"w_{k}": v for k, v in best["weights"].items()},
           "cut_minor_moderate": best["thresholds"][0], "cut_moderate_critical": best["thresholds"][1]}
    write_csv(Path(args.out) / "severity_calibration.csv", [row])
    for k, v in row.items():
        print(f"  {k:<24} {v}")
    if args.write:
        config.SEVERITY_CALIBRATION_FILE.write_text(json.dumps(
            {"weights": best["weights"], "thresholds": best["thresholds"], "n_samples": len(samples),
             "kappa_train": best["kappa"], "kappa_cv": cv}, indent=2))
        print(f"Saved {config.SEVERITY_CALIBRATION_FILE} (delete it to go back to the hand-set values)")


if __name__ == "__main__":
    main()
