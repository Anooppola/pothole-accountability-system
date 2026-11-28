"""Fine-tune the YOLOv8 segmentation model on your own (Indian road) pothole dataset.

    python scripts/finetune.py --data data/train/data.yaml --epochs 80 --device 0
    python scripts/finetune.py --data data/train/data.yaml --dry-run     # check settings only

`--data` is an Ultralytics dataset YAML (Roboflow "YOLOv8" export works as-is) with
train / val / test splits and one class, e.g.
    path: data/train
    train: train/images
    val: valid/images
    test: test/images
    names: {0: pothole}

By default training starts from the pretrained pothole model the app already uses
(transfer learning). The best weights are copied to models/pothole-finetuned.pt and,
if the YAML has a test split, the pretrained and fine-tuned models are compared on it
(results/detection.csv). See docs/FINETUNE.md for a Google Colab recipe.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config, detector  # noqa: E402

OUT = config.MODEL_DIR / "pothole-finetuned.pt"


def train_args(a) -> dict:
    """Training settings. Augmentations chosen for dashcam road video."""
    return dict(
        data=str(a.data), epochs=a.epochs, imgsz=a.imgsz, batch=a.batch, device=a.device,
        patience=a.patience, seed=a.seed, deterministic=True,
        project=str(ROOT / "runs" / "finetune"), name=a.name, exist_ok=True,
        # augmentations: lighting / weather / motion variation, horizontal flip, no vertical flip (road is below sky)
        hsv_h=0.015, hsv_s=0.6, hsv_v=0.5, degrees=3.0, translate=0.1, scale=0.5, shear=1.0,
        perspective=0.0005, flipud=0.0, fliplr=0.5, mosaic=1.0, mixup=0.1, close_mosaic=10,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--base", default=None, help="starting weights (default: the app's pretrained pothole model; "
                                                 "use yolov8s-seg.pt to train from COCO instead)")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=config.IMG_SIZE)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default=config.DEVICE)
    ap.add_argument("--patience", type=int, default=20, help="stop early after this many epochs without improvement")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name", default="pothole-seg")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not a.data.exists():
        raise SystemExit(f"Dataset YAML not found: {a.data}")
    base = a.base or detector.ensure_model()
    args = train_args(a)
    print(f"Base weights: {base}")
    for k, v in args.items():
        print(f"  {k} = {v}")
    if a.dry_run:
        return

    from ultralytics import YOLO
    results = YOLO(base).train(**args)
    best = Path(results.save_dir) / "weights" / "best.pt"
    shutil.copy(best, OUT)
    print(f"\nBest weights copied to {OUT}")
    print(f"To use them in the app, set MODEL_FILE = MODEL_DIR / '{OUT.name}' in src/config.py")

    import yaml
    if "test" in yaml.safe_load(a.data.read_text()):
        from eval.common import markdown_table, write_csv
        from eval.detection_eval import evaluate_weights
        rows = [evaluate_weights(w, str(a.data), "test", a.imgsz) for w in (detector.ensure_model(), str(OUT))]
        rows[0]["weights"], rows[1]["weights"] = "pretrained", "fine-tuned"
        write_csv(ROOT / "results" / "detection.csv", rows)
        print(markdown_table(rows, ["weights", "box_mAP50", "box_mAP50_95", "mask_mAP50", "mask_mAP50_95",
                                    "box_precision", "box_recall"]))


if __name__ == "__main__":
    main()
