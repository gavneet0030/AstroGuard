from __future__ import annotations
import os

CELESTRAK_URL = os.getenv(
    "ASTROGUARD_CELESTRAK_URL",
    "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle",
)
CELESTRAK_STATIONS_URL = (
    "https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle"
)
NOAA_KP_URL = os.getenv(
    "ASTROGUARD_NOAA_KP_URL",
    "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json",
)
HTTP_TIMEOUT = float(os.getenv("ASTROGUARD_SPACE_HTTP_TIMEOUT", "12"))
CATALOG_TTL_SECONDS = int(os.getenv("ASTROGUARD_SPACE_CATALOG_TTL", "900"))
MAX_CATALOG_RECORDS = int(os.getenv("ASTROGUARD_SPACE_MAX_CATALOG", "5000"))
DEFAULT_PASS_HOURS = int(os.getenv("ASTROGUARD_SPACE_PASS_HOURS", "24"))
DEFAULT_PASS_STEP_SECONDS = int(os.getenv("ASTROGUARD_SPACE_PASS_STEP", "30"))
MIN_PASS_ELEVATION_DEG = float(os.getenv("ASTROGUARD_SPACE_MIN_ELEVATION", "10"))
DATABASE_PATH = os.getenv(
    "ASTROGUARD_SPACE_DATABASE",
    os.path.join(os.getcwd(), "data", "astroguard_phase8.sqlite3"),
)
USER_AGENT = "AstroGuard-Space-Intelligence/1.0"