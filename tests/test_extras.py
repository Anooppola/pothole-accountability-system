"""m2 size estimate, privacy blurring, severity calibration and fine-tuning settings."""
import json
import math
import random
import subprocess
import sys

import numpy as np
import pytest

from src import config, privacy, severity
from src.ground import Camera, calibrate, distance_ahead_m, mask_area_m2, pixel_to_ground

W, H = 1280, 720
CAM = Camera(1.3, 10.0, 70.0)


def ground_to_pixel(X, Z, cam=CAM, w=W, h=H):
    """Inverse of pixel_to_ground (test helper)."""
    th = math.radians(cam.pitch_deg)
    # camera coords of road point (X, Y=H, Z)
    y = cam.height_m * math.cos(th) - Z * math.sin(th)
    z = cam.height_m * math.sin(th) + Z * math.cos(th)
    f = cam.focal_px(w)
    return w / 2 + f * X / z, h / 2 + f * y / z


# ---------- bird's-eye size ----------
def test_pixel_ground_round_trip():
    for X, Z in [(0, 3), (0.5, 6), (-1.2, 10)]:
        u, v = ground_to_pixel(X, Z)
        gx, gz = pixel_to_ground(u, v, W, H, CAM)
        assert float(gx) == pytest.approx(X, abs=1e-6) and float(gz) == pytest.approx(Z, abs=1e-6)


def test_above_horizon_is_nan():
    gx, gz = pixel_to_ground(W / 2, 0, W, H, CAM)
    assert np.isnan(gz)


def test_square_pothole_area_is_recovered():
    """A 0.6 m x 0.6 m square on the road, 5 m ahead, drawn in perspective."""
    import cv2
    corners = [ground_to_pixel(x, z) for x, z in [(-0.3, 4.7), (0.3, 4.7), (0.3, 5.3), (-0.3, 5.3)]]
    mask = np.zeros((H, W), np.uint8)
    cv2.fillPoly(mask, [np.array(corners, np.int32)], 1)
    a = mask_area_m2(mask.astype(bool), CAM)
    assert a == pytest.approx(0.36, rel=0.08)
    # the same pixel area far away would be much bigger on the road -> far blobs give larger m2
    assert mask_area_m2(np.zeros((H, W), bool), CAM) is None


def test_too_far_returns_none():
    import cv2
    corners = [ground_to_pixel(x, z) for x, z in [(-1, 40), (1, 40), (1, 45), (-1, 45)]]
    mask = np.zeros((H, W), np.uint8)
    cv2.fillPoly(mask, [np.array(corners, np.int32)], 1)
    assert mask_area_m2(mask.astype(bool), CAM, max_dist_m=25) is None


def test_camera_calibration_recovers_height_and_pitch():
    pts = [(ground_to_pixel(0, d)[1], d) for d in (4.0, 7.0, 12.0)]
    cam = calibrate(pts, W, H, 70.0)
    assert cam.pitch_deg == pytest.approx(10.0, abs=0.2)
    assert cam.height_m == pytest.approx(1.3, abs=0.05)
    assert distance_ahead_m(pts[0][0], H, W, cam) == pytest.approx(4.0, rel=0.03)
    with pytest.raises(ValueError):
        calibrate([(500, 3.0)], W, H, 70.0)


# ---------- privacy ----------
def test_blur_regions_changes_only_the_box():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (200, 300, 3), dtype=np.uint8)
    out = privacy.blur_regions(img, [(100, 50, 60, 40)], pad=0)
    assert not np.array_equal(out[50:90, 100:160], img[50:90, 100:160])
    assert np.array_equal(out[:40], img[:40]) and np.array_equal(out[:, :90], img[:, :90])


def test_blur_skips_the_pothole_itself():
    img = np.random.default_rng(1).integers(0, 255, (200, 300, 3), dtype=np.uint8)
    keep = np.zeros((200, 300), bool)
    keep[40:100, 90:170] = True
    out = privacy.blur_regions(img, [(100, 50, 60, 40)], keep_mask=keep, pad=0)
    assert np.array_equal(out, img)


def test_anonymize_runs_and_can_be_switched_off(monkeypatch):
    img = np.full((360, 640, 3), 120, np.uint8)
    out, n = privacy.anonymize(img)
    assert out.shape == img.shape and n == 0       # nothing to blur on a plain image
    monkeypatch.setattr(config, "PRIVACY_BLUR", False)
    assert privacy.anonymize(img)[1] == 0


# ---------- severity calibration ----------
def test_severity_components_match_score():
    r = severity.SeverityResult(0.02, 0.03, 0.4, 0.8, 5, True, 0.0, "", "")
    comp = severity.components(r)
    assert set(comp) == {"area", "dark", "irregular", "persist"}
    assert all(0 <= v <= 1 for v in comp.values())
    assert severity.weighted_score(comp, {"area": 1, "dark": 0, "irregular": 0, "persist": 0}) == pytest.approx(comp["area"], abs=1e-4)


def test_calibration_recovers_known_weights():
    from eval.calibrate_severity import KEYS, classify, cross_validate, fit
    rng = random.Random(3)
    true = {"area": 0.6, "dark": 0.3, "irregular": 0.05, "persist": 0.05}
    samples = []
    for _ in range(60):
        c = {k: rng.random() for k in KEYS}
        samples.append((c, classify(sum(true[k] * c[k] for k in KEYS), 0.3, 0.55)))
    m = fit(samples, step=0.1, thr_step=0.05)
    assert m["kappa"] > 0.9
    assert m["weights"]["area"] >= 0.4 and m["weights"]["dark"] >= 0.2
    assert cross_validate(samples) > 0.7
    with pytest.raises(ValueError):
        fit([({k: 0.5 for k in KEYS}, "Minor")], step=0.5, thr_step=0.25)


def test_collect_samples_uses_matched_potholes(tmp_path):
    from eval.calibrate_severity import collect_samples
    (tmp_path / "v.json").write_text(json.dumps({"potholes": [{"first_s": 1, "last_s": 2, "severity": "Critical"}]}))
    comp = {"area": 0.9, "dark": 0.5, "irregular": 0.1, "persist": 0.4}
    preds = {"v.mp4": [{"first_s": 1, "last_s": 2, "max_conf": 0.8, "components": comp},
                       {"first_s": 9, "last_s": 9.5, "max_conf": 0.4, "components": comp}]}
    assert collect_samples(tmp_path, preds) == [(comp, "Critical")]


def test_calibrated_config_file_is_loaded(tmp_path):
    """config.py picks up config/severity_calibrated.json when present (checked in a fresh interpreter)."""
    code = ("import json, sys; from pathlib import Path; import src.config as c; "
            "print(json.dumps([c.SEVERITY_WEIGHTS, c.SEVERITY_LEVELS]))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=config.ROOT).stdout
    weights, levels = json.loads(out)
    if config.SEVERITY_CALIBRATION_FILE.exists():
        cal = json.loads(config.SEVERITY_CALIBRATION_FILE.read_text())
        assert weights == cal["weights"] and levels[0][0] == cal["thresholds"][0]
    else:
        assert weights == {"area": 0.55, "dark": 0.20, "irregular": 0.15, "persist": 0.10}


# ---------- fine-tuning ----------
def test_finetune_settings_are_road_friendly():
    import argparse
    sys.path.insert(0, str(config.ROOT / "scripts"))
    import finetune
    a = argparse.Namespace(data="d.yaml", epochs=5, imgsz=640, batch=4, device="cpu", patience=3, seed=0, name="x")
    args = finetune.train_args(a)
    assert args["flipud"] == 0.0 and args["fliplr"] > 0 and args["deterministic"] and args["seed"] == 0
