"""Central configuration. Override any value with environment variables."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("MESSMIND_DB", BASE / "database" / "messmind.db"))
MODEL_DIR = Path(os.getenv("MESSMIND_MODELS", BASE / "ml_models"))
DATA_DIR = BASE / "data"
FRONTEND_DIST = Path(os.getenv("MESSMIND_FRONTEND", BASE / "frontend" / "dist"))
SECRET = os.getenv("MESSMIND_SECRET", "dev-only-change-me-in-production-0123456789")
TOKEN_HOURS = int(os.getenv("MESSMIND_TOKEN_HOURS", "12"))
CORS_ORIGINS = [o for o in os.getenv("MESSMIND_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o]
MIN_REAL_RECORDS = 60      # real meal records needed before models are trained on real data only
MIN_TRAIN_ROWS = 60        # below this, only the historical-average baseline is used
MEALS = ["breakfast", "lunch", "snacks", "dinner"]
DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
HOSTEL_CAPACITY = int(os.getenv("MESSMIND_CAPACITY", "1200"))
UNIVERSITY_LAT = float(os.getenv("MESSMIND_LAT", "31.2240"))   # Phagwara, Punjab
UNIVERSITY_LON = float(os.getenv("MESSMIND_LON", "75.7708"))
USE_LIVE_WEATHER = os.getenv("MESSMIND_WEATHER", "0") == "1"

if os.getenv("MESSMIND_ENV") == "production" and SECRET.startswith("dev-only"):
    raise RuntimeError("Set MESSMIND_SECRET to a long random value before running in production.")
