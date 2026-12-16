# backend/app/models/audit.py
"""AuditLog + SchemaMigration models."""
from sqlalchemy import (
    Column, Integer, String, DateTime, JSON, ForeignKey, Index,
)
from sqlalchemy.sql import func

from .base import Base, TimestampMixin


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    action = Column(String(64), nullable=False)
    entity_type = Column(String(32), nullable=False)
    entity_id = Column(Integer, nullable=False)
    payload_json = Column(JSON, nullable=True)

    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        Index("ix_audit_actor_time", "actor_user_id", "created_at"),
    )


class SchemaMigration(Base):
    """Idempotency guard for migration scripts."""
    __tablename__ = "schema_migrations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(64), unique=True, nullable=False)
    applied_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )