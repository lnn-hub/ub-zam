import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("UBZAM_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))

VALHALLA_URL = os.environ.get("VALHALLA_URL", "http://localhost:8002")
VALHALLA_TIMEOUT_S = float(os.environ.get("VALHALLA_TIMEOUT_S", "15"))
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org")

RESTRICTIONS_FILE = DATA_DIR / "restrictions.json"
ZONES_FILE = DATA_DIR / "zones.geojson"
LANDMARKS_FILE = DATA_DIR / "landmarks.json"
PROBES_DB = Path(os.environ.get("UBZAM_PROBES_DB", DATA_DIR / "probes.sqlite3"))
