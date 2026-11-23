"""Frame-level detection and segmentation accuracy (precision, recall, mAP) on a
labelled image test set in YOLO format.

    python -m eval.detection_eval --data data/eval/potholes.yaml --weights models/pothole-yolov8s-seg.pt models/finetuned.pt

`--data` is a normal Ultralytics dataset YAML with a `test:` (or `val:`) split.
Several weight files can be given to compare the pretrained model with your
fine-tuned one. Writes results/detection.csv.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from src import config, detector

from .common import markdown_table, write_csv


def evaluate_weights(weights: str, data: str, split: str = "test", imgsz: int = None) -> dict:
    from ultralytics import YOLO

    m = YOLO(weights).val(data=data, split=split, imgsz=imgsz or config.IMG_SIZE,
                          device=config.DEVICE, plots=False, verbose=False)
    row = {"weights": Path(weights).name, "split": split,
           "box_precision": float(m.box.mp), "box_recall": float(m.box.mr),
           "box_mAP50": float(m.box.map50), "box_mAP50_95": float(m.box.map)}
    if getattr(m, "seg", None) is not None:
        row.update({"mask_precision": float(m.seg.mp), "mask_recall": float(m.seg.mr),
                    "mask_mAP50": float(m.seg.map50), "mask_mAP50_95": float(m.seg.map)})
    sp = getattr(m, "speed", {}) or {}
    row["inference_ms_per_image"] = round(float(sp.get("inference", 0.0)), 2)
    row["device"] = str(config.DEVICE)
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--weights", nargs="*", default=None, help="default: the pretrained model")
    ap.add_argument("--split", default="test")
    ap.add_argument("--out", default="results")
    args = ap.parse_args()
    weights = args.weights or [detector.ensure_model()]
    rows = [evaluate_weights(w, args.data, args.split) for w in weights]
    write_csv(Path(args.out) / "detection.csv", rows)
    print(markdown_table(rows))


if __name__ == "__main__":
    main()
