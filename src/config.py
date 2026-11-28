"""All settings in one place. Change values here, not inside the modules."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# ---------- Paths ----------
DATA_DIR = Path(os.getenv("POTHOLE_DATA_DIR", ROOT / "data"))   # override for tests / demos
UPLOAD_DIR = DATA_DIR / "uploads"
EVIDENCE_DIR = DATA_DIR / "evidence"
DB_PATH = DATA_DIR / "potholes.db"
MODEL_DIR = ROOT / "models"

for _d in (UPLOAD_DIR, EVIDENCE_DIR, MODEL_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---------- Model ----------
# Pretrained YOLOv8s pothole segmentation model (Hugging Face).
# To use your own trained weights, put the file in models/ and change MODEL_FILE.
MODEL_REPO = "keremberke/yolov8s-pothole-segmentation"
MODEL_REPO_FILE = "best.pt"
MODEL_FILE = MODEL_DIR / "pothole-yolov8s-seg.pt"
DEVICE = os.getenv("POTHOLE_DEVICE", "cpu")  # "cpu", "mps" (Apple GPU) or "0" (NVIDIA GPU)
IMG_SIZE = 640

# ---------- Video processing ----------
SAMPLE_FPS = 2.0          # frames analysed per second of video
BLUR_THRESHOLD = 25.0     # variance of Laplacian (on a 640-px-wide copy); frames below this are skipped as blurry
CONF_THRESHOLD = 0.25     # minimum detection confidence
MIN_MASK_AREA = 0.0015    # ignore masks smaller than 0.15% of the frame (noise)
ROI_TOP = 0.30            # ignore detections whose centre is in the top 30% (sky, buildings)

# ---------- Tracking / deduplication ----------
TRACK_IOU = 0.15          # box overlap needed to continue a track
TRACK_HIST_SIM = 0.65     # minimum appearance similarity to continue a track
TRACK_MAX_GAP_S = 1.5     # a track ends if the pothole is unseen for this long (seconds)
MERGE_GAP_S = 2.0         # tracks this close in time ...
MERGE_HIST_SIM = 0.80     # ... and this similar in appearance ...
MERGE_MAX_DIST = 0.30     # ... and this close in position (fraction of frame) are merged into one pothole
MIN_HITS = 2              # a pothole must be seen in at least this many frames ...
SINGLE_HIT_CONF = 0.50    # ... unless one detection is at least this confident

# ---------- Severity (Estimated Visual Severity Proxy) ----------
SEVERITY_WEIGHTS = {"area": 0.55, "dark": 0.20, "irregular": 0.15, "persist": 0.10}
AREA_MIN = 0.003          # corrected area (fraction of frame) that scores 0 ...
AREA_MAX = 0.25           # ... and that scores 1 (log scale in between)
PERSIST_REF = 10          # frames seen that counts as "very persistent" (score 1.0)
SEVERITY_LEVELS = [       # (upper score bound, name)
    (0.40, "Minor"),
    (0.65, "Moderate"),
    (1.01, "Critical"),
]
PRIORITY_NAMES = {1: "P1 Urgent", 2: "P2 Soon", 3: "P3 Routine"}

# ---------- Telegram ----------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_PLACEHOLDERS = {"", "your-bot-token-from-BotFather", "your-chat-id"}


def telegram_configured() -> bool:
    return (
        TELEGRAM_BOT_TOKEN not in TELEGRAM_PLACEHOLDERS
        and TELEGRAM_CHAT_ID not in TELEGRAM_PLACEHOLDERS
    )

# ---------- GPS / complaints / re-inspection ----------
COMPLAINT_MATCH_M = 15.0         # complaint linked to a pothole within this distance
REINSPECT_MATCH_M = 10.0         # same pothole in the before and after drive if within this distance
REINSPECT_COVERAGE_M = 25.0      # the after drive must pass this close for a verdict
REINSPECT_NOT_REPAIRED_RATIO = 0.75  # after-score >= 75% of before-score -> "Not repaired"

# ---------- Bird's-eye size estimate (src/ground.py) ----------
# Defaults for a phone on a car dashboard / windscreen. Calibrate with scripts/calibrate_camera.py.
CAMERA_HEIGHT_M = float(os.getenv("CAMERA_HEIGHT_M", 1.3))   # lens height above the road
CAMERA_PITCH_DEG = float(os.getenv("CAMERA_PITCH_DEG", 10))  # downward tilt of the camera
CAMERA_HFOV_DEG = float(os.getenv("CAMERA_HFOV_DEG", 70))    # horizontal field of view (phone main camera ~ 65-75)
GROUND_MAX_DIST_M = 25.0  # potholes farther than this give no area (estimate too unreliable)

# ---------- Privacy (src/privacy.py) ----------
PRIVACY_BLUR = os.getenv("PRIVACY_BLUR", "1") == "1"   # blur faces and number plates in saved images

# ---------- Calibrated severity (written by eval/calibrate_severity.py) ----------
SEVERITY_CALIBRATION_FILE = ROOT / "config" / "severity_calibrated.json"
if SEVERITY_CALIBRATION_FILE.exists():
    import json as _json
    _cal = _json.loads(SEVERITY_CALIBRATION_FILE.read_text())
    SEVERITY_WEIGHTS = _cal["weights"]
    SEVERITY_LEVELS = [(_cal["thresholds"][0], "Minor"), (_cal["thresholds"][1], "Moderate"), (1.01, "Critical")]

# ---------- Deadlines and escalation (api/escalation.py) ----------
SLA_REPAIR_DAYS = {"Critical": 3, "Moderate": 7, "Minor": 15}   # default due date when none is given
SLA_ASSIGN_DAYS = 2        # a new / reopened complaint must be assigned within this many days
ESCALATE_LEVEL2_DAYS = 7   # still overdue this many days after level 1 -> escalated to admin
