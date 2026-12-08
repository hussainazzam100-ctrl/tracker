import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.database import db
from backend.detection import contours, detector
from backend.services import analysis, metar, openmeteo
from tests import synthetic


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setenv("MAW_NO_FETCH", "1")
    from backend.main import app
    with TestClient(app) as c:
        yield c


def test_no_data_is_an_error_not_a_calm_day(client):
    assert client.get("/api/dashboard").status_code == 503


def test_detects_and_tracks_moving_low(client):
    synthetic.load(db)
    body = client.get("/api/dashboard").json()
    s = next(s for s in body["systems"] if not s["forecast_only"])
    assert abs(s["current"]["lat"] - 5) < 1 and abs(s["current"]["lon"] - 82) < 1.5
    assert s["level"] in (2, 3) and s["movement"]["direction"] in ("W", "WNW")
    again = client.get("/api/dashboard").json()
    assert s["id"] in [x["id"] for x in again["systems"]]


def test_algorithm_never_claims_official_level():
    extreme = {"depth": 30, "circulation": 1, "tangential_kt": 80, "inflow_kt": 20,
               "max_wind_kt": 120, "change_24h": -20}
    assert detector.classify(extreme, 100)[0] == 3


def test_flat_field_has_no_systems():
    p = np.full(analysis.SHAPE, 1010.0)
    assert detector.find_minima(config.LATS, config.LONS, p, p * 0 + 5, p * 0) == []


def test_missing_values():
    p = np.full(analysis.SHAPE, np.nan)
    assert detector.find_minima(config.LATS, config.LONS, p, p, p) == []
    assert contours.isobars(config.LATS, config.LONS, p) == []
    packed = openmeteo.pack([{"hourly": {"time": [1, 2], "pressure_msl": [1000, None]}}], ["pressure_msl", "precipitation"])
    assert packed["precipitation"] == [[None, None]]


def test_tide_adjustment_removes_daily_cycle():
    sites = synthetic.make([(-10, 55)])
    delta, adj = analysis.pressure_changes(analysis.site_frame(sites, 0), 60)
    assert abs(adj) < 0.2


def test_metar_parse():
    row = metar.parse({"icaoId": "VRMM", "obsTime": 100, "wdir": "VRB", "wspd": 3, "rawOb": "VRMM 080800Z VRB03KT Q1009"})
    assert row[2] == 1009 and row[5] is None
    assert metar.parse({}) is None


def test_official_requires_official_source(client):
    doc = {"name": "X", "level": 4, "lat": 5, "lon": 80, "issued_at": "2026-01-01T00:00:00Z",
           "valid_until": "2099-01-01T00:00:00Z", "source_url": "https://example.com/a"}
    assert client.post("/api/official", json=doc).status_code == 422
    doc["source_url"] = "https://www.meteorology.gov.mv/x"
    assert client.post("/api/official", json=doc).status_code == 201
    assert len(analysis.official_active(time.time())) == 1


def test_all_endpoints(client):
    synthetic.load(db)
    for url in ("/api/status", "/api/map?offset=0", "/api/map?offset=72", "/api/series/K", "/"):
        assert client.get(url).status_code == 200, url
    assert client.get("/api/map?offset=0").json()["kind"] == "model_analysis"
    assert client.get("/api/map?offset=6").json()["kind"] == "forecast"
