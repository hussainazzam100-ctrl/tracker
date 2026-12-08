"""Open-Meteo forecast and marine clients. Everything returned here is MODEL output."""
import asyncio

import httpx

from .. import config

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
VARS = ["pressure_msl", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m", "precipitation"]
MARINE_VARS = ["wave_height", "swell_wave_height"]


async def _fetch(client, url, points, variables, extra):
    out = []
    for i in range(0, len(points), 150):
        chunk = points[i:i + 150]
        params = {
            "latitude": ",".join(str(p[0]) for p in chunk),
            "longitude": ",".join(str(p[1]) for p in chunk),
            "hourly": ",".join(variables),
            "past_days": config.PAST_DAYS,
            "forecast_days": config.FORECAST_DAYS,
            "timeformat": "unixtime",
            "timezone": "UTC",
            **extra,
        }
        r = await client.get(url, params=params)

        if r.status_code == 429:
           raise RuntimeError(
           f"Open-Meteo rate limit: {r.text[:200]} "
           f"| Retry-After: {r.headers.get('Retry-After', 'not provided')}"
        )

        r.raise_for_status()
        
        body = r.json()
        body = body if isinstance(body, list) else [body]
        if len(body) != len(chunk):
            raise ValueError(f"expected {len(chunk)} locations, got {len(body)}")
        out.extend(body)
        if i + 150 < len(points):
            await asyncio.sleep(2)
    return out


def pack(responses, variables):
    """Align every location on one time axis; missing values stay None."""
    times = responses[0]["hourly"]["time"]
    data = {v: [] for v in variables}
    for resp in responses:
        h = resp["hourly"]
        for v in variables:
            lookup = dict(zip(h["time"], h.get(v) or []))
            data[v].append([lookup.get(t) for t in times])
    return {"times": times, **data}


async def fetch_forecast(points):
    extra = {"wind_speed_unit": "kn"}
    if config.MODEL:
        extra["models"] = config.MODEL
    async with httpx.AsyncClient(timeout=60) as client:
        return pack(await _fetch(client, FORECAST_URL, points, VARS, extra), VARS)


async def fetch_marine(points):
    async with httpx.AsyncClient(timeout=60) as client:
        return pack(await _fetch(client, MARINE_URL, points, MARINE_VARS, {}), MARINE_VARS)
