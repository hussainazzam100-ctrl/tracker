# Maldives Atmospheric Watch

Educational weather monitoring. **Not a warning system.** For safety use the Maldives Meteorological Service, NDMA and IMD.

## Run (Python 3.10+, internet needed, no API keys)

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn backend.main:app --port 8000

Run these inside this folder, then open http://127.0.0.1:8000. The first fetch takes up to a minute
(reload if the page says no data). Keep the server running to build up history and tracks.

## Record an official classification (levels 4 and 5)

No machine-readable official feed is integrated, so you copy it from a bulletin yourself.
Open http://127.0.0.1:8000/docs, choose `POST /api/official`, and enter name, level (4 or 5), lat, lon,
issued_at and valid_until (with time zone, e.g. `+05:00`) and the bulletin URL on meteorology.gov.mv or imd.gov.in.
Remove an entry with `DELETE /api/official/{id}`.

## Data

| Source | Used for | Nature |
|---|---|---|
| Open-Meteo Forecast API | pressure, wind, gusts, rain | model output (past and future) |
| Open-Meteo Marine API | wave height | model output |
| NOAA AWC Data API (METAR) | airport QNH and wind | **observations** |

Open-Meteo's free tier is non-commercial and limited (10,000 location-calls/day). One refresh costs about 496,
every 2 hours. Do not run several copies from one connection.

Set `MAW_MODEL=ecmwf_ifs025` to use ECMWF open data (check that every variable is populated).
NASA satellite products are not integrated: they need accounts and do not provide the pressure fields used here.

## Detection method

Every 3 h from 48 h back to 72 h ahead, on a 2° grid (12°S-24°N, 50-96°E):
a minimum must be the lowest within about 4°, over sea, and at least 1 hPa below a 350-650 km ring.
Minima within 300 km of each other in successive steps form a track.

| Level | Requirement |
|---|---|
| 1 Potential disturbance | the minimum above |
| 2 Developing system | depth ≥2 hPa, ≥60% cyclonic wind, ≥12 h, and falling pressure or wind ≥22 kt |
| 3 Organized disturbance | depth ≥3 hPa, ≥75% cyclonic, mean rotation ≥12 kt, wind ≥25 kt, ≥24 h |
| 4, 5 | official bulletins only; the algorithm cannot assign them |

These thresholds are reasonable starting values that have **not** been validated against past cyclones.

## Limits

- A 2° grid smooths storms: expect centre errors of 100 km or more and understated peak winds.
- Near the equator the rotation test is weak.
- Systems outside or on the edge of the grid are not detected.
- Past model values are not measurements.

## Tests

    python -m pytest -q

Tests use synthetic data from `tests/synthetic.py`; the app marks such data with a banner.
