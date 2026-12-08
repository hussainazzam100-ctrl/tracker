"""All tunable settings."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("MAW_DB", ROOT / "backend" / "data" / "maw.db"))
FRONTEND = ROOT / "frontend"
MODEL = os.getenv("MAW_MODEL", "")  # e.g. ecmwf_ifs025; empty = Open-Meteo best match

# Analysis grid: 12S-24N, 50E-96E at 2 degrees (19 x 24 = 456 points).
LATS = [float(v) for v in range(-12, 25, 2)]
LONS = [float(v) for v in range(50, 97, 2)]

# Open-Meteo free tier: 600/min, 5000/hour, 10000/day, one per location.
# A refresh costs about 496 location-calls, so do not shorten these casually.
GRID_REFRESH_MIN = 120
METAR_REFRESH_MIN = 30
MANUAL_COOLDOWN_MIN = 30
STALE_AFTER_H = 6
PAST_DAYS, FORECAST_DAYS = 3, 5

STATIONS = ["VRMH", "VRMM", "VRMK", "VRMT", "VRMG", "VCBI"]

# Administrative atolls; approximate coordinates of a main island.
SITES = [
    ("HA", "Haa Alif", 6.89, 73.11), ("HDh", "Haa Dhaalu", 6.62, 73.07),
    ("Sh", "Shaviyani", 6.15, 73.29), ("N", "Noonu", 5.76, 73.41),
    ("R", "Raa", 5.67, 73.02), ("B", "Baa", 5.10, 73.07),
    ("Lh", "Lhaviyani", 5.44, 73.37), ("K", "Malé / Kaafu", 4.18, 73.51),
    ("AA", "Alif Alif", 4.26, 72.99), ("ADh", "Alif Dhaalu", 3.76, 72.97),
    ("V", "Vaavu", 3.47, 73.55), ("M", "Meemu", 2.92, 73.58),
    ("F", "Faafu", 3.06, 72.89), ("Dh", "Dhaalu", 2.67, 72.89),
    ("Th", "Thaa", 2.19, 73.14), ("L", "Laamu", 1.83, 73.50),
    ("GA", "Gaafu Alif", 0.75, 73.43), ("GDh", "Gaafu Dhaalu", 0.53, 73.00),
    ("Gn", "Fuvahmulah", -0.30, 73.42), ("S", "Addu", -0.63, 73.10),
]

OFFICIAL_DOMAINS = ("meteorology.gov.mv", "rsmcnewdelhi.imd.gov.in", "mausam.imd.gov.in")
