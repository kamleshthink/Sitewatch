import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./site.db")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
if not UPLOAD_DIR.is_absolute():
    UPLOAD_DIR = (PROJECT_ROOT / "backend" / UPLOAD_DIR).resolve()

PPE_WEIGHTS = os.getenv("PPE_WEIGHTS", "weights/ppe.pt")
AI_OBSERVATIONS_ENABLED = os.getenv("AI_OBSERVATIONS_ENABLED", "false").lower() == "true"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_DIMENSION = 1920
MAX_IMAGE_PIXELS = 40_000_000
