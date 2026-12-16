# backend/app/models/company.py
"""
Company model — the organization whose geofence bounds a student.

Changes vs V1:
  - `timezone` (was V2 ALTER, now native)
  - `qr_master_secret` is now a cryptographically secure random string
    (generated in the CRUD route, not derived from name)
  - Soft delete via `deleted_at`
  - CHECK constraints for enums

Step 1B (rename): `geofence_radius_km` → `geofence_radius`.
  Reverts to the original field name so `schemas/company.py` and
  `routes/admin.py` (which all say `geofence_radius`) work unchanged.
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, CheckConstraint,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class Company(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    geofence_center_lat = Column(Float, nullable=False)
    geofence_center_lng = Column(Float, nullable=False)
    geofence_radius = Column(Float, nullable=False)   # km

    # Cryptographically secure random secret — generated in the CRUD route
    qr_master_secret = Column(String(128), nullable=False)

    # Timezone (moved from V2_COLUMN_EXTENSIONS)
    timezone = Column(String(64), nullable=False, default="Asia/Kolkata")

    is_active = Column(Boolean, nullable=False, default=True, index=True)

    # ---- Relationships ----
    students = relationship(
        "Student", back_populates="company",
        cascade="all, delete-orphan",
    )
    sessions = relationship("Session", back_populates="company")
    internships = relationship("Internship", back_populates="company")

    __table_args__ = (
        CheckConstraint("geofence_radius > 0", name="ck_company_radius_positive"),
        CheckConstraint("geofence_radius < 100", name="ck_company_radius_max"),
    )

    def __repr__(self):
        return f"<Company(id={self.id}, name='{self.name}')>"