# backend/app/models/session.py
"""
Session model — a single attendance session from check-in to check-out.

Changes vs V1:
  - Soft delete
  - CHECK constraints for status
  - Relationship to new Heartbeat model (renamed from ContinuityCheck)
  - Preserves all V1 fields for backward compat
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey,
    Text, CheckConstraint, Index,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class SessionStatus(str):
    ACTIVE = "active"
    CLOSED = "closed"
    FLAGGED = "flagged"
    ABANDONED = "abandoned"
    VALID = {ACTIVE, CLOSED, FLAGGED, ABANDONED}


class Session(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(64), unique=True, index=True, nullable=False)

    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    internship_id = Column(
        Integer, ForeignKey("internships.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    device_id = Column(
        Integer, ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )

    entry_time = Column(DateTime(timezone=True), nullable=False)
    exit_time = Column(DateTime(timezone=True), nullable=True)
    total_duration_seconds = Column(Float, nullable=True)

    status = Column(String(16), nullable=False, default=SessionStatus.ACTIVE, index=True)

    # QR
    qr_token = Column(String(64), nullable=True)
    qr_challenge_id = Column(String(64), nullable=True)

    # Hash chain
    hash_chain_seed = Column(String(128), nullable=True)
    hash_counter = Column(Integer, nullable=False, default=0)
    hash_chain_length = Column(Integer, nullable=False, default=100)
    last_hash_check = Column(DateTime(timezone=True), nullable=True)
    check_interval_seconds = Column(Integer, nullable=False, default=60)

    # Environment commitment (legacy)
    environment_commitment = Column(String(255), nullable=True)
    environment_features = Column(Text, nullable=True)

    # Wi-Fi rollups
    last_wifi_score = Column(Float, nullable=True)
    last_wifi_check = Column(DateTime(timezone=True), nullable=True)
    wifi_fail_count = Column(Integer, nullable=False, default=0)
    wifi_verified_count = Column(Integer, nullable=False, default=0)
    has_wifi_template = Column(Boolean, nullable=False, default=False)

    # Face
    face_verified = Column(Boolean, nullable=True)
    face_verified_at = Column(DateTime(timezone=True), nullable=True)

    # Layer rollups (populated at session close)
    zkp_verified = Column(Boolean, nullable=True)
    wifi_verified = Column(Boolean, nullable=True)
    chain_verified = Column(Boolean, nullable=True)
    overall_verified = Column(Boolean, nullable=True)

    # ---- Relationships ----
    student = relationship("Student", back_populates="sessions")
    company = relationship("Company", back_populates="sessions")
    internship = relationship("Internship")
    device = relationship("Device")
    heartbeats = relationship(
        "Heartbeat", back_populates="session",
        cascade="all, delete-orphan",
        order_by="Heartbeat.sequence_num",
    )
    wifi_template = relationship(
        "WiFiTemplate", back_populates="session",
        uselist=False, cascade="all, delete-orphan",
    )
    wifi_verifications = relationship(
        "WiFiVerification", back_populates="session",
        cascade="all, delete-orphan",
    )
    anomalies = relationship(
        "Anomaly", back_populates="session",
        cascade="all, delete-orphan",
    )
    challenges = relationship(
        "PresenceChallenge", back_populates="session",
        cascade="all, delete-orphan",
    )
    zkp_verifications = relationship(
        "ZkpVerification", back_populates="session",
        cascade="all, delete-orphan",
    )
    face_verifications = relationship(
        "FaceVerification", back_populates="session",
        cascade="all, delete-orphan",
    )
    verification_events = relationship(
        "VerificationEvent", back_populates="session",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'closed', 'flagged', 'abandoned')",
            name="ck_session_status",
        ),
        # One active session per student (race-safe)
        Index(
            "ix_one_active_session_per_student",
            "student_id",
            unique=True,
            sqlite_where=(Column("status") == "active"),
            postgresql_where=(Column("status") == "active"),
        ),
    )

    def __repr__(self):
        return f"<Session(id={self.id}, session_id='{self.session_id}', status='{self.status}')>"