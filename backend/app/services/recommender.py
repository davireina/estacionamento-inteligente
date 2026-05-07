import json
import logging
from datetime import datetime, timezone

from ..db import get_db
from ..config import SECTORS, SPOTS_PER_SECTOR, OCCUPANCY_THRESHOLD

log = logging.getLogger("recommender")


async def _sector_counts() -> dict[str, dict]:
    db = await get_db()
    cur = await db.execute(
        "SELECT sectorId, "
        "  SUM(CASE WHEN currentState='OCCUPIED' THEN 1 ELSE 0 END) AS occupied, "
        "  SUM(CASE WHEN currentState='FREE' THEN 1 ELSE 0 END) AS free "
        "FROM spots GROUP BY sectorId"
    )
    rows = await cur.fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        occ = int(r["occupied"] or 0)
        fre = int(r["free"] or 0)
        out[r["sectorId"]] = {
            "occupied": occ,
            "free": fre,
            "rate": occ / SPOTS_PER_SECTOR,
        }
    return out


async def maybe_recommend(from_sector: str, mqtt_publisher=None) -> dict | None:
    """Avalia regra R-OP1 para `from_sector`. Se >= 0.90, gera recomendação,
    grava no banco e (se houver publisher) publica em MQTT.
    """
    counts = await _sector_counts()
    if from_sector not in counts:
        return None
    if counts[from_sector]["rate"] < OCCUPANCY_THRESHOLD:
        return None

    candidates = [
        (s, counts[s]["free"]) for s in SECTORS
        if s != from_sector and counts.get(s, {}).get("free", 0) > 0
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda x: (-x[1], x[0]))
    rec_sector, rec_free = candidates[0]

    rate_pct = int(round(counts[from_sector]["rate"] * 100))
    payload = {
        "fromSector": from_sector,
        "recommendedSector": rec_sector,
        "reason": f"Sector {from_sector} at {rate_pct}% occupancy; Sector {rec_sector} has {rec_free} free spots",
        "ts": datetime.now(timezone.utc).isoformat(),
    }

    db = await get_db()
    await db.execute(
        "INSERT INTO recommendations_log (ts, fromSector, recommendedSector, reason, dataJson) "
        "VALUES (?, ?, ?, ?, ?)",
        (payload["ts"], from_sector, rec_sector, payload["reason"], json.dumps(payload)),
    )
    await db.commit()

    if mqtt_publisher is not None:
        try:
            await mqtt_publisher(payload)
        except Exception:
            log.exception("failed to publish recommendation to MQTT")

    log.info("recommendation: %s -> %s", from_sector, rec_sector)
    return payload


async def get_latest(from_sector: str) -> dict | None:
    db = await get_db()
    cur = await db.execute(
        "SELECT dataJson FROM recommendations_log WHERE fromSector=? ORDER BY ts DESC LIMIT 1",
        (from_sector,),
    )
    row = await cur.fetchone()
    if not row:
        return None
    return json.loads(row["dataJson"])
