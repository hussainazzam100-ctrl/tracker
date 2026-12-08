import json
import sqlite3
import zlib
from contextlib import contextmanager

from .. import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, fetched_at INTEGER, blob BLOB);
CREATE TABLE IF NOT EXISTS observations(station TEXT, time INTEGER, qnh REAL, wind_kt REAL,
  gust_kt REAL, wind_dir REAL, raw TEXT, PRIMARY KEY(station, time));
CREATE TABLE IF NOT EXISTS model_history(site TEXT, time INTEGER, pressure REAL, wind_kt REAL,
  gust_kt REAL, wind_dir REAL, rain REAL, PRIMARY KEY(site, time));
CREATE TABLE IF NOT EXISTS systems(id TEXT PRIMARY KEY, first_detected INTEGER);
CREATE TABLE IF NOT EXISTS positions(system_id TEXT, time INTEGER, lat REAL, lon REAL,
  pressure REAL, max_wind_kt REAL, level INTEGER, PRIMARY KEY(system_id, time));
CREATE TABLE IF NOT EXISTS official(id INTEGER PRIMARY KEY AUTOINCREMENT, doc TEXT);
"""


@contextmanager
def connect():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    try:
        with con:
            yield con
    finally:
        con.close()


def put_cache(key: str, fetched_at: int, data) -> None:
    with connect() as c:
        c.execute("REPLACE INTO cache VALUES(?,?,?)",
                  (key, fetched_at, zlib.compress(json.dumps(data).encode())))


def get_cache(key: str):
    with connect() as c:
        row = c.execute("SELECT * FROM cache WHERE key=?", (key,)).fetchone()
    return (row["fetched_at"], json.loads(zlib.decompress(row["blob"]))) if row else (None, None)
