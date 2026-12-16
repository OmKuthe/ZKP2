# backend/app/models/anomaly.py
"""
Anomaly model — Layer 4: flags suspicious events for admin review.

Unified version (no more V1 `resolved` vs V2 `status` split).

Status lifecycle:
  open → reviewed → resolved  (or dismissed)

Anomalies are deduplicated by (session_id, type, status='open') via a
partial unique index.
"""
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey,
    CheckConstraint, Index,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class AnomalyType(str):
    WIFI_MISMATCH = "wifi_mismatch"
    CONTINUITY_GAP = "continuity_gap"
    REVERIFY_TIMEOUT = "reverify_timeout"
    GEOFENCE_VIOLATION = "geofence_violation"
    FACE_FAILED = "face_failed"


class AnomalyStatus(str):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"
    RESOLVED = "resolved"
    VALID = {OPEN, REVIEWED, DISMISSED, RESOLVED}


class AnomalySeverity(str):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    VALID = {LOW, MEDIUM, HIGH, CRITICAL}


class Anomaly(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "anomalies"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )

    type = Column(String(64), nullable=False, index=True)
    severity = Column(String(16), nullable=False, default=AnomalySeverity.MEDIUM, index=True)
    description = Column(Text, nullable=True)

    # Review workflow
    status = Column(String(16), nullable=False, default=AnomalyStatus.OPEN, index=True)
    reviewed_by = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    review_note = Column(Text, nullable=True)

    session = relationship("Session", back_populates="anomalies")
    reviewer = relationship("User", foreign_keys=[reviewed_by])

    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'reviewed', 'dismissed', 'resolved')",
            name="ck_anomaly_status",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_anomaly_severity",
        ),
        # Dedup: at most one open anomaly of the same type per session
        Index(
            "ix_one_open_anomaly_per_session_type",
            "session_id", "type",
            unique=True,
            sqlite_where=(Column("status") == "open"),
            postgresql_where=(Column("status") == "open"),
        ),
    )

    def __repr__(self):
        return f"<Anomaly(id={self.id}, type='{self.type}', status='{self.status}')>"