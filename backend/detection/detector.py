"""Heuristic low-pressure detector for ONE time step.

It can only ever return levels 1-3. Levels 4 and 5 are official classifications.
"""
import numpy as np

from . import geo

LABELS = {
    1: "Potential low-pressure disturbance",
    2: "Developing low-pressure system",
    3: "Organized tropical disturbance",
    4: "Officially identified tropical depression",
    5: "Officially identified tropical storm or stronger",
}


def _refine(a, b, c):
    """Offset (in grid cells) of a parabola's vertex through three points."""
    d = a - 2 * b + c
    return 0.0 if not np.isfinite(d) or d <= 0 else float(np.clip(0.5 * (a - c) / d, -0.5, 0.5))


def find_minima(lats, lons, p, wspd, wdir, p_24h_ago=None):
    """p, wspd (kt), wdir (deg FROM) are 2-D arrays [lat, lon]."""
    lats, lons = np.asarray(lats), np.asarray(lons)
    glon, glat = np.meshgrid(lons, lats)
    step = float(lats[1] - lats[0])
    found = []
    for i in range(1, len(lats) - 1):
        for j in range(1, len(lons) - 1):
            centre = p[i, j]
            if not np.isfinite(centre):
                continue
            window = p[max(i - 2, 0):i + 3, max(j - 2, 0):j + 3]
            if centre > np.nanmin(window) or geo.on_land(lats[i], lons[j]):
                continue
            dist = geo.distance_km(lats[i], lons[j], glat, glon)
            ring = p[(dist > 350) & (dist <= 650)]
            ring = ring[np.isfinite(ring)]
            if ring.size < 8:
                continue
            depth = float(ring.mean() - centre)
            if depth < 1.0:
                continue
            lat = float(lats[i] + step * _refine(p[i - 1, j], centre, p[i + 1, j]))
            lon = float(lons[j] + step * _refine(p[i, j - 1], centre, p[i, j + 1]))

            near = (dist > 100) & (dist <= 500) & np.isfinite(wspd) & np.isfinite(wdir)
            fraction = tangential = inflow = max_wind = None
            if near.sum() >= 6:
                u = -wspd[near] * np.sin(np.radians(wdir[near]))
                v = -wspd[near] * np.cos(np.radians(wdir[near]))
                x = (glon[near] - lon) * np.cos(np.radians(lat))
                y = glat[near] - lat
                r = np.hypot(x, y)
                spin = 1 if lat >= 0 else -1  # cyclonic: anticlockwise north, clockwise south
                t = spin * (x * v - y * u) / r
                fraction = float((t > 0).mean())
                tangential = float(t.mean())
                inflow = float((-(x * u + y * v) / r).mean())
                max_wind = float(wspd[(dist <= 500) & np.isfinite(wspd)].max())
            fall = None
            if p_24h_ago is not None and np.isfinite(p_24h_ago[i, j]):
                fall = float(centre - p_24h_ago[i, j])
            found.append({"lat": round(lat, 2), "lon": round(lon, 2), "pressure": round(float(centre), 1),
                          "depth": round(depth, 1), "circulation": fraction, "tangential_kt": tangential,
                          "inflow_kt": inflow, "max_wind_kt": max_wind, "change_24h": fall})
    # keep only the deepest of any minima closer than 400 km
    kept = []
    for m in sorted(found, key=lambda m: m["pressure"]):
        if all(geo.distance_km(m["lat"], m["lon"], k["lat"], k["lon"]) > 400 for k in kept):
            kept.append(m)
    return kept


def classify(m, persistence_h):
    circ, tang, wind = m["circulation"] or 0, m["tangential_kt"] or 0, m["max_wind_kt"] or 0
    falling = m["change_24h"] is not None and m["change_24h"] <= -1
    if (m["depth"] >= 3 and circ >= 0.75 and tang >= 12 and wind >= 25 and persistence_h >= 24):
        level = 3
    elif m["depth"] >= 2 and circ >= 0.6 and persistence_h >= 12 and (falling or wind >= 22):
        level = 2
    else:
        level = 1
    evidence = [f"{m['depth']} hPa below surrounding ring (350-650 km)",
                f"present for {persistence_h} h in model fields"]
    if m["circulation"] is not None:
        evidence.append(f"{circ:.0%} of nearby winds turn cyclonically; mean inflow {m['inflow_kt']:.0f} kt")
    if m["change_24h"] is not None:
        evidence.append(f"{m['change_24h']:+.1f} hPa in 24 h at this location")
    return level, evidence
