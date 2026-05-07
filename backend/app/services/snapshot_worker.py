import asyncio
import logging
from datetime import datetime, timezone

from ..db import get_db
from ..config import SPOTS_PER_SECTOR

log = logging.getLogger("snapshots")


async def snapshot_loop() -> None:
    """A cada 60s reais grava sector_snapshots."""
    while True:
        try:
            await _snapshot_once()
        except Exception:
            log.exception("snapshot error")
        await asyncio.sleep(60)


async def _snapshot_once() -> None:
    db = await get_db()
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = await db.execute(
        "SELECT sectorId, "
        "  SUM(CASE WHEN currentState='OCCUPIED' THEN 1 ELSE 0 END) AS occupied, "
        "  SUM(CASE WHEN currentState='FREE' THEN 1 ELSE 0 END) AS free "
        "FROM spots GROUP BY sectorId"
    )
    rows = await cur.fetchall()
    for r in rows:
        occ = int(r["occupied"] or 0)
        fre = int(r["free"] or 0)
        rate = occ / SPOTS_PER_SECTOR
        await db.execute(
            "INSERT OR REPLACE INTO sector_snapshots (ts, sectorId, occupiedCount, freeCount, occupancyRate) "
            "VALUES (?, ?, ?, ?, ?)",
            (ts, r["sectorId"], occ, fre, rate),
        )
    await db.commit()
