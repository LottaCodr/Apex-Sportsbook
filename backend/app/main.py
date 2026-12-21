"""Application entry point.

Wiring only: create tables, seed, start the live simulator, mount the API
and the static frontend. All business logic lives in the layers below.
"""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import settings
from app.core.exceptions import AppException
from app.infrastructure.database import Base, SessionLocal, engine
from app.infrastructure.live_sim import run_live_simulation
from app.infrastructure.seed import seed_database
from app.infrastructure.sportradar import run_sportradar_sync

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Demo-friendly schema bootstrap. In production run `alembic upgrade head`
    # instead and remove this line (see README).
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        db.commit()
    finally:
        db.close()
    # Never combine fabricated odds/scores with an activated provider feed.
    if settings.sportradar_api_key:
        task = asyncio.create_task(run_sportradar_sync())
    else:
        task = asyncio.create_task(run_live_simulation()) if settings.live_simulation_enabled else None
    yield
    if task:
        task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.include_router(api_router, prefix="/api")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def root():
    return FileResponse(STATIC_DIR / "index.html")
