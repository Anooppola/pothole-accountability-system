# Progress (MethodsX upgrade)

Branch: `methodsx-features` (local only, not pushed)

## Part 1 – method features
- [x] 4. GPS geotagging (`src/geo.py`, `src/geotag.py`, CLI `--gps`)
- [x] 5. Authority routing (`src/routing.py`, `config/authorities.json` – SAMPLE boundaries)
- [x] 6. Complaint ↔ pothole matching (`src/matching.py`)
- [x] 7. Before/after re-inspection (`src/reinspect.py`)
- [x] 1. Evaluation scripts (`eval/`)
- [x] 2. Ablation runner
- [x] 3. Tracker comparison (ByteTrack / BoT-SORT)

## Part 2 – UI (Option A design)
- [x] FastAPI backend + auth (citizen OTP, staff roles) – `api/`
- [x] React frontend, EN / ಕನ್ನಡ – `web/`

Tests: 65 passing (`pytest -q`). Eval scripts smoke-tested on a 9 s demo video only — no real validation numbers yet (needs labelled data, see eval/README.md).

End-to-end check done: demo video + GPX uploaded through the API -> 3 potholes geotagged and routed,
citizen complaint linked, re-inspection run. Demo data is in data/potholes.db (delete the file to start clean).

## Part 3 – items 8–12
- [x] 8. m² size estimate (`src/ground.py`, `scripts/calibrate_camera.py`)
- [x] 9. Face / number-plate blurring (`src/privacy.py`)
- [x] 10. Severity calibration (`eval/calibrate_severity.py`)
- [x] 11. Fine-tuning script (`scripts/finetune.py`, `docs/FINETUNE.md`) – 1-epoch smoke run only
- [x] 12. `requirements-lock.txt`, `Dockerfile` (NOT built/tested: Docker not installed on this Mac)

## Next (needs the team)
- Record Bengaluru videos with a GPS logger; label them (eval/README.md); run eval scripts.
- Replace config/authorities.json with official boundaries.
- Have a native speaker check the Kannada strings in web/src/i18n.jsx.
- Calibrate the camera mounting (scripts/calibrate_camera.py) before reporting m² sizes.
