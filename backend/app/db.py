import os
import aiosqlite

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS spots (
  spotId TEXT PRIMARY KEY,
  sectorId TEXT NOT NULL,
  currentState TEXT NOT NULL CHECK(currentState IN ('FREE','OCCUPIED','UNKNOWN')),
  lastChangeTs TEXT,
  lastEventId TEXT
);

CREATE TABLE IF NOT EXISTS spot_events (
  eventId TEXT PRIMARY KEY,
  ts TEXT NOT NULL,
  sectorId TEXT NOT NULL,
  spotId TEXT NOT NULL,
  state TEXT NOT NULL,
  rawPayloadJson TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_spot_ts ON spot_events(spotId, ts);
CREATE INDEX IF NOT EXISTS idx_events_sector_ts ON spot_events(sectorId, ts);

CREATE TABLE IF NOT EXISTS sector_snapshots (
  ts TEXT NOT NULL,
  sectorId TEXT NOT NULL,
  occupiedCount INTEGER NOT NULL,
  freeCount INTEGER NOT NULL,
  occupancyRate REAL NOT NULL,
  PRIMARY KEY (ts, sectorId)
);

CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tsOpen TEXT NOT NULL,
  tsClose TEXT,
  type TEXT NOT NULL CHECK(type IN ('STUCK_OCCUPIED','STUCK_FREE','FLAPPING')),
  severity TEXT NOT NULL DEFAULT 'WARN',
  sectorId TEXT,
  spotId TEXT,
  evidenceJson TEXT,
  status TEXT NOT NULL DEFAULT 'open'
);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);
CREATE INDEX IF NOT EXISTS idx_incidents_spot_status ON incidents(spotId, status);

CREATE TABLE IF NOT EXISTS recommendations_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  fromSector TEXT NOT NULL,
  recommendedSector TEXT,
  reason TEXT,
  dataJson TEXT
);
CREATE INDEX IF NOT EXISTS idx_rec_from_ts ON recommendations_log(fromSector, ts DESC);
"""


_db: aiosqlite.Connection | None = None


async def get_db() -> aiosqlite.Connection:
    global _db
    if _db is None:
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        _db = await aiosqlite.connect(DB_PATH)
        _db.row_factory = aiosqlite.Row
        await _db.execute("PRAGMA journal_mode=WAL;")
        await _db.execute("PRAGMA foreign_keys=ON;")
        await _db.executescript(SCHEMA)
        await _db.commit()
    return _db


async def close_db() -> None:
    global _db
    if _db is not None:
        await _db.close()
        _db = None
