"""Metrics for the Method-validation section.

Counting / deduplication (per video, against ground-truth unique potholes)
--------------------------------------------------------------------------
Each predicted pothole (track) is matched to the ground-truth pothole whose
visible time interval overlaps it most (intervals widened by `tol_s`, and, when
both sides give a horizontal position `x`, |dx| <= `max_dx`).

  found         ground-truth potholes matched by at least one prediction
  duplicates    extra predictions on an already-matched pothole (double counting)
  false_pos     predictions that match no real pothole
  missed        real potholes with no prediction
  precision     (n_pred - false_pos) / n_pred
  recall        found / n_gt
  dup_rate      duplicates / n_pred
  count_error   n_pred - n_gt   (signed; abs value also reported)

Severity agreement
------------------
Quadratic-weighted Cohen's kappa on the ordinal scale Minor < Moderate < Critical,
plus the 3x3 confusion matrix.
"""
from __future__ import annotations

from statistics import median

LEVELS = ["Minor", "Moderate", "Critical"]


def _overlap(a0, a1, b0, b1, tol):
    return min(a1 + tol, b1 + tol) - max(a0 - tol, b0 - tol)


def match_predictions(preds: list, gts: list, tol_s: float = 0.5, max_dx: float = 0.25) -> list:
    """Return, for each prediction, the index of its matched GT pothole or None."""
    out = []
    for p in preds:
        best, best_ov = None, 0.0
        for gi, g in enumerate(gts):
            ov = _overlap(p["first_s"], p["last_s"], g["first_s"], g["last_s"], tol_s)
            if ov <= 0:
                continue
            if "x" in g and p.get("cx") is not None and abs(g["x"] - p["cx"]) > max_dx:
                continue
            if best is None or ov > best_ov:
                best, best_ov = gi, ov
        out.append(best)
    return out


def counting_metrics(preds: list, gts: list, tol_s: float = 0.5, max_dx: float = 0.25) -> dict:
    assign = match_predictions(preds, gts, tol_s, max_dx)
    per_gt = {}
    for pi, gi in enumerate(assign):
        if gi is not None:
            per_gt.setdefault(gi, []).append(pi)
    n_pred, n_gt = len(preds), len(gts)
    found = len(per_gt)
    duplicates = sum(len(v) - 1 for v in per_gt.values())
    false_pos = sum(1 for a in assign if a is None)
    return {
        "n_gt": n_gt, "n_pred": n_pred, "found": found, "missed": n_gt - found,
        "duplicates": duplicates, "false_pos": false_pos,
        "precision": (n_pred - false_pos) / n_pred if n_pred else (1.0 if n_gt == 0 else 0.0),
        "recall": found / n_gt if n_gt else 1.0,
        "dup_rate": duplicates / n_pred if n_pred else 0.0,
        "count_error": n_pred - n_gt, "abs_count_error": abs(n_pred - n_gt),
        "_assign": assign, "_per_gt": per_gt,
    }


def gt_severity(g: dict) -> str | None:
    """A GT pothole's severity: 'severity', or the median of 'raters' (ordinal)."""
    if g.get("severity") in LEVELS:
        return g["severity"]
    raters = [r for r in g.get("raters", []) if r in LEVELS]
    if not raters:
        return None
    # median rating; a tie between two levels rounds up to the more severe one
    return LEVELS[int(median(LEVELS.index(r) for r in raters) + 0.5)]


def severity_pairs(preds: list, gts: list, counting: dict) -> list:
    """(gt_level, predicted_level) for every found pothole that has a GT severity.
    When a pothole was predicted more than once, the most confident prediction is used."""
    pairs = []
    for gi, pis in counting["_per_gt"].items():
        g = gt_severity(gts[gi])
        if g is None:
            continue
        p = max((preds[i] for i in pis), key=lambda x: x.get("max_conf", 0))
        if p.get("severity") in LEVELS:          # trackers without severity are skipped
            pairs.append((g, p["severity"]))
    return pairs


def confusion(pairs: list) -> list:
    m = [[0] * len(LEVELS) for _ in LEVELS]
    for a, b in pairs:
        m[LEVELS.index(a)][LEVELS.index(b)] += 1
    return m


def weighted_kappa(pairs: list, weights: str = "quadratic") -> float | None:
    """Cohen's kappa with linear or quadratic weights. None if undefined (no pairs / no variance)."""
    if not pairs:
        return None
    k = len(LEVELS)
    obs = confusion(pairs)
    n = len(pairs)
    rows = [sum(obs[i]) for i in range(k)]
    cols = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    w = lambda i, j: ((i - j) ** 2 if weights == "quadratic" else abs(i - j)) / ((k - 1) ** 2 if weights == "quadratic" else (k - 1))
    o = sum(w(i, j) * obs[i][j] for i in range(k) for j in range(k)) / n
    e = sum(w(i, j) * rows[i] * cols[j] for i in range(k) for j in range(k)) / (n * n)
    if e == 0:
        return 1.0 if o == 0 else None
    return 1 - o / e


def inter_rater_kappa(gts: list) -> float | None:
    """Agreement between the first two human raters (to report alongside system-vs-human)."""
    pairs = [(g["raters"][0], g["raters"][1]) for g in gts
             if len(g.get("raters", [])) >= 2 and g["raters"][0] in LEVELS and g["raters"][1] in LEVELS]
    return weighted_kappa(pairs)


def summarize(rows: list) -> dict:
    """Pool per-video counting rows into dataset-level numbers (micro-averaged)."""
    tot = {k: sum(r[k] for r in rows) for k in ("n_gt", "n_pred", "found", "missed", "duplicates", "false_pos")}
    n_pred, n_gt = tot["n_pred"], tot["n_gt"]
    tot.update({
        "precision": (n_pred - tot["false_pos"]) / n_pred if n_pred else 0.0,
        "recall": tot["found"] / n_gt if n_gt else 0.0,
        "dup_rate": tot["duplicates"] / n_pred if n_pred else 0.0,
        "mean_abs_count_error": sum(r["abs_count_error"] for r in rows) / len(rows) if rows else 0.0,
    })
    return tot
