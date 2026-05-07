from fastapi import APIRouter, HTTPException, Query
from ..config import SECTORS
from ..services import recommender

router = APIRouter()


@router.get("/recommendation")
async def get_recommendation(fromSector: str = Query(..., min_length=1)):
    if fromSector not in SECTORS:
        raise HTTPException(status_code=404, detail=f"sector '{fromSector}' not found")
    payload = await recommender.get_latest(fromSector)
    if payload is None:
        raise HTTPException(
            status_code=404,
            detail=f"no recommendation logged for sector '{fromSector}' yet",
        )
    return payload
