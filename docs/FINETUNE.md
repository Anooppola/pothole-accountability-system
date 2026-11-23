# Fine-tuning the pothole model on Indian roads

## 1. Build the dataset

1. Take frames from your Bengaluru road videos, about 1 frame every 2 seconds:
   `ffmpeg -i road1.mp4 -vf fps=0.5 frames/road1_%04d.jpg`
2. Upload the frames to [Roboflow](https://roboflow.com) or CVAT and **draw polygons** around each pothole (one class: `pothole`).
   Also keep frames with **no potholes**, plus look-alikes such as shadows, patches, manholes and wet road. These teach the model what is not a pothole.
3. Split **by video**, not by frame, so frames from the same drive never appear in both train and test (about 70 / 15 / 15).
4. Export in **YOLOv8** format. You get a folder with `data.yaml` plus `train/ valid/ test/` folders.

Aim for at least 500 labelled potholes. Record what conditions are included (day / night / rain, road types) and report this in the paper.

## 2. Train

On your laptop (slow) or on Google Colab with a free T4 GPU:

```bash
# Colab cell
!git clone <your repo> && cd pothole-accountability-system && pip install -r requirements.txt
# upload / unzip your dataset into data/train/
!python scripts/finetune.py --data data/train/data.yaml --epochs 80 --device 0
```

The script:
- starts from the pretrained pothole model (transfer learning)
- uses road-friendly augmentations (lighting, small rotations, no upside-down flips)
- stops early when the model stops improving
- saves `models/pothole-finetuned.pt`
- compares the pretrained and fine-tuned models on your **test split** (`results/detection.csv`)

## 3. Use it

In `src/config.py`, set `MODEL_FILE = MODEL_DIR / "pothole-finetuned.pt"`, then re-run the evaluation scripts in `eval/`.

## 4. Report in the paper

- dataset size per split, number of potholes, and conditions
- training settings (printed by the script), and seed = 0
- the `results/detection.csv` table: pretrained vs fine-tuned, box and mask mAP50 / mAP50-95, precision, recall
