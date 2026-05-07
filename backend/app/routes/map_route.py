from fastapi import APIRouter
from ..db import get_db

router = APIRouter()


@router.get("/map")
async def get_map():
    db = await get_db()
    cur = await db.execute(
        "SELECT spotId, sectorId, currentState, lastChangeTs FROM spots ORDER BY sectorId, spotId"
    )
    rows = await cur.fetchall()
    sectors: dict[str, dict] = {}
    for r in rows:
        sec = sectors.setdefault(r["sectorId"], {"sectorId": r["sectorId"], "spots": []})
        sec["spots"].append(
            {
                "spotId": r["spotId"],
                "state": r["currentState"],
                "lastChangeTs": r["lastChangeTs"],
            }
        )
    return {"sectors": list(sectors.values())}
