# backend/app/main.py
"""
ZKAttend backend entry point.

Step 5 changes:
  - CORS uses settings.CORS_ORIGINS (comma-separated env var).
    In prod: must be explicit (no wildcard) — config fails-fast if not.
    In local: default ["*"] for dev convenience.
"""
import asyncio
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .core.database import (
    engine, Base, _ensure_unique_active_session_index, SessionLocal,
)
from .models import (
    Company, Student, Session, Heartbeat, Anomaly,
    Internship, InternshipAssignment, WiFiTemplate, WiFiVerification,
)
from .api import router as api_router
from .services.challenges import sweep_expired_challenges
from .services.auto_logout import sweep_auto_logout


logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)
_ensure_unique_active_session_index()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,   # ⭐ Step 5
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


# ---------------------------------------------------------------
# Background sweeper
# ---------------------------------------------------------------
_sweeper_task: asyncio.Task | None = None


async def _challenge_sweeper():
    interval = max(5, settings.V2_CHALLENGE_SWEEP_INTERVAL_SEC)
    logger.info(f"⏱  Sweeper started (every {interval}s)")
    try:
        while True:
            await asyncio.sleep(interval)
            try:
                db = SessionLocal()
                try:
                    n_ch = sweep_expired_challenges(db)
                    n_lo = sweep_auto_logout(db)
                    if n_ch or n_lo:
                        db.commit()
                        logger.info(
                            f"⏱  Swept {n_ch} expired challenge(s), "
                            f"auto-logged-out {n_lo} session(s)"
                        )
                except Exception as e:
                    db.rollback()
                    logger.exception(f"⚠️ Sweeper iteration failed: {e}")
                finally:
                    db.close()
            except Exception as e:
                logger.exception(f"⚠️ Sweeper outer error: {e}")
    except asyncio.CancelledError:
        logger.info("⏱  Sweeper cancelled")
        raise


@app.on_event("startup")
async def _start_sweeper():
    global _sweeper_task
    _sweeper_task = asyncio.create_task(_challenge_sweeper())
    logger.info("⏱  Sweeper scheduled")


@app.on_event("shutdown")
async def _stop_sweeper():
    global _sweeper_task
    if _sweeper_task and not _sweeper_task.done():
        _sweeper_task.cancel()
        try:
            await _sweeper_task
        except asyncio.CancelledError:
            pass
        _sweeper_task = None


# ---------------------------------------------------------------
# Health
# ---------------------------------------------------------------
def _db_dialect() -> str:
    return settings.DATABASE_URL.split("://", 1)[0]


@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "database": _db_dialect()}


@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "database": _db_dialect()}