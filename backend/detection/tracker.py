"""Link single-time minima into tracks."""
from . import detector, geo

STEP_H = 3
MAX_JUMP_KM = 300


def link(steps):
    """steps: list of (time, minima) in time order. Returns list of tracks (lists of points)."""
    tracks = []
    for time, minima in steps:
        free = list(minima)
        pairs = sorted(
            ((geo.distance_km(t[-1]["lat"], t[-1]["lon"], m["lat"], m["lon"]), n, k)
             for n, t in enumerate(tracks) for k, m in enumerate(free)
             if 0 < time - t[-1]["time"] <= 2 * STEP_H * 3600),  # one missed step allowed
            key=lambda x: x[0])
        used_t, used_m = set(), set()
        for d, n, k in pairs:
            if d <= MAX_JUMP_KM and n not in used_t and k not in used_m:
                used_t.add(n)
                used_m.add(k)
                tracks[n].append({**free[k], "time": time})
        tracks += [[{**m, "time": time}] for k, m in enumerate(free) if k not in used_m]
    for t in tracks:
        for point in t:
            hours = int((point["time"] - t[0]["time"]) / 3600)
            point["level"], point["evidence"] = detector.classify(point, hours)
    return tracks


def movement(track, now):
    """Motion over roughly the last 12 h of the analysis part of a track."""
    past = [p for p in track if p["time"] <= now]
    if len(past) < 2:
        return None
    end = past[-1]
    start = next(p for p in past if end["time"] - p["time"] <= 12 * 3600)
    hours = (end["time"] - start["time"]) / 3600
    if not hours:
        return None
    d = float(geo.distance_km(start["lat"], start["lon"], end["lat"], end["lon"]))
    if d < 100:
        return {"direction": "quasi-stationary or uncertain", "speed_kmh": None, "hours": hours}
    deg = geo.bearing(start["lat"], start["lon"], end["lat"], end["lon"])
    return {"direction": geo.compass(deg), "bearing": round(deg), "speed_kmh": round(d / hours, 1), "hours": hours}
