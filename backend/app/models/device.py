# backend/app/models/device.py
"""Device model — one row per push-registered mobile device."""
from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, Index,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class Device(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    push_token = Column(String(512), nullable=True)
    platform = Column(String(16), nullable=False)
    device_fingerprint = Column(String(255), nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_devices_student_active", "student_id", "deleted_at"),
    )