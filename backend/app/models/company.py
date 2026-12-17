# backend/app/models/company.py
"""
Company model — the organization whose geofence bounds a student.

Step 1B: renamed geofence_radius_km → geofence_radius.

Step 7 (online internships):
  - geofence_center_lat / geofence_center_lng / geofence_radius are now
    NULLABLE. An "online" internship (see Internship.type) doesn't need
    a geofence — the student can be anywhere. The company still has
    the FK (via internship.company_id), just no geofence data.
  - CHECK constraints allow NULL but validate when present.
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

    # Nullable — null when the company only has online internships
    geofence_center_lat = Column(Float, nullable=True)
    geofence_center_lng = Column(Float, nullable=True)
    geofence_radius = Column(Float, nullable=True)

    # Cryptographically secure random secret — generated in the CRUD route
    qr_master_secret = Column(String(128), nullable=False)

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
        # Radius check applies only when a radius is present.
        CheckConstraint(
            "geofence_radius IS NULL OR geofence_radius > 0",
            name="ck_company_radius_positive",
        ),
        CheckConstraint(
            "geofence_radius IS NULL OR geofence_radius < 100",
            name="ck_company_radius_max",
        ),
    )

    def __repr__(self):
        return f"<Company(id={self.id}, name='{self.name}')>"