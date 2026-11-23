"""Process a video from the command line (no web page needed).

Usage:
    python -m src.cli path/to/video.mp4 [--no-telegram] [--fps 2] [--conf 0.25]
                      [--gps track.gpx|track.csv] [--gps-offset 0]

Without --gps, the location stamp inside the video file is used if there is one.
"""
import argparse
import shutil
import uuid
from pathlib import Path

from . import config, db, matching
from .geotag import geotag_video
from .pipeline import process_video


def main():
    ap = argparse.ArgumentParser(description="Detect and rate potholes in a road video.")
    ap.add_argument("video")
    ap.add_argument("--no-telegram", action="store_true", help="do not send Telegram alerts")
    ap.add_argument("--fps", type=float, default=None, help=f"frames per second to analyse (default {config.SAMPLE_FPS})")
    ap.add_argument("--conf", type=float, default=None, help=f"detection confidence (default {config.CONF_THRESHOLD})")
    ap.add_argument("--gps", default=None, help="GPS track for the video (.gpx or .csv time_s,lat,lon)")
    ap.add_argument("--gps-offset", type=float, default=0.0,
                    help="GPS time (s from the first GPS point) at which the video starts")
    args = ap.parse_args()

    src = Path(args.video)
    if not src.exists():
        raise SystemExit(f"File not found: {src}")
    stored = config.UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}_{src.name}"
    shutil.copy(src, stored)

    def progress(frac, msg):
        print(f"[{frac:5.0%}] {msg}")

    vid = process_video(stored, src.name, progress, not args.no_telegram, args.fps, args.conf)
    geo = geotag_video(vid, args.gps, args.gps_offset)
    links = matching.link_complaints()
    v = db.get_video(vid)
    print(f"\nVideo #{vid}: {v['pothole_count']} unique potholes from {v['raw_detections']} raw detections "
          f"({v['frames_analysed']} frames analysed, {v['frames_blurry']} blurry skipped) in {v['processing_s']}s")
    for p in db.list_potholes(vid):
        print(f"  {p['id']}  {p['severity']:<9} {p['priority']:<11} score {p['score']:.2f}  "
              f"at {p['best_time_s']:.1f}s  telegram: {p['telegram_status']}")
        if p["latitude"] is not None:
            print(f"      GPS {p['latitude']:.6f}, {p['longitude']:.6f}  ->  {p['authority']} ({p['authority_reason']})")
    print(f"GPS source: {geo['gps_source']}; potholes located: {geo['potholes_located']}; "
          f"by authority: {geo['by_authority']}; new complaint links: {len(links)}")


if __name__ == "__main__":
    main()
