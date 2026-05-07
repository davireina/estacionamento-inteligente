from fastapi import APIRouter, HTTPException, Query
from ..db import get_db
from ..config import SECTORS

router = APIRouter()


@router.get("/reports/turnover")
async def turnover(
    sectorId: str = Query(..., min_length=1),
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
):
    if sectorId not in SECTORS:
        raise HTTPException(status_code=404, detail=f"sector '{sectorId}' not found")

    db = await get_db()
    # turnover = nº de transições FREE->OCCUPIED no intervalo
    # estratégia: para cada vaga, ordenar eventos no intervalo e contar bordas FREE->OCCUPIED.
    cur = await db.execute(
        "SELECT spotId, ts, state FROM spot_events "
        "WHERE sectorId=? AND ts >= ? AND ts <= ? "
        "ORDER BY spotId, ts",
        (sectorId, from_, to),
    )
    rows = await cur.fetchall()

    transitions = 0
    per_spot: dict[str, int] = {}
    last_state_by_spot: dict[str, str] = {}
    for r in rows:
        spot = r["spotId"]
        st = r["state"]
        prev = last_state_by_spot.get(spot)
        if prev == "FREE" and st == "OCCUPIED":
            transitions += 1
            per_spot[spot] = per_spot.get(spot, 0) + 1
        last_state_by_spot[spot] = st

    return {
        "sectorId": sectorId,
        "from": from_,
        "to": to,
        "turnover": transitions,
        "perSpot": per_spot,
    }
