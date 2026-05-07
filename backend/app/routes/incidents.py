import json
from fastapi import APIRouter, Query
from ..db import get_db

router = APIRouter()


@router.get("/incidents")
async def list_incidents(status: str = Query("open", pattern="^(open|closed|all)$")):
    db = await get_db()
    if status == "all":
        cur = await db.execute(
            "SELECT id, tsOpen, tsClose, type, severity, sectorId, spotId, evidenceJson, status "
            "FROM incidents ORDER BY id DESC"
        )
    else:
        cur = await db.execute(
            "SELECT id, tsOpen, tsClose, type, severity, sectorId, spotId, evidenceJson, status "
            "FROM incidents WHERE status=? ORDER BY id DESC",
            (status,),
        )
    rows = await cur.fetchall()
    out = []
    for r in rows:
        item = dict(r)
        if item.get("evidenceJson"):
            try:
                item["evidence"] = json.loads(item["evidenceJson"])
            except Exception:
                item["evidence"] = None
        item.pop("evidenceJson", None)
        out.append(item)
    return out
