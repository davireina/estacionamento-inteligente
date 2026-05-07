import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import LOG_LEVEL
from .db import get_db, close_db
from .seed import seed_spots
from .mqtt_ingest import run_client as run_mqtt_client
from .services.incident_detector import evaluate_loop as incidents_loop
from .services.snapshot_worker import snapshot_loop
from .routes.map_route import router as map_router
from .routes.sectors import router as sectors_router
from .routes.reports import router as reports_router
from .routes.incidents import router as incidents_router
from .routes.recommendation import router as recommendation_router

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_db()
    await seed_spots()
    log.info("DB ready, spots seeded")

    tasks = [
        asyncio.create_task(run_mqtt_client(), name="mqtt-client"),
        asyncio.create_task(incidents_loop(), name="incident-detector"),
        asyncio.create_task(snapshot_loop(), name="snapshot-worker"),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        for t in tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
        await close_db()


app = FastAPI(title="Smart Parking API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


app.include_router(map_router, prefix="/api/v1")
app.include_router(sectors_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")
app.include_router(incidents_router, prefix="/api/v1")
app.include_router(recommendation_router, prefix="/api/v1")


# Frontend SPA: servido em / (index.html) e /static/* (assets)
FRONTEND_DIR = os.environ.get("FRONTEND_DIR", "/app/frontend")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/")
    async def index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
