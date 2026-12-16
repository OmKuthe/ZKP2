# backend/app/models/student.py
"""
Student model — the end user (a student doing an internship).

Changes vs V1:
  - Soft delete via `deleted_at`
  - `password_hash` is now nullable (moved to `users.password_hash`
    for unified auth; the legacy column is kept for backward compat
    but should be deprecated)
  - CHECK constraints for email format
"""
from sqlalchemy import (
    Column, Integer, String, Boolean, ForeignKey, CheckConstraint,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class Student(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)

    company_id = Column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )

    # Deprecated in favor of users.password_hash
    password_hash = Column(String(255), nullable=True)

    is_active = Column(Boolean, nullable=False, default=True, index=True)

    # ---- Relationships ----
    company = relationship("Company", back_populates="students")
    sessions = relationship("Session", back_populates="student")
    internships = relationship(
        "Internship",
        secondary="internship_assignments",
        back_populates="students",
    )
    profile = relationship(
        "StudentProfile", back_populates="student", uselist=False,
    )

    __table_args__ = (
        CheckConstraint("email LIKE '%@%'", name="ck_student_email_format"),
    )

    def __repr__(self):
        return f"<Student(id={self.id}, student_id='{self.student_id}')>"