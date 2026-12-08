# Progress (8 Dec 2026)

## Done
- FastAPI backend, SQLite cache and history, per-source status and error handling
- Detector, tracker, persistent system IDs, isobars, tide-adjusted pressure change
- Dashboard: map layers, time slider, atoll panel, charts, forecast table, unit toggle, responsive layout
- 9 automated tests on synthetic data; desktop and phone layout checked in Chromium

## Not yet verified
- **Live API responses.** The build environment could not reach the weather APIs. Request parameters
  follow the published docs, but the first real run is the first real test. METAR field names
  especially need checking. Whether each airport reports regularly is also unconfirmed.
- OpenStreetMap tiles (blocked during testing)
- Detection skill against historical cyclones

## Next ideas
- Back-test thresholds with archived data
- Official bulletin ingestion, only if a documented feed exists
- Finer grid around the Maldives

## Note
The supplied specification ended partway through section 7; later requirements are not covered.
