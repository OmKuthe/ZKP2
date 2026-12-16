"""
Database configuration.
Uses SQLite for development, PostgreSQL for production.
"""
from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
import logging

from .config import settings

logger = logging.getLogger(__name__)

# Use SQLite for development
# Switch to PostgreSQL by changing DATABASE_URL
DATABASE_URL = settings.DATABASE_URL

# SQLite specific settings
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False}  # Needed for SQLite
    )
else:
    engine = create_engine(DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def _ensure_unique_active_session_index():
    """
    Idempotent safety net. The index is also declared in the Session model,
    but this guarantees it exists even on existing databases that predate
    the model change.
    """
    with engine.connect() as conn:
        try:
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ix_one_active_session_per_student "
                "ON sessions (student_id) WHERE status = 'active'"
            ))
            conn.commit()
            logger.info("✅ Unique index ensured")
        except Exception as e:
            logger.error(f"⚠️ Could not create unique index: {e}")



def get_db():
    """Dependency for getting database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()