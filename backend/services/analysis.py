"""Turn cached model data into what the dashboard shows."""
import json
import time as clock

import numpy as np
import pandas as pd

from .. import config
from ..database import db
from ..detection import contours, detector, geo, tracker

SHAPE = (len(config.LATS), len(config.LONS))


def grid_points():
    return [(la, lo) for la in config.LATS for lo in config.LONS]


def field(grid, var, idx):
    return np.array([np.nan if s[idx] is None else s[idx] for s in grid[var]], float).reshape(SHAPE)


def nearest_index(times, t):
    return int(np.argmin(np.abs(np.asarray(times) - t)))


def now_index(times, now):
    """Latest hourly step that is not in the future."""
    return max(int(np.searchsorted(times, now, side="right")) - 1, 0)


def clean(a):
    return [None if not np.isfinite(v) else round(float(v), 1) for v in np.ravel(a)]


def map_frame(grid, offset_h, now):
    times = grid["times"]
    idx = now_index(times, now) + offset_h
    if not 0 <= idx < len(times):
        return None
    p = field(grid, "pressure_msl", idx)
    prev = field(grid, "pressure_msl", idx - 24) if idx >= 24 else np.full(SHAPE, np.nan)
    return {"time": times[idx], "kind": "forecast" if times[idx] > now else "model_analysis",
            "lats": config.LATS, "lons": config.LONS, "pressure": clean(p), "change_24h": clean(p - prev),
            "wind_kt": clean(field(grid, "wind_speed_10m", idx)),
            "wind_dir": clean(field(grid, "wind_direction_10m", idx)),
            "isobars": contours.isobars(config.LATS, config.LONS, p)}


_tracks_cache = {}


def find_tracks(grid, now):
    times = grid["times"]
    i0 = now_index(times, now)
    key = (times[i0], hash(str(grid["pressure_msl"])))
    if key not in _tracks_cache:
        _tracks_cache.clear()
        _tracks_cache[key] = _compute_tracks(grid, i0)
    return _tracks_cache[key], times[i0]


def _compute_tracks(grid, i0):
    times = grid["times"]
    steps = []
    for off in range(-48, 73, tracker.STEP_H):
        i = i0 + off
        if not 0 <= i < len(times):
            continue
        prev = field(grid, "pressure_msl", i - 24) if i >= 24 else None
        steps.append((times[i], detector.find_minima(
            config.LATS, config.LONS, field(grid, "pressure_msl", i),
            field(grid, "wind_speed_10m", i), field(grid, "wind_direction_10m", i), prev)))
    return tracker.link(steps)


def systems(grid, now):
    """Systems present now, plus ones that only appear in the forecast."""
    tracks, t_now = find_tracks(grid, now)
    out = []
    with db.connect() as con:
        claimed = set()
        for track in tracks:
            past = [p for p in track if p["time"] <= t_now]
            future = [p for p in track if p["time"] > t_now]
            current = past[-1] if past and t_now - past[-1]["time"] <= 3 * 3600 else None
            if not current and (past or len(future) < 3):
                continue  # dissipated, or a short-lived forecast blip
            item = {"forecast_only": current is None, "analysis_track": past, "forecast_track": future}
            head = current or future[0]
            item.update(current=head, level=head["level"], label=detector.LABELS[head["level"]],
                        previous=past[-2] if current and len(past) > 1 else None,
                        movement=tracker.movement(track, t_now) if current else None,
                        km_to_male=round(float(geo.distance_km(head["lat"], head["lon"], 4.18, 73.51))))
            if current:
                item["id"], item["detected_at"] = _identify(con, current, claimed, int(now))
                claimed.add(item["id"])
                con.execute("REPLACE INTO positions VALUES(?,?,?,?,?,?,?)",
                            (item["id"], current["time"], current["lat"], current["lon"],
                             current["pressure"], current["max_wind_kt"], current["level"]))
                item["stored_track"] = [dict(r) for r in con.execute(
                    "SELECT * FROM positions WHERE system_id=? ORDER BY time", (item["id"],))]
            else:
                item.update(id=None, detected_at=None, stored_track=[])
            out.append(item)
    return sorted(out, key=lambda s: (s["forecast_only"], s["km_to_male"]))


def _identify(con, point, claimed, now):
    rows = con.execute(
        "SELECT p.*, s.first_detected FROM positions p JOIN systems s ON s.id=p.system_id "
        "WHERE p.time BETWEEN ? AND ?", (point["time"] - 12 * 3600, point["time"])).fetchall()
    best = min((r for r in rows if r["system_id"] not in claimed),
               key=lambda r: (geo.distance_km(r["lat"], r["lon"], point["lat"], point["lon"]), -r["time"]),
               default=None)
    if best and geo.distance_km(best["lat"], best["lon"], point["lat"], point["lon"]) <= 400:
        return best["system_id"], best["first_detected"]
    day = clock.strftime("%Y%m%d", clock.gmtime(now))
    n = con.execute("SELECT COUNT(*) FROM systems WHERE id LIKE ?", (f"MAW-{day}-%",)).fetchone()[0]
    sid = f"MAW-{day}-{n + 1:02d}"
    con.execute("INSERT INTO systems VALUES(?,?)", (sid, now))
    return sid, now


def site_frame(sites, k):
    cols = {"pressure": "pressure_msl", "wind": "wind_speed_10m", "gust": "wind_gusts_10m",
            "dir": "wind_direction_10m", "rain": "precipitation"}
    return pd.DataFrame({c: pd.to_numeric(pd.Series(sites[v][k], dtype=object), errors="coerce").to_numpy(float)
                         for c, v in cols.items()}, index=pd.Index(sites["times"], name="time"))


def _num(v, digits=1):
    return None if v is None or pd.isna(v) else round(float(v), digits)


