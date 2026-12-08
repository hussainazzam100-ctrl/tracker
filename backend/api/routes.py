import json
import time

from fastapi import APIRouter, HTTPException, Request

from .. import config
from ..database import db
from ..models.schemas import OfficialAdvisory
from ..services import analysis, refresh

router = APIRouter(prefix="/api")


def _need(key):
    fetched, data = db.get_cache(key)
    if data is None:
        raise HTTPException(503, f"No {key} data yet. {refresh.status['forecast']['error'] or 'First fetch in progress.'}")
    return fetched, data


@router.get("/status")
def get_status():
    fetched, grid = db.get_cache("grid")
    return {"now": int(time.time()), "data_fetched_at": fetched,
            "stale": not fetched or time.time() - fetched > config.STALE_AFTER_H * 3600,
            "synthetic": bool(grid and grid.get("synthetic")),
            "model": config.MODEL or "best match", "sources": refresh.status}


@router.get("/dashboard")
def dashboard():
    now = time.time()
    fetched, grid = _need("grid")
    _, sites = _need("sites")
    _, marine = db.get_cache("marine")
    if now > grid["times"][-1]:
        raise HTTPException(503, "Cached data has expired completely; a successful refresh is needed.")
    summaries = analysis.site_summaries(sites, grid, marine, now)
    return {"fetched_at": fetched, "sites": summaries, "systems": analysis.systems(grid, now),
            "notes": analysis.notes(summaries), "official": analysis.official_active(now)}


@router.get("/map")
def get_map(offset: int = 0):
    _, grid = _need("grid")
    frame = analysis.map_frame(grid, offset, time.time())
    if frame is None:
        raise HTTPException(404, "No data for that time")
    return frame


@router.get("/series/{code}")
def series(code: str):
    codes = [s[0] for s in config.SITES]
    if code not in codes:
        raise HTTPException(404, "Unknown atoll")
    _, sites = _need("sites")
    now = time.time()
    df = analysis.site_frame(sites, codes.index(code))
    model = {int(t): {c: analysis._num(r[c]) for c in df.columns} for t, r in df.iterrows()}
    _, _, lat, lon = config.SITES[codes.index(code)]
    # nearest Maldivian airport for observed comparison
    airports = {"VRMH": 6.74, "VRMM": 4.19, "VRMK": 1.86, "VRMT": 0.49, "VRMG": -0.69}
    station = min(airports, key=lambda s: abs(airports[s] - lat))
    with db.connect() as con:
        # older model analysis kept locally extends the graph beyond the API window
        for r in con.execute("SELECT * FROM model_history WHERE site=? AND time>=? AND time<?",
                             (code, now - 14 * 86400, df.index[0])):
            model[r["time"]] = {"pressure": r["pressure"], "wind": r["wind_kt"], "gust": r["gust_kt"],
                                "dir": r["wind_dir"], "rain": r["rain"]}
        obs = [dict(r) for r in con.execute(
            "SELECT * FROM observations WHERE station=? AND time>=? ORDER BY time", (station, now - 14 * 86400))]
    return {"now": int(now), "station": station, "observed": obs,
            "model": [{"time": t, **v} for t, v in sorted(model.items())]}


@router.post("/refresh")
async def manual_refresh():
    await refresh.refresh(force_forecast=True)
    return get_status()


def _local_only(request: Request):
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Official entries can only be changed from this computer")


@router.post("/official", status_code=201)
def add_official(advisory: OfficialAdvisory, request: Request):
    _local_only(request)
    with db.connect() as con:
        cur = con.execute("INSERT INTO official(doc) VALUES(?)", (json.dumps(advisory.model_dump(mode="json")),))
    return {"id": cur.lastrowid}


@router.delete("/official/{item}", status_code=204)
def delete_official(item: int, request: Request):
    _local_only(request)
    with db.connect() as con:
        con.execute("DELETE FROM official WHERE id=?", (item,))
