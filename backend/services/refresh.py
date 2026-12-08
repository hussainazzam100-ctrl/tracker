"""Scheduled fetching with per-source status. A failed fetch never erases good data."""
import asyncio
import logging
import time

from .. import config
from ..database import db
from . import analysis, metar, openmeteo

log = logging.getLogger("maw")
status = {k: {"last_success": None, "last_attempt": None, "error": None} for k in ("forecast", "marine", "metar")}
_lock = asyncio.Lock()


async def _run(name, job):
    status[name]["last_attempt"] = int(time.time())
    try:
        await job()
        status[name].update(last_success=int(time.time()), error=None)
    except Exception as exc:  # surfaced in the UI
        log.warning("%s refresh failed: %s", name, exc)
        status[name]["error"] = f"{type(exc).__name__}: {exc}"[:300]


async def _forecast():
    grid = await openmeteo.fetch_forecast(analysis.grid_points())
    sites = await openmeteo.fetch_forecast([(s[2], s[3]) for s in config.SITES])
    now = int(time.time())
    db.put_cache("grid", now, grid)
    db.put_cache("sites", now, sites)
    analysis.save_history(sites, now)
    analysis.systems(grid, now)  # record positions even if nobody has the page open


async def _marine():
    data = await openmeteo.fetch_marine([(s[2], s[3]) for s in config.SITES])
    db.put_cache("marine", int(time.time()), data)


async def refresh(force_forecast=False):
    async with _lock:
        now = time.time()
        fetched, _ = db.get_cache("grid")
        for name, key in (("forecast", "grid"), ("marine", "marine")):
            status[name]["last_success"] = db.get_cache(key)[0]
        age_min = (now - fetched) / 60 if fetched else 1e9
        recently_tried = now - (status["forecast"]["last_attempt"] or 0) < 15 * 60
        if (age_min >= config.GRID_REFRESH_MIN and not recently_tried) or (
                force_forecast and age_min >= config.MANUAL_COOLDOWN_MIN):
            await _run("forecast", _forecast)
            await _run("marine", _marine)
        if now - (status["metar"]["last_attempt"] or 0) >= config.METAR_REFRESH_MIN * 60:
            await _run("metar", metar.refresh)


async def loop():
    while True:
        try:
            await refresh()
        except Exception:
            log.exception("refresh loop")
        await asyncio.sleep(300)
