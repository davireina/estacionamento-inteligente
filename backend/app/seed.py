from .db import get_db
from .config import SECTORS, SPOTS_PER_SECTOR


async def seed_spots() -> None:
    db = await get_db()
    cur = await db.execute("SELECT COUNT(*) AS c FROM spots")
    row = await cur.fetchone()
    if row and row["c"] >= len(SECTORS) * SPOTS_PER_SECTOR:
        return
    rows = []
    for sector in SECTORS:
        for i in range(1, SPOTS_PER_SECTOR + 1):
            spot_id = f"{sector}-{i:02d}"
            rows.append((spot_id, sector, "FREE", None, None))
    await db.executemany(
        "INSERT OR IGNORE INTO spots (spotId, sectorId, currentState, lastChangeTs, lastEventId) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    await db.commit()
