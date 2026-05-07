import asyncio
import json
import logging
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Deque

from ..db import get_db
from ..config import (
    STUCK_OCCUPIED_REAL_S,
    STUCK_FREE_REAL_S,
    FLAPPING_WINDOW_REAL_S,
    FLAPPING_MIN_TRANSITIONS,
)

log = logging.getLogger("incidents")


class SpotMemory:
    __slots__ = ("last_state", "last_change_ts", "transitions")

    def __init__(self) -> None:
        self.last_state: str | None = None
        self.last_change_ts: datetime | None = None
        # janela de timestamps reais (não simulados) das transições recentes
        self.transitions: Deque[datetime] = deque(maxlen=20)


_memory: dict[str, SpotMemory] = defaultdict(SpotMemory)


def record_event(spot_id: str, state: str, ts: datetime, real_now: datetime) -> bool:
    """Atualiza memória do spot. Retorna True se foi uma transição real (state mudou)."""
    mem = _memory[spot_id]
    if mem.last_state is None:
        mem.last_state = state
        mem.last_change_ts = real_now
        return False
    if mem.last_state != state:
        mem.last_state = state
        mem.last_change_ts = real_now
        mem.transitions.append(real_now)
        return True
    return False


async def _has_open_incident(db, spot_id: str, type_: str) -> bool:
    cur = await db.execute(
        "SELECT 1 FROM incidents WHERE spotId=? AND type=? AND status='open' LIMIT 1",
        (spot_id, type_),
    )
    return (await cur.fetchone()) is not None


async def _open_incident(db, spot_id: str, sector_id: str, type_: str, evidence: dict) -> None:
    if await _has_open_incident(db, spot_id, type_):
        return
    ts = datetime.now(timezone.utc).isoformat()
    await db.execute(
        "INSERT INTO incidents (tsOpen, type, severity, sectorId, spotId, evidenceJson, status) "
        "VALUES (?, ?, 'WARN', ?, ?, ?, 'open')",
        (ts, type_, sector_id, spot_id, json.dumps(evidence)),
    )
    await db.commit()
    log.warning("incident opened: %s %s %s", type_, spot_id, evidence)


async def _close_incidents_of_type(db, spot_id: str, type_: str) -> None:
    ts = datetime.now(timezone.utc).isoformat()
    await db.execute(
        "UPDATE incidents SET status='closed', tsClose=? "
        "WHERE spotId=? AND type=? AND status='open'",
        (ts, spot_id, type_),
    )
    await db.commit()


async def evaluate_loop() -> None:
    """Worker periódico (cada 5s reais) que detecta stuck/flapping e fecha incidentes resolvidos."""
    while True:
        try:
            await _evaluate_once()
        except Exception:
            log.exception("incident evaluator error")
        await asyncio.sleep(5)


async def _evaluate_once() -> None:
    db = await get_db()
    now = datetime.now(timezone.utc)

    # carrega estado atual do banco (autoritativo) + sectorId
    cur = await db.execute("SELECT spotId, sectorId, currentState, lastChangeTs FROM spots")
    rows = await cur.fetchall()

    for r in rows:
        spot_id = r["spotId"]
        sector_id = r["sectorId"]
        state = r["currentState"]
        last_change = r["lastChangeTs"]

        mem = _memory[spot_id]
        # se não vimos eventos ainda, sincroniza memória com o banco
        if mem.last_state is None and state != "UNKNOWN":
            mem.last_state = state
            try:
                mem.last_change_ts = (
                    datetime.fromisoformat(last_change.replace("Z", "+00:00"))
                    if last_change
                    else now
                )
            except Exception:
                mem.last_change_ts = now

        ref_ts = mem.last_change_ts or now
        elapsed = (now - ref_ts).total_seconds()

        # STUCK_OCCUPIED
        if state == "OCCUPIED" and elapsed >= STUCK_OCCUPIED_REAL_S:
            await _open_incident(
                db, spot_id, sector_id, "STUCK_OCCUPIED",
                {"elapsedRealSeconds": elapsed, "since": ref_ts.isoformat()},
            )
        else:
            await _close_incidents_of_type(db, spot_id, "STUCK_OCCUPIED")

        # STUCK_FREE
        if state == "FREE" and elapsed >= STUCK_FREE_REAL_S:
            await _open_incident(
                db, spot_id, sector_id, "STUCK_FREE",
                {"elapsedRealSeconds": elapsed, "since": ref_ts.isoformat()},
            )
        else:
            await _close_incidents_of_type(db, spot_id, "STUCK_FREE")

        # FLAPPING: contar transições nos últimos FLAPPING_WINDOW_REAL_S
        cutoff = now.timestamp() - FLAPPING_WINDOW_REAL_S
        recent = [t for t in mem.transitions if t.timestamp() >= cutoff]
        if len(recent) >= FLAPPING_MIN_TRANSITIONS:
            await _open_incident(
                db, spot_id, sector_id, "FLAPPING",
                {
                    "transitionsInWindow": len(recent),
                    "windowSeconds": FLAPPING_WINDOW_REAL_S,
                },
            )
        else:
            await _close_incidents_of_type(db, spot_id, "FLAPPING")
