# Evaluation scripts (MethodsX "Method validation")

These scripts produce the tables for the paper. **They need your own labelled data.**
Numbers produced on the demo video are only a check that the code runs. They are not results.

```bash
pip install -r requirements-eval.txt
```

## 1. Prepare the data

```
data/eval/
  videos/   road1.mp4  road2.mp4 ...      # your Bengaluru road videos
  gt/       road1.json road2.json ...     # one ground-truth file per video, same name
```

Ground-truth format ([example](examples/road1.json)). Add **one entry per physical pothole**, even if it is
visible for many seconds:

| field | required | meaning |
| --- | --- | --- |
| `first_s`, `last_s` | yes | seconds when the pothole is visible in the video |
| `x` | no | horizontal position 0 (left) to 1 (right) when it is closest. It separates potholes visible at the same time |
| `severity` | no | `Minor` / `Moderate` / `Critical` from one rater |
| `raters` | no | list of ratings from several people. The median is used, and the first two give the inter-rater kappa |

A video player that shows the time (VLC) is enough for labelling. Use 2–3 raters for severity.

## 2. Run

| What | Command | Output |
| --- | --- | --- |
| Counting, duplicates, severity kappa, FPS | `python -m eval.evaluate --videos data/eval/videos --gt data/eval/gt` | `results/counting_*.csv`, `severity_confusion.csv` |
| Ablation (one step off at a time) | `python -m eval.ablation --videos data/eval/videos --gt data/eval/gt` | `results/ablation.csv` |
| Ours vs ByteTrack vs BoT-SORT | `python -m eval.tracker_compare --videos data/eval/videos --gt data/eval/gt --fps 2 5 10` | `results/tracker_comparison.csv` |
| Frame-level P / R / mAP (box + mask) | `python -m eval.detection_eval --data data/eval/potholes.yaml --weights models/a.pt models/b.pt` | `results/detection.csv` |
| Speed per stage | `python -m eval.benchmark_fps data/eval/videos/*.mp4` | `results/speed.csv` |

Run the speed benchmark on each device you report (`POTHOLE_DEVICE=cpu`, `mps`, or `0` for an NVIDIA GPU).

## 3. What the numbers mean

- **precision**: share of predicted potholes that are real. Duplicates count as real but are reported separately.
- **recall**: share of real potholes found at least once.
- **dup_rate**: share of predictions that double-count a pothole already found. This measures the deduplication contribution.
- **count_error**: predicted count minus true count. Report it together with precision and recall, because errors can cancel out.
- **kappa_quadratic**: weighted Cohen's kappa between the system's severity and the human median. Compare it with **inter_rater_kappa** (human vs human).
- **fps_end_to_end**: analysed frames per second, including decoding and severity.

Matching to ground truth uses time overlap (±`--tol` seconds, default 0.5) and, when given, horizontal position.
