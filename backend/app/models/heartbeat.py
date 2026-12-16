# backend/app/models/heartbeat.py
"""
Heartbeat model — Layer 2: continuous presence proof via SHA-256 hash chain.

Renamed from `ContinuityCheck` (table `continuity_checks` → `heartbeats`)
to match V2 naming. The `Heartbeat` class is the canonical name.
"""
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Float, Text, ForeignKey,
    CheckConstraint,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class Heartbeat(Base, TimestampMixin):
    __tablename__ = "heartbeats"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )

    # Sequence
    sequence_num = Column(Integer, nullable=False)
    hash = Column(String(128), nullable=False)
    prev_hash = Column(String(128), nullable=True)
    valid = Column(Boolean, nullable=False, default=False, index=True)

    # Timestamps
    client_reported_at = Column(DateTime(timezone=True), nullable=False)
    server_received_at = Column(DateTime(timezone=True), nullable=True)

    # Diagnostics
    status = Column(String(32), nullable=False, default="pending", index=True)
    message = Column(Text, nullable=True)
    environment_overlap = Column(Float, nullable=True)
    proof_hash = Column(String(128), nullable=True)
    backfilled = Column(Boolean, nullable=False, default=False)

    session = relationship("Session", back_populates="heartbeats")

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'verified', 'failed', 'backfilled')",
            name="ck_heartbeat_status",
        ),
    )

    def __repr__(self):
        return f"<Heartbeat(id={self.id}, seq={self.sequence_num}, valid={self.valid})>"