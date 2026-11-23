"""Bird's-eye (inverse perspective) size estimate: pothole area in square metres.

A flat road and a pinhole camera are assumed:
    camera height H above the road, tilted down by `pitch`, horizontal field of view `hfov`.
A pixel (u, v) is turned into a ray, the ray is intersected with the road plane, and
the pothole outline is measured on the road in metres (shoelace formula).

Camera coordinates: x right, y down, z forward.  World: X right, Y down, Z forward
(horizontal), road plane Y = H.  With pitch theta:
    Y = y cos(theta) + z sin(theta),   Z = z cos(theta) - y sin(theta)

Limits: flat-road assumption; error grows with distance and with wrong camera
height / pitch, so calibrate once per mounting (scripts/calibrate_camera.py).
This is an APPROXIMATE area, not a survey measurement.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from . import config


@dataclass
class Camera:
    height_m: float
    pitch_deg: float
    hfov_deg: float

    @classmethod
    def from_config(cls) -> "Camera":
        return cls(config.CAMERA_HEIGHT_M, config.CAMERA_PITCH_DEG, config.CAMERA_HFOV_DEG)

    def focal_px(self, width: int) -> float:
        return (width / 2) / math.tan(math.radians(self.hfov_deg) / 2)


def pixel_to_ground(u, v, width: int, height: int, cam: Camera):
    """Road-plane coordinates (X right, Z forward, metres) of pixel (u, v); NaN above the horizon."""
    u = np.asarray(u, dtype=float)
    v = np.asarray(v, dtype=float)
    f = cam.focal_px(width)
    xn, yn = (u - width / 2) / f, (v - height / 2) / f
    th = math.radians(cam.pitch_deg)
    denom = yn * math.cos(th) + math.sin(th)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(denom > 1e-6, cam.height_m / denom, np.nan)
    return t * xn, t * (math.cos(th) - yn * math.sin(th))


def polygon_area_m2(points_px: np.ndarray, width: int, height: int, cam: Camera) -> float | None:
    """Area on the road of a polygon given in pixels (N x 2)."""
    if len(points_px) < 3:
        return None
    X, Z = pixel_to_ground(points_px[:, 0], points_px[:, 1], width, height, cam)
    if np.isnan(X).any() or np.isnan(Z).any():
        return None
    return float(0.5 * abs(np.dot(X, np.roll(Z, 1)) - np.dot(Z, np.roll(X, 1))))


def mask_area_m2(mask: np.ndarray, cam: Camera = None, max_dist_m: float = None) -> float | None:
    """Approximate road area of a segmentation mask in m2 (None if it cannot be estimated,
    e.g. part of the mask is above the horizon or farther than `max_dist_m`)."""
    if mask is None or not mask.any():
        return None
    cam = cam or Camera.from_config()
    max_dist_m = config.GROUND_MAX_DIST_M if max_dist_m is None else max_dist_m
    h, w = mask.shape[:2]
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    total = 0.0
    for c in contours:
        pts = c.reshape(-1, 2).astype(float)
        a = polygon_area_m2(pts, w, h, cam)
        if a is None:
            return None
        _, Z = pixel_to_ground(pts[:, 0], pts[:, 1], w, h, cam)
        if np.nanmax(Z) > max_dist_m:
            return None
        total += a
    return round(total, 3)


def distance_ahead_m(v: float, height: int, width: int, cam: Camera = None) -> float | None:
    """Distance along the road to image row v (centre column)."""
    cam = cam or Camera.from_config()
    _, Z = pixel_to_ground(width / 2, v, width, height, cam)
    return None if np.isnan(Z) else float(Z)


def calibrate(rows_and_distances: list, width: int, height: int, hfov_deg: float):
    """Find camera height and pitch from >= 2 image rows whose road distance is known
    (e.g. the near and far end of a lane marking, measured with a tape).

    rows_and_distances: [(v_pixel, distance_m), ...]
    Returns Camera with the best least-squares fit.
    """
    if len(rows_and_distances) < 2:
        raise ValueError("Need at least two (row, distance) pairs")
    best = None
    for pitch10 in range(0, 451):                 # 0.0 .. 45.0 degrees
        pitch = pitch10 / 10
        cam = Camera(1.0, pitch, hfov_deg)
        z1 = []
        for v, _ in rows_and_distances:           # distance for a 1 m camera height
            _, z = pixel_to_ground(width / 2, v, width, height, cam)
            z1.append(float(z))
        if any(math.isnan(z) or z <= 0 for z in z1):
            continue
        d = [dist for _, dist in rows_and_distances]
        h = sum(a * b for a, b in zip(z1, d)) / sum(a * a for a in z1)   # least squares scale
        err = sum((h * a - b) ** 2 for a, b in zip(z1, d))
        if best is None or err < best[0]:
            best = (err, Camera(round(h, 3), pitch, hfov_deg))
    if best is None:
        raise ValueError("No camera pitch fits these points (are the rows below the horizon?)")
    return best[1]
