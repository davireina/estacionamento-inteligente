from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


SpotState = Literal["FREE", "OCCUPIED", "UNKNOWN"]
EventSource = Literal["sensor", "gateway"]


class SpotEvent(BaseModel):
    eventId: str
    ts: datetime
    sectorId: str
    spotId: str
    state: SpotState
    source: EventSource = "sensor"


class SpotInfo(BaseModel):
    spotId: str
    sectorId: str
    state: SpotState
    lastChangeTs: Optional[datetime] = None


class SectorSummary(BaseModel):
    sectorId: str
    occupiedCount: int
    freeCount: int
    occupancyRate: float
    lastUpdateTs: Optional[datetime] = None


class Recommendation(BaseModel):
    fromSector: str
    recommendedSector: Optional[str]
    reason: str
    ts: datetime


class Incident(BaseModel):
    id: int
    tsOpen: datetime
    tsClose: Optional[datetime] = None
    type: Literal["STUCK_OCCUPIED", "STUCK_FREE", "FLAPPING"]
    severity: str
    sectorId: Optional[str] = None
    spotId: Optional[str] = None
    evidence: Optional[dict] = Field(default=None, alias="evidenceJson")
    status: str

    class Config:
        populate_by_name = True