def mean_direction(speed, direction):
    ok = speed.notna() & direction.notna()
    if not ok.any():
        return None
    rad = np.radians(direction[ok])
    u, v = (speed[ok] * np.sin(rad)).mean(), (speed[ok] * np.cos(rad)).mean()
    return None if np.hypot(u, v) < 0.5 else round(float(np.degrees(np.arctan2(u, v)) % 360))


def pressure_changes(df, i):
    p = df["pressure"]
    delta = {str(h): _num(p.iloc[i] - p.iloc[i - h]) if i >= h else None for h in (3, 6, 12, 24)}
    # The tropical twice-daily pressure tide swings about +/-1.5 hPa. Comparing with the
    # same 3 h window yesterday removes most of it.
    adj = _num((p.iloc[i] - p.iloc[i - 3]) - (p.iloc[i - 24] - p.iloc[i - 27])) if i >= 27 else None
    return delta, adj


def gradient_at(grid, lat, lon, idx):
    """Pressure gradient in hPa per 100 km from the surrounding grid cell."""
    p = field(grid, "pressure_msl", idx)
    i = int(np.clip(np.searchsorted(config.LATS, lat) - 1, 0, SHAPE[0] - 2))
    j = int(np.clip(np.searchsorted(config.LONS, lon) - 1, 0, SHAPE[1] - 2))
    c = p[i:i + 2, j:j + 2]
    dy = (config.LATS[i + 1] - config.LATS[i]) * 111.2
    dx = (config.LONS[j + 1] - config.LONS[j]) * 111.2 * np.cos(np.radians(lat))
    g = np.hypot((c[:, 1] - c[:, 0]).mean() / dx, (c[1] - c[0]).mean() / dy) * 100
    return _num(g, 2)


def windows(df, marine, k, i):
    out = []
    for h in (6, 12, 24, 48, 72):
        part = df.iloc[i + 1:i + h + 1]
        complete = len(part) == h and part["pressure"].notna().all()
        waves = []
        if marine:
            t = set(part.index)
            waves = [v for tm, v in zip(marine["times"], marine["wave_height"][k]) if tm in t and v is not None]
        end = part["pressure"].iloc[-1] if len(part) else None
        out.append({"hours": h, "complete": bool(complete), "pressure": _num(end),
                    "change": _num(end - df["pressure"].iloc[i]) if len(part) else None,
                    "max_wind": _num(part["wind"].max()), "max_gust": _num(part["gust"].max()),
                    "dir": mean_direction(part["wind"], part["dir"]),
                    "rain": _num(part["rain"].sum(min_count=1)),
                    "max_wave": max(waves) if waves else None})
    return out


def site_summaries(sites, grid, marine, now):
    i = now_index(sites["times"], now)
    gi = now_index(grid["times"], now)
    out = []
    for k, (code, name, lat, lon) in enumerate(config.SITES):
        df = site_frame(sites, k)
        delta, adj = pressure_changes(df, i)
        cur = df.iloc[i]
        out.append({"code": code, "name": name, "lat": lat, "lon": lon, "time": sites["times"][i],
                    "pressure": _num(cur["pressure"]), "wind": _num(cur["wind"]), "gust": _num(cur["gust"]),
                    "dir": _num(cur["dir"], 0), "changes": delta, "tide_adjusted_3h": adj,
                    "gradient": gradient_at(grid, lat, lon, gi),
                    "dir_past24": mean_direction(df["wind"].iloc[max(i - 23, 0):i + 1], df["dir"].iloc[max(i - 23, 0):i + 1]),
                    "dir_next24": mean_direction(df["wind"].iloc[i + 1:i + 25], df["dir"].iloc[i + 1:i + 25]),
                    "forecast": windows(df, marine, k, i)})
    return out


def notes(summaries):
    """Threshold notes from model data. NOT official warnings."""
    rules = [
        ("Forecast gusts", "kt", lambda s, f: f["max_gust"], 25, 34),
        ("Forecast rain total", "mm", lambda s, f: f["rain"], 50, 100),
        ("Forecast wave height", "m", lambda s, f: f["max_wave"], 1.8, 2.5),
        ("Pressure fall over 24 h", "hPa", lambda s, f: -s["changes"]["24"] if s["changes"]["24"] is not None else None, 2.5, 4),
        ("Tide-adjusted 3 h pressure fall", "hPa", lambda s, f: -s["tide_adjusted_3h"] if s["tide_adjusted_3h"] is not None else None, 1.5, 3),
    ]
    out = []
    for title, unit, get, caution, alert in rules:
        hits = []
        for s in summaries:
            v = get(s, s["forecast"][-1])
            if v is not None and v >= caution:
                hits.append((v, s["name"]))
        if hits:
            top = max(hits)
            out.append({"severity": "alert" if top[0] >= alert else "caution", "title": title, "unit": unit,
                        "peak": round(top[0], 1), "where": top[1], "atolls": len(hits),
                        "window": "next 72 h" if title.startswith("Forecast") else "to now (model)"})
    return out


def official_active(now):
    with db.connect() as con:
        docs = [{"id": r["id"], **json.loads(r["doc"])} for r in con.execute("SELECT * FROM official")]
    return [d for d in docs if pd.Timestamp(d["valid_until"]).timestamp() >= now]


def save_history(sites, now):
    rows = []
    for k, (code, *_rest) in enumerate(config.SITES):
        df = site_frame(sites, k)
        for t, r in df[df.index <= now].iterrows():
            rows.append((code, int(t), *(_num(r[c]) for c in ("pressure", "wind", "gust", "dir", "rain"))))
    with db.connect() as con:
        con.executemany("REPLACE INTO model_history VALUES(?,?,?,?,?,?,?)", rows)
