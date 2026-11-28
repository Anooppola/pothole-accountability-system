"""Calibrate the camera for the m2 size estimate (src/ground.py). Do this once per phone mounting.

1. Park on a straight, flat road with the phone mounted exactly as when recording.
2. Take a frame (or a photo with the same camera settings) that shows two road points straight
   ahead whose distance from the lens you measure with a tape, e.g. the start and end of a lane
   marking at 4 m and 10 m.
3. Note the image row (y pixel) of each point, e.g. by opening the frame in any image editor.
4. Run:
     python scripts/calibrate_camera.py --image frame.jpg --point 610 4.0 --point 455 10.0 --hfov 70

It prints CAMERA_HEIGHT_M and CAMERA_PITCH_DEG to put in .env (or src/config.py), and
checks the result by predicting the distance of each point again.
"""
import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.ground import calibrate, distance_ahead_m  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", help="frame from the camera (gives the image size)")
    ap.add_argument("--size", nargs=2, type=int, metavar=("W", "H"), help="image size if no --image")
    ap.add_argument("--point", nargs=2, type=float, action="append", metavar=("ROW_PX", "DIST_M"), required=True)
    ap.add_argument("--hfov", type=float, default=70.0, help="horizontal field of view in degrees")
    a = ap.parse_args()
    if a.image:
        img = cv2.imread(a.image)
        if img is None:
            raise SystemExit(f"Could not read {a.image}")
        h, w = img.shape[:2]
    elif a.size:
        w, h = a.size
    else:
        raise SystemExit("Give --image or --size")
    cam = calibrate([tuple(p) for p in a.point], w, h, a.hfov)
    print(f"CAMERA_HEIGHT_M={cam.height_m}\nCAMERA_PITCH_DEG={cam.pitch_deg}\nCAMERA_HFOV_DEG={cam.hfov_deg}\n")
    for row, dist in a.point:
        est = distance_ahead_m(row, h, w, cam)
        print(f"row {row:.0f}: measured {dist:.2f} m, model {est:.2f} m")


if __name__ == "__main__":
    main()
