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
- [ ] FastAPI backend + auth (citizen OTP, staff roles)
- [ ] React frontend, EN / ಕನ್ನಡ

Tests: 43 passing (`pytest -q`). Eval scripts smoke-tested on a 9 s demo video only — no real validation numbers yet (needs labelled data, see eval/README.md).
