from fastapi import APIRouter, HTTPException, Query
from ..db import get_db
from ..config import SPOTS_PER_SECTOR, SECTORS

router = APIRouter()


@router.get("/sectors")
async def list_sectors():
    db = await get_db()
    cur = await db.execute(
        "SELECT sectorId, "
        "  SUM(CASE WHEN currentState='OCCUPIED' THEN 1 ELSE 0 END) AS occupied, "
        "  SUM(CASE WHEN currentState='FREE' THEN 1 ELSE 0 END) AS free, "
        "  MAX(lastChangeTs) AS lastUpdateTs "
        "FROM spots GROUP BY sectorId ORDER BY sectorId"
    )
    rows = await cur.fetchall()
    out = []
    for r in rows:
        occ = int(r["occupied"] or 0)
        fre = int(r["free"] or 0)
        out.append(
            {
                "sectorId": r["sectorId"],
                "occupiedCount": occ,
                "freeCount": fre,
                "occupancyRate": round(occ / SPOTS_PER_SECTOR, 3),
                "lastUpdateTs": r["lastUpdateTs"],
            }
        )
    return out


@router.get("/sectors/{sector_id}/spots")
async def sector_spots(sector_id: str):
    if sector_id not in SECTORS:
        raise HTTPException(status_code=404, detail=f"sector '{sector_id}' not found")
    db = await get_db()
    cur = await db.execute(
        "SELECT spotId, currentState AS state, lastChangeTs FROM spots "
        "WHERE sectorId=? ORDER BY spotId",
        (sector_id,),
    )
    rows = await cur.fetchall()
    return [dict(r) for r in rows]


@router.get("/sectors/{sector_id}/free-spots")
async def sector_free_spots(sector_id: str, limit: int = Query(10, ge=1, le=30)):
    if sector_id not in SECTORS:
        raise HTTPException(status_code=404, detail=f"sector '{sector_id}' not found")
    db = await get_db()
    cur = await db.execute(
        "SELECT spotId, currentState AS state, lastChangeTs FROM spots "
        "WHERE sectorId=? AND currentState='FREE' "
        "ORDER BY (lastChangeTs IS NULL) DESC, lastChangeTs ASC LIMIT ?",
        (sector_id, limit),
    )
    rows = await cur.fetchall()
    return [dict(r) for r in rows]
