# backend/app/models/wifi.py
"""
WiFiTemplate + WiFiVerification models — Layer 3: JSR fingerprinting.

Privacy note: `template_data` stores a JSON array of APRs. The BSSID
must be hashed before storage (privacy claim). Encryption at rest is
recommended (not yet implemented).

Step 1B: re-added `captured_at` (WiFiTemplate) and `checked_at`
  (WiFiVerification) — routes/wifi.py writes both, and the schemas
  `WiFiTemplateInfo` / `WiFiVerificationInfo` expose them. Previously
  only `TimestampMixin`'s created_at/updated_at existed, so the routes
  raised TypeError: invalid keyword argument.
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey,
    CheckConstraint, UniqueConstraint,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class WiFiTemplate(Base, TimestampMixin):
    __tablename__ = "wifi_templates"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )

    template_data = Column(Text, nullable=False)
    ap_count = Column(Integer, nullable=False, default=0)
    threshold = Column(Float, nullable=False, default=0.7)
    rssi_tolerance = Column(Float, nullable=False, default=0.1)
    is_valid = Column(Boolean, nullable=False, default=True)
    status = Column(String(16), nullable=False, default="active")

    # When this template was captured (routes/wifi.py passes this kwarg)
    captured_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    session = relationship("Session", back_populates="wifi_template")

    __table_args__ = (
        CheckConstraint("ap_count >= 0", name="ck_wifi_ap_count"),
        CheckConstraint("threshold BETWEEN 0 AND 1", name="ck_wifi_threshold"),
    )

    def __repr__(self):
        return f"<WiFiTemplate(id={self.id}, aps={self.ap_count}, valid={self.is_valid})>"


class WiFiVerification(Base, TimestampMixin):
    __tablename__ = "wifi_verifications"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer, ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    template_id = Column(
        Integer, ForeignKey("wifi_templates.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )

    fingerprint_data = Column(Text, nullable=False)
    ap_count = Column(Integer, nullable=False, default=0)
    jsr_score = Column(Float, nullable=False)
    threshold = Column(Float, nullable=False)
    rssi_tolerance = Column(Float, nullable=False)
    is_match = Column(Boolean, nullable=False)
    is_anomaly = Column(Boolean, nullable=False, default=False, index=True)
    anomaly_reason = Column(String(255), nullable=True)
    common_aps = Column(Integer, nullable=False, default=0)
    total_aps = Column(Integer, nullable=False, default=0)

    # When this verification happened (routes/wifi.py passes this kwarg)
    checked_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    session = relationship("Session", back_populates="wifi_verifications")

    def __repr__(self):
        return f"<WiFiVerification(id={self.id}, jsr={self.jsr_score:.3f}, match={self.is_match})>"