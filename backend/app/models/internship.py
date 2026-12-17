# backend/app/models/internship.py
"""
Internship + InternshipAssignment models.

Step 7 (online internships):
  - New `type` column: 'onsite' (default) or 'online'.
    * onsite → geofence ZKP required at check-in
    * online → geofence skipped; face + heartbeat + (optional WiFi) still apply
  - daily_start_time / daily_end_time are now nullable (some internships
    don't have fixed working hours).
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Time, ForeignKey,
    CheckConstraint,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class Internship(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "internships"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )

    name = Column(String(255), nullable=False)
    description = Column(String(1024), nullable=True)

    # NEW: onsite | online
    type = Column(String(16), nullable=False, default="onsite", index=True)

    start_date = Column(DateTime(timezone=True), nullable=False)
    end_date = Column(DateTime(timezone=True), nullable=False)

    daily_start_time = Column(Time, nullable=True)
    daily_end_time = Column(Time, nullable=True)

    is_paid = Column(Boolean, nullable=False, default=False)
    stipend_amount = Column(Float, nullable=True)

    status = Column(String(16), nullable=False, default="active", index=True)

    company = relationship("Company", back_populates="internships")
    students = relationship(
        "Student",
        secondary="internship_assignments",
        back_populates="internships",
    )
    assignments = relationship(
        "InternshipAssignment", back_populates="internship",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("end_date > start_date", name="ck_internship_dates"),
        CheckConstraint(
            "daily_start_time IS NULL OR daily_end_time IS NULL "
            "OR daily_end_time > daily_start_time",
            name="ck_internship_daily_hours",
        ),
        CheckConstraint(
            "type IN ('onsite', 'online')",
            name="ck_internship_type",
        ),
    )

    def __repr__(self):
        return f"<Internship(id={self.id}, name='{self.name}', type='{self.type}')>"


class InternshipAssignment(Base, TimestampMixin, SoftDeleteMixin):
    """Join table for Student ↔ Internship, with attendance counters."""
    __tablename__ = "internship_assignments"

    id = Column(Integer, primary_key=True, index=True)
    internship_id = Column(
        Integer, ForeignKey("internships.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    is_active = Column(Boolean, nullable=False, default=True)
    total_days_present = Column(Integer, nullable=False, default=0)
    total_days_absent = Column(Integer, nullable=False, default=0)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    internship = relationship("Internship", back_populates="assignments")
    student = relationship("Student")

    def __repr__(self):
        return f"<InternshipAssignment(internship_id={self.internship_id}, student_id={self.student_id})>"