"""Airport METARs from NOAA's Aviation Weather Center: the only OBSERVED data in the app."""
import re

import httpx

from .. import config
from ..database import db

URL = "https://aviationweather.gov/api/data/metar"


def _num(v):
    return float(v) if isinstance(v, (int, float)) else None


def parse(rec: dict):
    station, time = rec.get("icaoId"), rec.get("obsTime")
    if not station or not isinstance(time, (int, float)):
        return None
    raw = rec.get("rawOb") or ""
    q = re.search(r"\bQ(\d{4})\b", raw)
    qnh = float(q.group(1)) if q else _num(rec.get("altim"))
    return (station, int(time), qnh, _num(rec.get("wspd")), _num(rec.get("wgst")),
            _num(rec.get("wdir")), raw)


async def refresh() -> int:
    params = {"ids": ",".join(config.STATIONS), "format": "json", "hours": 48}
    async with httpx.AsyncClient(timeout=40, headers={"User-Agent": "MaldivesAtmosphericWatch/1.0"}) as c:
        r = await c.get(URL, params=params)
        r.raise_for_status()
        records = [] if r.status_code == 204 else r.json()
    rows = [p for p in map(parse, records) if p]
    with db.connect() as con:
        con.executemany("REPLACE INTO observations VALUES(?,?,?,?,?,?,?)", rows)
    return len(rows)
