# backend/app/models/verification.py
"""
Verification-event tables (previously in models_v2.py):
  - ZkpVerification
  - FaceVerification
  - VerificationEvent
"""
import enum
from sqlalchemy import (
    Column, Integer, String, Boolean, Float, DateTime, Text, JSON, ForeignKey,
    Enum as SAEnum, CheckConstraint, Index,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class VerificationLayer(str, enum.Enum):
    zkp = "zkp"
    face = "face"
    wifi = "wifi"
    chain = "chain"


class VerificationEventType(str, enum.Enum):
    attempt = "attempt"
    success = "success"
    failure = "failure"
    challenge_sent = "challenge_sent"
    challenge_passed = "challenge_passed"
    challenge_failed = "challenge_failed"


class ZkpVerification(Base, TimestampMixin):
    __tablename__ = "zkp_verifications"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    purpose = Column(String(16), nullable=False)
    valid = Column(Boolean, nullable=False)
    message = Column(Text, nullable=True)
    public_signals = Column(JSON, nullable=True)
    actual_distance = Column(Float, nullable=True)
    radius = Column(Float, nullable=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, index=True)

    session = relationship("Session", back_populates="zkp_verifications")

    __table_args__ = (
        CheckConstraint("purpose IN ('entry', 'exit', 'reverify')", name="ck_zkp_purpose"),
    )


class FaceVerification(Base, TimestampMixin):
    __tablename__ = "face_verifications"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    event_type = Column(String(32), nullable=False)
    passed = Column(Boolean, nullable=False)
    attempts = Column(Integer, nullable=False, default=1)
    occurred_at = Column(DateTime(timezone=True), nullable=False, index=True)

    session = relationship("Session", back_populates="face_verifications")

    __table_args__ = (
        CheckConstraint("attempts > 0", name="ck_face_attempts"),
    )


class VerificationEvent(Base, TimestampMixin):
    """Normalized timeline across all layers (index + join source)."""
    __tablename__ = "verification_events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    layer = Column(
        SAEnum(VerificationLayer, native_enum=False, length=16),
        nullable=False,
    )
    event_type = Column(
        SAEnum(VerificationEventType, native_enum=False, length=32),
        nullable=False,
    )
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    source_table = Column(String(32), nullable=False)
    source_id = Column(Integer, nullable=False)

    session = relationship("Session", back_populates="verification_events")

    __table_args__ = (
        Index("ix_verif_events_session_layer_time",
              "session_id", "layer", "occurred_at"),
        Index("ix_verif_events_source", "source_table", "source_id"),
        CheckConstraint(
            "layer IN ('zkp', 'face', 'wifi', 'chain')", name="ck_verif_layer",
        ),
    )