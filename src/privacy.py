"""Blur faces and vehicle number plates before an image is saved or shared.

Uses the Haar-cascade detectors shipped with OpenCV (no download, runs on CPU).
They are fast but not perfect: small, side-on or night-time faces/plates can be
missed, so this lowers - but does not remove - the privacy risk. A stronger
detector can be dropped in by replacing `find_regions`.

Regions that mostly overlap the pothole mask are never blurred, so the evidence
itself stays visible.
"""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from . import config

CASCADES = {
    "face": ["haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"],
    "plate": ["haarcascade_russian_plate_number.xml", "haarcascade_license_plate_rus_16stages.xml"],
}


@lru_cache(maxsize=None)
def _cascade(name: str):
    c = cv2.CascadeClassifier(cv2.data.haarcascades + name)
    if c.empty():
        raise RuntimeError(f"Could not load OpenCV cascade {name}")
    return c


def find_regions(image: np.ndarray) -> list:
    """Boxes (x, y, w, h) of likely faces and number plates."""
    h, w = image.shape[:2]
    scale = 960 / w if w > 960 else 1.0            # detect on a smaller copy for speed
    small = cv2.resize(image, (int(w * scale), int(h * scale))) if scale < 1 else image
    gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
    boxes = []
    for kind, names in CASCADES.items():
        min_size = (20, 20) if kind == "face" else (30, 10)
        for n in names:
            for (x, y, bw, bh) in _cascade(n).detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=min_size):
                boxes.append(tuple(int(round(v / scale)) for v in (x, y, bw, bh)))
    return boxes


def blur_regions(image: np.ndarray, boxes: list, keep_mask: np.ndarray = None, pad: float = 0.15) -> np.ndarray:
    """Return a copy with every box strongly blurred (pixelated + Gaussian)."""
    out = image.copy()
    H, W = out.shape[:2]
    for (x, y, w, h) in boxes:
        px, py = int(w * pad), int(h * pad)
        x1, y1, x2, y2 = max(0, x - px), max(0, y - py), min(W, x + w + px), min(H, y + h + py)
        if x2 <= x1 or y2 <= y1:
            continue
        if keep_mask is not None and keep_mask[y1:y2, x1:x2].mean() > 0.5:
            continue  # this is the pothole itself
        roi = out[y1:y2, x1:x2]
        small = cv2.resize(roi, (max(1, (x2 - x1) // 12), max(1, (y2 - y1) // 12)), interpolation=cv2.INTER_LINEAR)
        roi = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
        out[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (0, 0), max(2, (x2 - x1) / 10))
    return out


def anonymize(image: np.ndarray, keep_mask: np.ndarray = None) -> tuple:
    """Blur faces/plates if PRIVACY_BLUR is on. Returns (image, number_of_regions_blurred)."""
    if not config.PRIVACY_BLUR or image is None:
        return image, 0
    boxes = find_regions(image)
    return blur_regions(image, boxes, keep_mask), len(boxes)


def anonymize_file(path) -> int:
    """Blur a saved image file in place (used for citizen uploads). Returns regions blurred."""
    img = cv2.imread(str(path))
    if img is None:
        return 0
    out, n = anonymize(img)
    if n:
        cv2.imwrite(str(path), out)
    return n
