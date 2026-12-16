# backend/app/models/challenge.py
"""PresenceChallenge model — Layer 4 re-verify lifecycle."""
import enum
from sqlalchemy import (
    Column, Integer, DateTime, ForeignKey,
    Enum as SAEnum, CheckConstraint, Index,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class ChallengeStatus(str, enum.Enum):
    pending = "pending"
    passed = "passed"
    failed = "failed"
    expired = "expired"


class PresenceChallenge(Base, TimestampMixin):
    __tablename__ = "presence_challenges"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    device_id = Column(
        Integer, ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    issued_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    responded_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(
        SAEnum(ChallengeStatus, native_enum=False, length=16),
        nullable=False, default=ChallengeStatus.pending, index=True,
    )

    session = relationship("Session", back_populates="challenges")

    __table_args__ = (
        Index("ix_challenges_session_status", "session_id", "status"),
        Index("ix_challenges_status_expires", "status", "expires_at"),
        CheckConstraint(
            "status IN ('pending', 'passed', 'failed', 'expired')",
            name="ck_challenge_status",
        ),
    )