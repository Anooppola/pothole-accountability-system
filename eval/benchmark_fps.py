"""Processing speed per stage (decode, detection, tracking, severity) on one or more videos.

    python -m eval.benchmark_fps road1.mp4 road2.mp4 [--fps 2] [--out results/]

No ground truth needed. Writes results/speed.csv. Run it once per device
(POTHOLE_DEVICE=cpu, mps or 0) and report all rows in the paper.
"""
from __future__ import annotations

import argparse
import platform
from pathlib import Path

from src import config, video

from .common import markdown_table, run_tracks, write_csv


def benchmark(path, sample_fps=None) -> dict:
    info = video.video_info(path)
    res = run_tracks(path, sample_fps)
    t, n = res["timing"], max(1, res["frames"])
    return {
        "video": Path(path).name, "resolution": f"{info.width}x{info.height}",
        "video_s": round(info.duration_s, 1), "frames_analysed": res["frames"],
        "decode_ms": round(1000 * t["decode_s"] / n, 1), "detect_ms": round(1000 * t["detect_s"] / n, 1),
        "track_ms": round(1000 * t["track_s"] / n, 1), "severity_ms_total": round(1000 * t["severity_s"], 1),
        "total_s": round(t["total_s"], 2),
        "fps_end_to_end": round(res["frames"] / t["total_s"], 2) if t["total_s"] else 0.0,
        "realtime_factor": round(info.duration_s / t["total_s"], 2) if t["total_s"] else 0.0,
        "device": str(config.DEVICE), "machine": f"{platform.system()} {platform.machine()}",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--fps", type=float, default=None)
    ap.add_argument("--out", default="results")
    args = ap.parse_args()
    rows = [benchmark(v, args.fps) for v in args.videos]
    write_csv(Path(args.out) / "speed.csv", rows)
    print(markdown_table(rows))
    print("\nrealtime_factor > 1 means the video is processed faster than it plays.")


if __name__ == "__main__":
    main()
