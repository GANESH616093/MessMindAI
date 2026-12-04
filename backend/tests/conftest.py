"""Test configuration: builds an isolated, small simulated database BEFORE the app is imported."""
import os, sys, tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="messmind_test_"))
os.environ["MESSMIND_DB"] = str(TMP / "test.db")
os.environ["MESSMIND_MODELS"] = str(TMP / "models")
os.environ["MESSMIND_AUTOSEED"] = "0"
os.environ["MESSMIND_SECRET"] = "test-secret-test-secret-test-secret-123"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.seed import seed_database  # noqa: E402

seed_database(days=150, reset=True, synthetic=True, train=True)
