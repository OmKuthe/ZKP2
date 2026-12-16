# backend/app/models/user.py
"""
User + StudentProfile models (previously in models_v2.py).

`User` is the unified auth identity (admin or student).
`StudentProfile` bridges a User (role='student') to the legacy
`students` table.
"""
import enum
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey,
    Enum as SAEnum, UniqueConstraint, CheckConstraint,
)
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin, SoftDeleteMixin


class UserRole(str, enum.Enum):
    student = "student"
    admin = "admin"


class User(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(
        SAEnum(UserRole, native_enum=False, length=16),
        nullable=False, index=True,
    )
    full_name = Column(String(255), nullable=True)

    student_profile = relationship(
        "StudentProfile", back_populates="user",
        uselist=False, cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('student', 'admin')", name="ck_user_role",
        ),
    )

    def __repr__(self):
        return f"<User(id={self.id}, email='{self.email}', role='{self.role.value}')>"


class StudentProfile(Base, TimestampMixin):
    """1:1 bridge between User (role='student') and the V1 `students` table."""
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    student_v1_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )

    user = relationship("User", back_populates="student_profile")
    student = relationship("Student", back_populates="profile")