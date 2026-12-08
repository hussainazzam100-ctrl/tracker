"""SYNTHETIC test fixtures: an artificial moving low. Never real weather."""
import math
import time

from backend import config
from backend.services import analysis


def make(points, now=None):
    now = int(now or time.time())
    start = now - now % 86400 - config.PAST_DAYS * 86400
    times = [start + 3600 * h for h in range((config.PAST_DAYS + config.FORECAST_DAYS) * 24)]
    out = {"synthetic": True, "times": times, "pressure_msl": [], "wind_speed_10m": [],
           "wind_direction_10m": [], "wind_gusts_10m": [], "precipitation": []}
    for lat, lon in points:
        cols = [[], [], [], [], []]
        for t in times:
            h = (t - now) / 3600
            clat, clon = 5 + 0.01 * h, 82 - 0.08 * h
            dx, dy = (lon - clon) * math.cos(math.radians(lat)), lat - clat
            r = math.hypot(dx, dy) or 0.01
            deep = max(2.0, min(9.0, 6 + h / 24))
            p = 1011 - deep * math.exp(-(r / 3.5) ** 2) + 1.3 * math.cos(2 * math.pi * ((t / 3600 + lon / 15) % 24 - 10) / 12)
            speed = 8 + 30 * (r / 2.5) * math.exp(1 - r / 2.5) * deep / 9
            u, v = -dy / r - 0.3 * dx / r, dx / r - 0.3 * dy / r  # anticlockwise with inflow
            wdir = math.degrees(math.atan2(-u, -v)) % 360
            for col, val in zip(cols, (p, speed, wdir, speed * 1.4, 6 * math.exp(-(r / 3) ** 2))):
                col.append(round(val, 1))
        for key, col in zip(list(out)[2:], cols):
            out[key].append(col)
    return out


def load(db, now=None):
    now = int(now or time.time())
    grid = make(analysis.grid_points(), now)
    sites = make([(s[2], s[3]) for s in config.SITES], now)
    db.put_cache("grid", now, grid)
    db.put_cache("sites", now, sites)
    return grid, sites
